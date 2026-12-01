# Studio Performance — final checks and handover

Date: 2026-12-01. Branch in both feature worktrees:
`feature/studio-performance-dashboard`. Owner accepted the integrated dashboard
and requested final checks before any commit. No commit, push, merge, production
connection or deployment is authorized by this document.

## Result

Implementation is ready for commit review. Final regression checks passed. No application-code blocker was found. Remaining data/catalog
follow-up is explicit rather than silently corrected. The app continues locally
on port3048 with the isolated backend on8037.

## Verification evidence

- Frontend:132tests passed, one pre-existing skip. Changed dashboard files lint
  clean. Existing generic data-page hook warnings at227/231 predate this feature.
- Optimized frontend build passed for the current implementation, including the
  unified sales card accepted by the owner. No application changes were made
  during final checks; two backend access regressions were added.
- PostgreSQL migration drift check: no changes detected. Disposable test database
  applies all migrations, including additive `core_data.0028`.
- Backend:613PostgreSQL tests passed in68.395seconds in the final combined
  analytics/import-guard/finance run, with no skips or failures.
  Tests include anonymous/direct-link denial, unauthorized/cross-site scope,
  money/domain restrictions, CSV export gates, group-only grants and immediate
  revocation, inactive readers, GET without profile creation and a PostgreSQL
  transaction that refuses accidental calculation writes.
- Read-only local rehearsal: five studios, twelve rows each, JSON/CSV values match
  exactly. Member mix and not-renewed components reconcile. Attendance category
  counts fit within global totals. No reconciliation anomalies found.
- Local twelve-month JSON timings: Arroyo Hondo0.366s, Bella Vista0.554s,
  Piantini1.195s, Estepona0.187s, empty Online Store0.010s. These are local SQLite
  measurements, not production guarantees.
- Independent October snapshot check against current source coverage/transition
  logic: Dominican Republic558members, Spain53members. Zero missing/extra rows,
  member-flag discrepancies, transition discrepancies or studio discrepancies.
  This audit reads data without rebuilding snapshots. It does not certify every
  historical month or production data.
- Earlier reference-export comparison:189Dominican January–October checks matched
  for retained/new/reactivated, trials, no-shows, late cancellations and activated
  membership sales. Source data and these calculations remain unchanged.
- Browser/owner checks from delivery records cover3/6/12slots, section changes,
  group/private attendance, paired sales switches, month dialog, compact money
  labels, zero-valued stack segments, actual label/bar centering, narrow-screen
  contained scrolling and the shared sales card. Final card placement was accepted
  by the owner. CSV transport/content is independently verified through API reads.

Private evidence files are outside both repositories in
`.studio-performance/runtime`: final-read-audit.json, final-snapshot-audit.json,
local settings/database, credentials, CSVs and real-data screenshots. The only
repository images are the synthetic planning previews. No fixture credentials,
private database, real-data export or real-data screenshot is in the planned diff.
The original backend's unrelated finance changes and original frontend checkout
are unchanged.

## Known data/configuration follow-up

1. The local Spanish catalog has seven January–October purchase records under an
   unflagged membership-named pricing option, “Membresía (4 x semana)”. They remain
   pending/excluded from classified sales. Confirm that option's membership flag
   through the existing catalog editor before relying on complete Spanish totals.
   The earlier CSV exception was export-only and has not been applied as a database
   correction. Production may have a different current catalog; it was not read.
2. Snapshot freshness is a conservative timestamp warning. Independent October
   comparison found no discrepancy, but other periods may still need the existing
   authorized snapshot rebuild after catalog/source corrections. Dashboard GET
   never rebuilds or fixes data. The owner subsequently requested hiding the
   persistent dashboard alert; freshness metadata remains in the API.
3. The isolated local copy has Dominican source evidence through2026-11-21 and
   Spanish evidence through2026-11-14. Date-range evidence does not certify a
   completed import period. Recent conversion cohorts remain provisional.

These are data/configuration checks, not new product scope. No records or settings
were changed during final validation.

## Commit and eventual release boundaries

- Commit only reviewed feature files in the two isolated worktrees. Keep private
  runtime and original-checkout finance work outside these commits.
- Backend needs migration0028 plus the scoped report endpoint. Frontend needs the
  integrated route/hub card, classification selector, bilingual labels and tests.
- Before a later release, review against the then-current main branch for migration
  numbering and integration changes; this check does not fetch/merge remote work.
- Deploy backend/migration before exposing the frontend endpoint consumer. Use the
  normal backup/release process. Migration adds a blank optional classification;
  it seeds no companies, grants or product corrections.
- Post-release smoke checks: authorized login, October report for each country,
  studio restrictions, hidden money, CSV, pending catalog warnings and current
  source coverage. Production smoke checks require separate release authorization.
- Application rollback can leave the additive blank column in place; avoid a
  destructive data reset or migration reversal merely to roll back this page.

Owner authorization to commit is the next gate. No commit or deployment performed.

2026-12-01 owner presentation update: snapshot-refresh alert removed from Studio
Performance, and the shared Data access scope notice hidden on this page. Access
enforcement and source metadata are unchanged. No commit or deployment.

## Publication authorization — 2026-12-01

Owner accepted the dashboard and toggle-order fix, then explicitly authorized
committing on the feature branch and merging/pushing main in both repositories.
Remote main was fetched and still matches the tested base (backend8d4f432,
frontendeb28801). Only feature source, tests, additive migration and documentation
are included; local data/settings/credentials and unrelated finance work are excluded.
