import datetime as dt
from decimal import Decimal
import hashlib
import sqlite3
import unittest
import uuid

from tools.snapshot_to_sqlite import adapt, digest_row


class SnapshotConversionTests(unittest.TestCase):
    def test_sqlite_roundtrip_preserves_application_types_and_verification(self):
        raw = (Decimal('1234.50'), True, {'label': 'España', 'items': [1, None]},
               memoryview(b'\x00\xffsource'), dt.datetime(2026, 11, 18, 12, 0,
               tzinfo=dt.timezone(dt.timedelta(hours=-4))), '8b0b702b-f650-41db-baf7-60e04c79b974')
        types = ['numeric', 'boolean', 'jsonb', 'bytea', 'timestamp with time zone', 'uuid']
        adapted = tuple(adapt(value, typ) for value, typ in zip(raw, types))
        with sqlite3.connect(':memory:') as connection:
            connection.execute('CREATE TABLE sample(amount numeric, enabled bool, payload text, original blob, at datetime, request_id char(32))')
            connection.execute('INSERT INTO sample VALUES (?,?,?,?,?,?)', adapted)
            result = connection.execute('SELECT * FROM sample').fetchone()
        expected, actual = hashlib.sha256(), hashlib.sha256()
        digest_row(expected, adapted, types)
        digest_row(actual, result, types)
        self.assertEqual(expected.hexdigest(), actual.hexdigest())
        self.assertEqual(result[4], '2026-11-18 16:00:00')
        self.assertEqual(result[5], uuid.UUID(raw[5]).hex)
        self.assertEqual(result[3], bytes(raw[3]))

    def test_verification_detects_numeric_precision_loss(self):
        source, altered = hashlib.sha256(), hashlib.sha256()
        digest_row(source, ('9007199254740993.01',), ['numeric'])
        digest_row(altered, (float('9007199254740993.01'),), ['numeric'])
        self.assertNotEqual(source.hexdigest(), altered.hexdigest())

    def test_verification_distinguishes_null_empty_and_changed_bytes(self):
        values = [None, '', b'original', b'changed']
        hashes = []
        for value in values:
            result = hashlib.sha256()
            digest_row(result, (value,), ['bytea'])
            hashes.append(result.hexdigest())
        self.assertEqual(len(set(hashes)), len(values))


if __name__ == '__main__':
    unittest.main()
