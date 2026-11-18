# Isolated CRM development environment

## Scope and workflow

See [Client follow-up work plan](crm/WORKPLAN.md). Branch: `feature/client-follow-up`
in both repositories. Preparation is an owner-acceptance checkpoint; do not begin
Phase 0.1 until the owner accepts preparation and explicitly approves its start.

Production is read only during export. The downloader verifies the Railway project
and backend repository, then opens PostgreSQL in a database-enforced READ ONLY,
REPEATABLE READ transaction. It never runs Django migrations, fixtures or writes
against production. Normal production users can continue working while the snapshot
represents one consistent point in time.

## Private files and local app

Runtime directory (outside both Git repositories):
`/Users/joseluisbrugnoni/Beness_analytics/.local-crm/`.

- `production-<UTC timestamp>.sqlite3`: verified baseline; read-only filesystem mode.
- Matching `.manifest.json`: source timestamp/revision, row counts and canonical
  per-table hashes. No passwords, source rows or connection credentials.
- `working.sqlite3`: writable copy for local uploads, edits and permission testing.
- `crm_local_settings.py`: explicit SQLite-only settings. Refuses database paths
  outside the runtime directory and refuses an absent DB during normal startup.
- `start.sh` / `start.py`: localhost launchers; no migrations, restore, reset or seed.
- Private logs/PID files and local upload directory.

Local login: http://127.0.0.1:3041/loginPage
Local backend: http://127.0.0.1:8041
Start after reboot: `./.local-crm/start.sh` from the workspace root.

The frontend sets NEXT_PUBLIC_BACKEND_URL to localhost:8041, NEXT_DIST_DIR to
.next-crm, and NEXT_PUBLIC_LOCAL_ENVIRONMENT to the snapshot label. The visible
local-only badge distinguishes this app from production. The existing finance QA
app/DB and normal .env files are unchanged. Production builds omit the badge unless
explicitly configured with that environment variable.

Existing production password hashes and permissions are preserved. Use your existing
account/password against the LOCAL login URL. Production sessions and API tokens are
removed only from the working copy, so local login creates independent tokens.
There is no hardcoded QA password and no production password change.

Email uses an in-memory backend; database writes and analytics uploads go to SQLite.
Do not use unrelated external integrations as part of local testing. Existing
Cloudinary/media helpers are not a simulated service. CRM messaging/sending is not
implemented. Contact shortcuts will require separate product work and review.

## Export and verification

The generic downloader is `tools/snapshot_to_sqlite.py`. It reads Railway connection
variables into process memory without printing or saving credentials. It needs a
verified Railway-linked directory, explicit expected project ID and private runtime
directory containing the local settings module. The current saved release connection
is in `/private/tmp/beness-spain-release-20261116`; it may not survive reboot. Do not
fall back to the inherited home-directory Railway link: that belongs to another app.

It creates the SQLite schema locally from current migrations, verifies production
and local migration/table/column parity, streams all production rows, adapts JSON,
UUID/binary/numeric/date values for SQLite, and compares canonical source/destination
row hashes and counts. Foreign-key and SQLite integrity checks must pass before a
baseline is published. A `.building.sqlite3` file is incomplete and must not be used.

Re-running export creates a new timestamped baseline and refuses to replace an
existing working DB. Refresh/restore of the working database is an explicit separate
action after backing up accepted local work; never overwrite it just to restart.

## Important test limits

SQLite supports realistic views/uploads and workflow tests. PostgreSQL-specific
locking, constraints and concurrent claims must also be tested against a disposable
PostgreSQL database before release. A local snapshot is not a PostgreSQL restore
backup. Do not copy it back to production or publish it with code.

Only personal account data authorized by the snapshot is used locally. Keep the
runtime directory private, out of Git, and avoid including personal rows in logs,
screenshots or committed test fixtures.

## Preparation acceptance — 2026-11-18

Verified snapshot: 2026-11-18 21:38:04 UTC (17:38:04 America/Santo_Domingo).
84 tables / approximately 1,039 MiB; all table counts and canonical row hashes matched.
Foreign-key check and SQLite integrity check passed. Relevant baseline counts:
4,886 clients, 74,580 attendance visits, 17,028 scheduled classes, 18,872 service
purchases. The snapshot is frozen at that time; later production activity is not
part of this local copy.

Local read-only API smoke checks passed: sites, studios, Clients directory,
retention follow-up and monthly occupancy (248 available classes, capacity2,480,
760 matched attended visits in the selected real-data studio/month). HTTP checks
confirmed backend health/login availability, visible local badge and the compiled
login API destination localhost:8041. Tests used an authenticated in-process client,
not a stored login, new test user or production token.

Owner checks before acceptance:

1. Open the LOCAL login URL and sign in using your existing production account.
2. Check the CRM LOCAL TEST badge and compare a familiar studio/month in Clients,
   retention and occupancy with expected results. Allow for the snapshot cutoff time.
3. Open a representative client and inspect attendance/purchase history.
4. Upload a representative report ONLY at the local URL and confirm its import
   history/result appears locally. The immutable source snapshot remains unchanged.
5. Confirm this preparation checkpoint is accepted, or report discrepancies.

No CRM features, new access permissions or case models exist yet. After acceptance,
commit this preparation step, then propose Phase0.1's specific category-definition
questions and wait for approval before starting it.

Owner accepted preparation on 2026-11-18 with “we can continue”. Individual manual
test results were not separately recorded. Accepted setup is being committed on the
feature branches; Phase0.1 scope will be approved separately before starting it.
