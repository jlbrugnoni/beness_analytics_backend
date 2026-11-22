"""Copy a consistent READ ONLY PostgreSQL snapshot into an isolated local SQLite.

Credentials stay in subprocess memory. Production is never a Django write target.
Run with the project virtualenv; see docs/CRM_DEVELOPMENT.md.
"""
import argparse
import datetime as dt
import decimal
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import uuid

import psycopg2
from psycopg2 import sql


def adapt(value, data_type=None):
    if value is not None and data_type == "uuid":
        return uuid.UUID(str(value)).hex
    if isinstance(value, memoryview):
        return bytes(value)
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    if isinstance(value, decimal.Decimal):
        return str(value)
    if isinstance(value, uuid.UUID):
        return value.hex
    if isinstance(value, dt.datetime):
        if value.tzinfo:
            value = value.astimezone(dt.timezone.utc).replace(tzinfo=None)
        return value.isoformat(' ')
    if isinstance(value, (dt.date, dt.time)):
        return value.isoformat()
    return value


def canonical(value, data_type):
    if value is None:
        return None
    if isinstance(value, bytes):
        return {'bytes_sha256': hashlib.sha256(value).hexdigest(), 'length': len(value)}
    if data_type in ('numeric', 'real', 'double precision'):
        return str(decimal.Decimal(str(value)).normalize())
    if data_type == 'boolean':
        return int(value)
    return value


def digest_row(digest, row, types):
    data = [canonical(value, typ) for value, typ in zip(row, types)]
    digest.update(json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode())
    digest.update(b'\n')


