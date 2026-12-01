# Studio Performance — Step 2 handover

Date: 2026-11-30. Branch: `feature/studio-performance-dashboard` in both isolated
worktrees. Status: implemented locally, awaiting owner tests/acceptance. No commit,
push, production connection or deployment. Step 3 (the application dashboard and
charts) has not begun.

## What changed

- Added a scoped, read-only monthly calculation endpoint and aggregate CSV.
- Reused membership snapshots for members, transitions and retention; attendance
  for trials/no-shows/late cancellations/private/massage sessions; canonical
  service purchases for conversion, purchase counts and sales values.
- Membership values follow activation month; other service values follow sale
  month. Signed values preserve reversals. Positive purchase records are counted
  separately from attendance and quantities. Trial values remain a separate sales
  component. The metric dictionary remains in STUDIO_PERFORMANCE_DASHBOARD.md.
- Added optional `PricingOption.performance_kind` and the existing pricing-option
  form selector for group packages, single group classes, private services and
  massages. Blank uses automatic classification, with ambiguous evidence pending.
  Migration 0028 is additive and does not change existing flags or classifications.
- Missing activation, ambiguous categories, incomplete conversion windows and
  possibly stale snapshots remain visible. No automatic correction/rebuild occurs.

## API contract

`GET /api/data/analytics/reports/studio-performance/`

| Parameter | Meaning |
| --- | --- |
| site | Required authorized site ID; currencies are never blended |
| studio | Optional authorized studio ID within the selected site |
| month | Ending month, YYYY-MM; default last completed month |
| months | Exactly 3, 6 or 12 calendar slots; default 6 |
| export | 1 returns CSV; omitted/0 returns JSON |

Future ending months and invalid/unauthorized scope are rejected. JSON includes
version, scope, currency, timezone, as-of date, authorized sections, source bounds,
warnings, definitions and chronological monthly rows. Sections are retention,
conversion, attendance, purchases, sales_units and sales. Coverage is evidence, not a guarantee
that every report was imported. Missing evidence is distinct from a known zero.
Current calendar month is partial, including its last day. Known zero-denominator
rates are null in JSON and N/A in CSV; absent coverage remains blank.

Entry requires existing `can_view_monthly_dashboard`. Retention, conversion and
attendance also require their existing domain capability. Purchase counts and service-sales units use
monthly-dashboard authority. Sales additionally require revenue authority and
`can_view_money`. Existing export authority (`can_export_client_data`, including
its existing prerequisite) applies to CSV. Fields from forbidden sections are
omitted from JSON and CSV. No client names, identifiers or raw client details are
returned. Location scope is applied to source evidence as well as aggregates.

GET/CSV do not create profiles, repair records, update settings or rebuild
snapshots. PostgreSQL calculations use a repeatable-read, read-only transaction.
Responses use the existing no-store policy. No persistent aggregate/cache was
introduced. The classification selector reuses existing pricing-option edit
permissions and update behavior; this step adds no new audit-history model or
concurrency workflow.

## Local review

- Calculation table: http://127.0.0.1:3047/calculations.html
- Illustrative layout: http://127.0.0.1:3047/
- Local application/catalog editor: http://127.0.0.1:3048/data/pricing-options
- Backend: http://127.0.0.1:8037

The calculation table is temporary review tooling, not the final app page. It
keeps its login token only in memory and uses a fixed loopback API address. Runtime
settings, a private snapshot of the existing local database, review credentials,
real-data CSVs and screenshots live outside Git under `.studio-performance/runtime`.
The existing local database and original checkout changes are untouched. A new
local-only read fixture was created in the copy; existing user grants were not
changed. The copy received additive migrations only. No production data was read.

## Verification

- 610 PostgreSQL tests passed: analytics, access/import guards and finance
  regressions, including an enforced read-only transaction test.
- Migration drift check passed. Frontend optimized build passed; changed-file
  lint reported no errors (two pre-existing hook dependency warnings).
- JSON and CSV read rehearsals passed for all five locally available studios.
  Combined per-studio JSON+CSV timings were about 0.02–2.34 seconds on local SQLite;
  these are not production performance guarantees.
- 189 comparisons with the earlier Dominican CSV matched: January–October,
  retained/new/reactivated, trial classes, no-shows, late cancels and membership
  activation sales. Other new metrics have automated fixture coverage and still
  require business review.
- Live browser sign-in and Piantini August–October table verified. Browser download
  automation stalled; CSV responses/authorization are verified through API tests
  and local exports. Owner should test the Download CSV button normally.

## What the owner should test

1. Open the calculation table and load Piantini, ending October 2026, three months.
   Compare members, retained/new/reactivated, attendance and sales to source totals.
2. Select six/twelve months and another studio. Confirm exact monthly slots,
   separate currencies and members = retained + new + reactivated.
3. Download CSV; compare the rows to the review table. Check membership sales use
   activation month, while package/single/private/massage sales use sale month.
4. Inspect warnings and Spain: seven local service-purchase rows use an unflagged
   membership-named option. They remain pending, rather than silently treating the
   earlier export-only exception as an application setting. Review classification
   through the existing catalog editor using an authorized local account.
5. Expect snapshot freshness warnings where source timestamps are newer. This
   step has not rebuilt snapshots or certified imported-period completeness.

The local copy is older than production: Dominican evidence through 2026-11-21,
Spain through 2026-11-14. Production comparisons and any source correction require
separate owner approval. After acceptance and explicit commit instructions, Step 3
connects the approved layout to this contract, including chart switches, contextual
monthly table and existing access controls.