def railway_json(directory, *args):
    result = subprocess.run(['railway', *args, '--json'], cwd=directory, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError('Railway read failed; credentials and response were withheld.')
    return json.loads(result.stdout)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--railway-directory', required=True)
    parser.add_argument('--expected-project', required=True)
    parser.add_argument('--runtime-directory', required=True)
    args = parser.parse_args()
    runtime = Path(args.runtime_directory).resolve()
    runtime.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(runtime, 0o700)
    project = railway_json(args.railway_directory, 'status')
    if project['id'] != args.expected_project:
        raise RuntimeError('Railway project does not match the explicitly expected project.')
    services = {x['node']['name']: x['node'] for x in project['services']['edges']}
    backend = services.get('beness_analytics_backend')
    if not backend or not any(x['node']['source'].get('repo') == 'jlbrugnoni/beness_analytics_backend'
                              for x in backend['serviceInstances']['edges']):
        raise RuntimeError('Expected Analytics backend repository not found in project.')
    variables = railway_json(args.railway_directory, 'variables', '--service', 'Postgres', '--environment', 'production')
    url = variables.get('DATABASE_PUBLIC_URL')
    if not url:
        raise RuntimeError('A public PostgreSQL connection URL is required.')
    source = psycopg2.connect(url, connect_timeout=20, application_name='beness_crm_readonly_snapshot')
    del url, variables
    source.set_session(readonly=True, isolation_level='REPEATABLE READ', autocommit=False)
    with source.cursor() as cur:
        cur.execute("SELECT current_timestamp, current_setting('transaction_read_only'), current_setting('transaction_isolation')")
        started, readonly, isolation = cur.fetchone()
        if readonly != 'on' or isolation != 'repeatable read':
            raise RuntimeError('Database did not enforce the required read-only snapshot transaction.')
        cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='public' AND table_type='BASE TABLE' ORDER BY table_name")
        production_tables = [x[0] for x in cur.fetchall()]
    stamp = started.strftime('%Y%m%dT%H%M%SZ')
    building = runtime / f'production-{stamp}.building.sqlite3'
    final = runtime / f'production-{stamp}.sqlite3'
    if building.exists() or final.exists():
        raise RuntimeError('Refusing to replace an existing snapshot.')
    backend_dir = Path(__file__).resolve().parent.parent
    env = {**os.environ, 'DJANGO_SETTINGS_MODULE': 'crm_local_settings', 'PGHOST': '',
           'PYTHONPATH': str(runtime) + os.pathsep + str(backend_dir), 'CRM_LOCAL_DATABASE': str(building), 'CRM_SNAPSHOT_SCHEMA_BUILD': '1'}
    subprocess.run([sys.executable, str(backend_dir / 'manage.py'), 'migrate', '--noinput'],
                   cwd=backend_dir, env=env, check=True, stdout=subprocess.DEVNULL)
    os.chmod(building, 0o600)
    local = sqlite3.connect(building)
    local.execute('PRAGMA foreign_keys=OFF')
    local.execute('PRAGMA journal_mode=DELETE')
    local_tables = {x[0] for x in local.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
    if local_tables != set(production_tables):
        raise RuntimeError(f'Schema tables differ: local-only={sorted(local_tables-set(production_tables))}, production-only={sorted(set(production_tables)-local_tables)}')
    with source.cursor() as cur:
        cur.execute('SELECT app, name FROM django_migrations')
        source_migrations = set(cur.fetchall())
    local_migrations = set(local.execute('SELECT app, name FROM django_migrations').fetchall())
    if source_migrations != local_migrations:
        raise RuntimeError('Production and local migration histories differ. Align code before copying data.')
    manifest = {'project': project['name'], 'snapshot_utc': started.isoformat(),
                'read_only': readonly, 'isolation': isolation, 'tables': {},
                'backend_revision': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=backend_dir, text=True).strip()}
    print(f'Snapshot started {started.isoformat()}; {len(production_tables)} tables; production READ ONLY.', flush=True)
    local.execute('BEGIN')
    try:
        for table in production_tables:
            info = local.execute(f'PRAGMA table_info("{table}")').fetchall()
            columns = [row[1] for row in info]
            pk = [row[1] for row in sorted(info, key=lambda x: x[5]) if row[5]]
            if not pk:
                raise RuntimeError(f'Cannot verify ordering for table {table}: no primary key.')
            with source.cursor() as cur:
                cur.execute('SELECT column_name, data_type FROM information_schema.columns WHERE table_schema=\'public\' AND table_name=%s', (table,))
                source_columns = dict(cur.fetchall())
            if set(source_columns) != set(columns):
                raise RuntimeError(f'Column mismatch for {table}.')
            types = [source_columns[column] for column in columns]
            query = sql.SQL('SELECT {} FROM {} ORDER BY {}').format(
                sql.SQL(',').join(map(sql.Identifier, columns)), sql.Identifier(table), sql.SQL(',').join(map(sql.Identifier, pk)))
            local.execute(f'DELETE FROM "{table}"')
            insert = f'INSERT INTO "{table}" (' + ','.join(f'"{c}"' for c in columns) + ') VALUES (' + ','.join('?' for _ in columns) + ')'
            expected_hash, count = hashlib.sha256(), 0
            batch_size = 25 if 'bytea' in types else 2000
            with source.cursor(name='snapshot_rows') as cur:
                cur.itersize = batch_size
                cur.execute(query)
                while True:
                    raw = cur.fetchmany(batch_size)
                    if not raw:
                        break
                    batch = [tuple(adapt(value, typ) for value, typ in zip(row, types)) for row in raw]
                    for row in batch:
                        digest_row(expected_hash, row, types)
                    local.executemany(insert, batch)
                    count += len(batch)
            actual_hash = hashlib.sha256()
            rows = local.execute(f'SELECT ' + ','.join(f'"{c}"' for c in columns) + f' FROM "{table}" ORDER BY ' + ','.join(f'"{c}"' for c in pk))
            actual_count = 0
            for row in rows:
                digest_row(actual_hash, row, types)
                actual_count += 1
            if actual_count != count or actual_hash.hexdigest() != expected_hash.hexdigest():
                raise RuntimeError(f'Data fidelity verification failed for {table}.')
            manifest['tables'][table] = {'rows': count, 'verified_sha256': actual_hash.hexdigest()}
            print(f'  {table}: {count} rows verified', flush=True)
        failures = local.execute('PRAGMA foreign_key_check').fetchmany(5)
        if failures:
            raise RuntimeError(f'Foreign-key check failed in {len(failures)} or more rows; no snapshot published.')
        local.commit()
        integrity = local.execute('PRAGMA integrity_check').fetchone()[0]
        if integrity != 'ok':
            raise RuntimeError('SQLite integrity check failed.')
    except Exception:
        local.rollback()
        raise
    finally:
        local.close()
        source.rollback()
        source.close()
    building.rename(final)
    manifest.update({'sqlite_integrity': 'ok', 'foreign_keys': 'ok', 'row_hashes': 'verified',
                     'snapshot_file': final.name, 'size_bytes': final.stat().st_size})
    path = final.with_suffix('.manifest.json')
    path.write_text(json.dumps(manifest, indent=2) + '\n')
    os.chmod(path, 0o600)
    os.chmod(final, 0o400)
    print(f'VERIFIED SNAPSHOT: {final}', flush=True)
    working = runtime / 'working.sqlite3'
    if working.exists():
        raise RuntimeError('Snapshot succeeded; existing working database was preserved. Copy explicitly when ready.')
    with sqlite3.connect(f'file:{final}?mode=ro', uri=True) as src, sqlite3.connect(working) as dst:
        src.backup(dst)
        # Local sessions/tokens must be freshly created, never reuse production tokens.
        dst.execute('DELETE FROM django_session')
        dst.execute('DELETE FROM authtoken_token')
        dst.commit()
    os.chmod(working, 0o600)
    print('Working SQLite copied; local auth sessions/tokens cleared; user passwords and permissions preserved.', flush=True)


if __name__ == '__main__':
    os.umask(0o077)
    try:
        main()
    except Exception as exc:
        # Never expose connection URLs, passwords, row values or exception tracebacks.
        if isinstance(exc, RuntimeError):
            print(f'Snapshot stopped: {exc}', file=sys.stderr)
        else:
            print(f'Snapshot stopped ({type(exc).__name__}); no production writes attempted. Inspect locally without printing credentials.', file=sys.stderr)
        sys.exit(1)
