# Studio Performance dashboard — specification for client review

Date: 2026-11-30. Status: definitions and layout review only. No report endpoint,
application page, schema change, classification change, rebuild, or production
operation is authorized by this delivery. Do not commit/push/deploy until the owner
accepts the step and explicitly authorizes the relevant action.

Backend and frontend branch: `feature/studio-performance-dashboard`, created from
the fetched main branches (backend `8d4f432`, frontend `eb28801`). Separate worktrees
preserve the existing CRM/mobile branches and uncommitted finance changes.

## 1. Goal and boundaries

Add an Analytics report named **Studio Performance**. It combines monthly member
activity, trials/conversion, attendance outcomes, service purchase counts, and
service sales values. It precedes the financial-results module; it is not a bank
reconciliation, profit calculation, tax report, or revenue-proration feature.

The November 23 combined CSV is a regression reference, not a live data source or
a file to upload to power this dashboard. The report must query existing canonical
records and snapshots. Current imports remain the only report ingestion workflows.
No duplicated clients, attendance, purchases, sales, or membership snapshots.

The frontend worktree contains `docs/studio-performance/index.html`: a local,
standalone layout proposal with illustrative figures only. It is outside the Next
application, has no dependencies/API calls and must not be treated as implementation.
The adjacent README explains how to review it.

## 2. Accepted client decisions

| ID | Decision |
| --- | --- |
| SP-01 | Use monthly figures per studio and existing country/site scope. |
| SP-02 | Headline membership is the members who qualify in the month, including memberships purchased earlier. Do not substitute memberships sold. |
| SP-03 | Reuse the current membership snapshot definition and retained/new/reactivated classifications. |
| SP-04 | Group package purchases belong to the sale month. Their 60–90-day validity does not move or repeat the purchase. |
| SP-05 | Single group classes include ordinary drop-ins and extra group classes bought by members. Show purchase count and monetary value separately. |
| SP-06 | Private non-membership services include private classes, private packs and massages. Purchase counts and attended sessions are different measures. |
| SP-07 | Membership full sale value belongs to the activation month; other service sale values belong to the sale month. No spreading of value across covered months. |
| SP-08 | A 3/6/12-month selection displays exactly 3/6/12 calendar-month bars, ending at the selected month. No comparison with averages. |
| SP-09 | Preserve the previous report's retention/conversion information, supporting counts and source/provisional indicators. |
| SP-10 | The Spanish product previously identified as “Membresía (4 x semana)” is a membership for the report. Earlier export corrections did not modify production configuration/snapshots. |
| SP-11 | Multi-series charts have per-series switches, initially all on. The top label of a stacked bar is the sum of visible segments; with one series selected it is that series' value. Colors remain stable and the axis rescales to the visible data. |

## 3. Source ownership and dates

| Data | Existing source | Report date/studio |
| --- | --- | --- |
| Attendance, trials, no-shows, late cancellations | `core_data.AttendanceVisit` | `visit_date`, `visit_studio`; active records only |
| Member counts and transitions | `analytics.MembershipMonthStatus` | Snapshot `month`, snapshot `studio` |
| Service purchase counts | `core_data.ServicePurchase` and `PricingOption` | `sale_date`, purchase `studio` |
| Membership sales value | Same canonical service purchase record | `activation_date`, purchase `studio` |
| Other service sales value | Same canonical service purchase record | `sale_date`, purchase `studio` |
| Subsequent conversion purchase | Same service purchase source | `sale_date`, within the trial follow-up window |

Use Sales by Services in both countries for this report, as requested. Do not add
Alegra invoices, Mindbody Sales totals, bank credits or manual cash receipts to the
service-sales total: those would be different sources or duplicate the same sale.
Finance's existing source authorities and operational closures do not change.

Use the country/site timezone and calendar month. As-of reporting excludes future
transactions and future activation dates. Memberships sold before the displayed
window still contribute sales when activated inside it. Memberships active in a
month may contribute member counts without a purchase or activation in that month.

## 4. Metric dictionary

### Members, trials and rates

| Label | Definition / constraint |
| --- | --- |
| Trial classes attended | Active visits with `pricing_option.is_trial_class=True`, excluding no-show/late-cancel outcomes. Count visits, not people. |
| Total members | Snapshot rows with `current_month_member=True`. Reuse the existing at-least-15-covered-days rule, unioned coverage intervals and snapshot studio assignment; do not redefine membership as any visit, any overlapping day, or a sale in the month. |
| Retained members | Snapshot status `retained`. |
| New members | Snapshot status `new`; not merely every new purchaser. |
| Reactivated members | Snapshot status `reactivated`. |
| Previous-month members | Snapshot rows with `previous_month_member=True`, scoped by the same snapshot studio as the other report counts. Do not silently replace with the previous bar's total when clients change studio. |
| Not renewed — total | Snapshot status `not_renewed`. This is a transition population, not all historical inactive customers. |
| Not renewed — inactive / attending unpaid / attending paid | Mutually exclusive existing post-expiry activity classification. Eligible active attended visits run after the source membership expiry through the target month end/as-of evidence. Any paid visit takes precedence over unpaid visits. Missing expiry evidence is unknown/pending, not invented inactivity. |
| Retention rate | Retained / previous-month members ×100. N/A when denominator is zero; blank/unavailable when snapshot coverage is absent. |
| Unique trial clients | Distinct clients with an attended trial in that month and selected scope; the first such trial in that month begins the follow-up window. |
| Converted trial clients | Trial clients with a positive-value, non-trial service purchase from trial day through day30 inclusive, using existing conversion scope rules. Purchase date, not activation date, determines conversion. |
| Converted to membership | Converted trial clients with a qualifying membership purchase in the same window. |
| Converted to non-membership | Converted clients without a membership purchase in that window. A client with both types belongs to the membership conversion group. |
| Conversion rates | Overall/member/non-member converted clients / unique trial clients ×100, rounded independently. N/A when no trial clients. |
| Conversion follow-up status | Provisional until the full 30-day window is covered by uploaded purchase evidence. October can remain provisional into November; this is not limited to the current month. |

Required reconciliation: total members = retained + new + reactivated. Not-renewed
total = inactive + unpaid + paid + any explicitly pending evidence. Pending must
not disappear to make totals look complete. Never stack the not-renewed total on
top of its components. Do not sum monthly member snapshots into an annual count of
distinct people. A client can contribute in several months.

Scope adaptation must match existing endpoint contracts. For a selected studio,
conversion only uses purchases available within that studio scope. Never use an
unauthorized cross-studio purchase to disclose conversion. Post-expiry activity
must apply the existing request scope, even where an earlier ad-hoc CSV used wider
site-level evidence. Validate and document any difference from the CSV; do not
weaken privacy to force an exact historical match.

### Attendance and purchase counts

| Label | Definition / constraint |
| --- | --- |
| No-shows | Active attendance rows flagged `no_show`. Separate from late-cancel counts. |
| Late cancellations | Active attendance rows flagged `late_cancel`. Do not assume their sum is distinct missed bookings if a source row has both flags. |
| Private sessions attended | Completed active private-class visits, including visits paid through packs. Excludes massages, no-shows and late cancellations. |
| Massages attended | Completed active massage visits. Excludes no-shows and late cancellations. |
| Group package purchases | Non-membership, non-trial group packs, counted once per positive purchase record in sale month. Not the pack's class allowance or clients holding a valid pack. |
| Single group class purchases | Non-membership, non-trial group single/drop-in or extra-class purchase records in sale month. A purchase by an existing member still belongs here. |
| Private/massage purchases | Non-membership, non-trial private singles, private packs and massage purchases in sale month. Buying a five-session pack counts one purchase; using it five times produces five attended visits. |
| Non-membership non-trial purchases — total | Group packages + single group classes + private/massage purchases, plus any visible unresolved classification count. Preserve this prior CSV measure. |

Match the accepted purchase-count export policy: positive quantity and nonnegative
amount; exclude negative-quantity reversal rows and trial products. Counts are
purchase records, not quantity of credits, invoices, or unique purchasers. Zero-
quantity positive-value exceptions must be surfaced for review, not silently given
a different policy from the agreed count. Trial-priced sales and count exclusions
must not be confused with attended trials.

There is no headline “memberships sold” KPI. Total members replaces that proposal.
Membership purchase count is not an MVP requirement.

### Sales values and product classification

Use stored `ServicePurchase.total_amount` once, without multiplying by quantity,
changing tax inclusion or subtracting processing fees. Retain negative source sale
values as reductions. Value measures can therefore differ from positive purchase
record counts. Keep DOP and EUR separate; no currency conversion or blended total.

| Sales segment | Assignment date | Contents |
| --- | --- | --- |
| Membership sales | Activation | Membership products only; includes prior-period purchases activated now. |
| Group package sales | Sale | Non-membership group packs; excludes singles, trials and private services. |
| Single group class sales | Sale | Ordinary group drop-ins and extra classes for members. |
| Private/massage sales | Sale | Non-membership private singles/packs and all massage services. |
| Trial sales — proposed separate segment | Sale | Trial products, including paid Spain initiation sessions; never counted twice as a single class. |
| Pending classification — only when present | Undisputed date if known | Clearly exposed unresolved services; no guess that unknown means group. Missing membership activation dates stay unallocated and outside known monthly totals with a visible excluded amount. |

The proposed five-segment total includes trial sales so real paid trials are not
dropped. The earlier CSV's non-membership group amount reconciles to group packs +
single group classes + group-trial sales, rather than group packs alone.
Total non-membership sales remains available as a table field; do not stack this
subtotal in addition to its component sales.

Classify products mutually exclusively, using existing pricing-option membership
and trial flags plus reviewed service-category/product mapping. Classification
must recognize generic pack names through their service category, not substring
matching alone. Do not infer membership simply from a category named “Membresias”:
extra single classes can share it. Apply specific private/massage evidence before
generic group-pack labels. Conflicting membership/trial flags, missing categories
and unresolved single-versus-pack products require visible review.

The exact single/pack mapping is a pre-implementation inventory checkpoint using
authorized sources. Do not add an unsolicited catalog-management product to MVP.
Reuse existing configuration where possible; select the smallest auditable mapping
mechanism after inventory. No hardcoded product ID/name exception in report queries.

SP-10 needs a reviewed production classification correction using the existing
workflow, followed by the appropriate snapshot refresh, before claiming permanent
dashboard consistency. No correction/rebuild is authorized by this specification.
If deferred, explicitly show pending classification; do not silently apply the
export exception to sales while implying stored retention already includes it.

## 5. Filters, comparison and aggregation

- Existing allowed country/site and studio selectors; support all authorized
  studios in one selected country. No cross-currency sales total.
- Selected ending month with previous/next arrows and month/year choices.
- History length: 3,6,12. Exactly N calendar-month slots inclusive of ending month,
  ascending left-to-right, including December/January transitions. Missing months
  remain visible as gaps, not shifted out or zero-filled.
- Headline values describe the selected ending month, not the sum of the window.
- All charts and the monthly table share the same history window and scope. No
  comparison with averages, cumulative bars, or mismatched date windows.
- Default proposal: last completed calendar month, six-month history.
- Current month/as-of results are visibly partial; dates after as-of are excluded.
- Recalculate aggregate rates from scoped numerators/denominators, never average
  studio percentages. At all-studio scope, deduplicate conversion clients at that
  scope instead of summing independently calculated studio denominators.
- Source coverage/freshness must be available separately for attendance, purchases
  and membership snapshots. Last record date is not proof of complete reporting.

## 6. Layout proposal

Proposed Analytics card/route: Studio Performance, `/dashboard/studio-performance`
(not created by this delivery). Reuse the current application shell, responsive
toolbar, month controls, Recharts, translations and scoped location selectors.

1. Header: report title and authorized export action; no edit/import controls.
2. Filter bar: country/site, studio, ending month, previous/next,3/6/12months.
3. Compact coverage strip: partial-month and provisional-conversion states; source
   dates/snapshot information available without a large permanent warning block.
4. Four headline figures only: total members, attended trials, retention, service
   sales (last one only with money permission). Clearly identify the ending month.
5. Four sections: Members & trials; Retention & conversion; Attendance; Purchases
   & sales. Switch sections locally; filters and selected month persist.
6. Each section has two main chart panels on desktop, stacked on mobile. Every
   primary metric has one monthly bar/group per month, including rates on a
   separate0–100% axis. No stacked mix of money, rates and counts.
7. Monthly data table below the charts: contextual columns for the active section;
   “All metrics” reveals every CSV field and new metric with horizontal scrolling
   contained to the table. Sticky identifiers on desktop; mobile remains usable.
8. Future authorized drilldown: select a metric/month to view relevant source rows
   in a dialog without resetting filters. No editing required for this report.

| Section | Left panel | Right panel |
| --- | --- | --- |
| Members & trials | Stacked retained/new/reactivated; total labeled | Attended trial classes; unique trial clients available in table |
| Retention & conversion | Not-renewed stacked inactive/unpaid/paid; pending shown if needed | Monthly rate view selector: retention / overall / member / non-member conversion, provisional months labeled |
| Attendance | Grouped no-shows and late cancellations | Stacked private sessions and massages, with component values |
| Purchases & sales | Stacked group-pack/single-group/private-massage purchase counts | Stacked membership/group-pack/single-group/private-massage/trial values, with one currency |

The mockup demonstrates month navigation, all four sections,3/6/12bars, rate
selection, contextual/all-metric tables and a source-detail dialog. Its numbers are
synthetic and must never be used for reconciliation or shipped as fixtures.

### Accepted layout refinement — visible chart series

Owner accepted the general layout and requested independently selectable chart
series on2026-11-30. Native checkbox legend controls are proposed for every
multi-series chart, including the grouped missed-bookings chart. All start on;
retain at least one visible series. Choice persists independently per chart while
switching sections, studios, ending months and history windows within the page.
No requirement to persist choices after reload is added at this step.

For each stacked month, display the sum of visible segments above the bar. One
visible segment displays its own value. Recalculate height, axis and tooltip from
visible series only; preserve the original color for each category. Dense charts
keep top labels readable through compact number formats/rotated placement. The
grouped missed-bookings chart labels each individual bar, not a fabricated stacked
sum. Hiding a series must not remove months or turn missing evidence into zero.

The four headline cards, full monthly table, CSV exports and complete source
breakdowns retain the unfiltered report values. Chart visibility is a presentation
choice, not a new data filter, permission, reclassification, or denominator change.
Rate selectors continue to use their original underlying denominators. Real access
controls still determine which series can be present before these switches apply.

## 7. Access, privacy and read-only behavior

Reuse `analytics/access.py`, `core_data/request_scope.py` and capability evaluation.
Suggested entry is the existing monthly-dashboard capability, with each section
also requiring its existing retention/conversion/attendance/revenue capability.
Money additionally requires `can_view_money`. Final transport policy is documented
before implementation; one bundled endpoint must not expose unrelated domains.
Hidden sections, aliases, charts, CSV exports and totals cannot leak gated fields.

Client names/source detail require existing client-profile authority in addition to
domain permission and location scope. A view-only aggregate user is not entitled to
client drilldown. Aggregate CSV uses authorized aggregate fields only; client-row
exports follow the existing client-export capability. No role grants, backfills or
schema migrations are part of this planning step.

GET report/export must not rebuild snapshots, create profiles, fix source rows,
change mappings, set review flags or otherwise write. Cache keys/invalidation must
include scope, permissions, filters, source/snapshot revisions and classification
version. Reject or expose mixed/stale evidence across imports and snapshot rebuilds
rather than displaying a silently inconsistent report. Query/timing work should be
measured before adding new persistent aggregates or background jobs.

## 8. Delivery steps and acceptance

| Step | Deliverable | Owner gate |
| --- | --- | --- |
| 1 — accepted | Metric dictionary, source/date/classification rules, layout mockup, review list | Review definitions/layout; no implementation yet |
| 2 — ready for owner testing | Read-only report calculations and scoped contract; ambiguous classification inventory exposed for review | Reconcile selected DO/ES months and source corrections with reference report |
| 3 — ready for owner testing | Application page, charts, contextual/all-field table, CSV and aggregate monthly breakdown | Test browser behavior and responsive layout |
| 4 — checks passed, awaiting commit approval | Complete regressions, realistic query timing, access/export/repeat-import verification and handover | Explicit commit/merge/deploy approval |

Each delivery documents “What I did” / “What you should test.” Owner feedback and
acceptance are separate from commit permission. Do not merge existing unrelated
finance patches into this feature.

Required checks for the implementation:

- A prior-month membership still produces current-month member counts; a sale or
  activation this month is not required for every counted member.
- Retained+new+reactivated equals members; not-renewed components reconcile.
- Package purchase in August counts once in August even if used through October.
- A five-private-session pack is one purchase and up to five distinct attendances.
- Member buying an extra class changes single-class purchases/value, not the member
  count a second time. Paid trials contribute trial sales and never pack purchases.
- Membership value100 sold in December and activated in January contributes100 to
  January; non-membership value100 sold in December contributes to December.
- Missing activation/category is visible; refunds/reversals do not silently vanish
  from amounts or inflate positive purchase counts. No retail source added.
-3/6/12 exact slots, year boundaries, missing data, partial months and immature
  conversion cohorts; zero-denominator rates display N/A rather than false zero.
- Switch off new/reactivated: retained-only monthly bar labels must equal retained
  values; restore either series and check the visible sum, stable colors, rescaled
  axis and preserved table/cards. Repeat for not-renewed, private/massage, purchase
  and sales stacks, including phone/12-month labels and keyboard checkbox access.
- Repeated/updated imports preserve canonical counts and refresh the report;
  snapshot staleness is exposed without a GET-triggered rebuild.
- Unauthorized site/studio IDs, source dialogs, money fields, alternate endpoints,
  exports and cache reuse fail closed. No PII in aggregate-only payloads.

## 9. Review items before Step 2

1. Accept/adjust the compact four-section layout, default six-month window and
   contextual table with an All metrics option.
2. Proposed: show paid trial values as a separate sales segment so the sales total
   is exhaustive. This is the only newly proposed sales presentation decision.
3. Verify the specific single-versus-pack product inventory and the normal workflow
   for the approved Spanish membership correction before permanent calculations.

No financial-result, expense, bank/cash, assignment/ownership, automated CRM closure
or future Finance analytics scope is added by this report.

## 10. Step 1 delivery record

2026-11-30: specification and standalone layout prepared on the two isolated
`feature/studio-performance-dashboard` worktrees. General layout accepted by the
owner; requested per-series chart switches implemented in the mockup and documented
as SP-11. Refinement/definition review pending before application implementation.
Browser-checked month windows/sections, source-value dialog, rate selector, EUR
scope, all-field table, partial-month state, demo money hiding and narrow-screen
layout. The preview has synthetic values only. There is no backend/frontend
application implementation to test at this stage and no database was accessed.
No migrations, rebuilds, role/configuration changes, commits, pushes or deployment.

Series refinement verification: retained-only top labels matched all retained
table values; restoring New produced the expected sum. Colors stayed stable and
cards/table stayed complete. Private-only attendance and partial sales stacks
matched their source table values. Twelve-month phone slots/labels remained usable.

Canonical document: backend `docs/STUDIO_PERFORMANCE_DASHBOARD.md`.
Preview: frontend `docs/studio-performance/index.html` and `README.md`.
Working folders: workspace `.studio-performance/backend` and
`.studio-performance/frontend`. Original checkout branches/working changes are
preserved; do not run application development on the unrelated original branches.


## 11. Step 2 delivery record

2026-11-30: owner approved the layout and series switches and authorized staged
implementation with tests before each commit. Read-only calculations, scoped
JSON/CSV contract and optional pricing-option classification selector are prepared.
See `STUDIO_PERFORMANCE_STEP2.md` for transport/access decisions, validation and
owner tests. Paid trials remain a distinct sales segment in the approved layout.
The temporary calculation review precedes the final dashboard page. Classification
exceptions and snapshot freshness remain explicit; source settings were not silently
corrected. No commit, push or deployment; Step 3 awaits owner acceptance.


## 12. Step 3 delivery record

2026-11-30: owner authorized integrating the dashboard in the existing application
on the feature branch, with owner testing before commits. Frontend route
`/dashboard/studio-performance` and hub card use the existing app login/shell and
monthly entry capability, plus the Step2 section/money/export gates. Bilingual
filters, four sections, chart toggles, visible-stack totals, rate selector, monthly
table, aggregate monthly dialog and CSV are delivered. Aggregate dialog reuses the
authorized report payload; no client detail was added. Scope/permission changes
discard displayed results. Long chart ranges scroll inside panels on phones.

No backend calculation or source-data changes in this step. Frontend checks:
128tests passed, one pre-existing skip; dashboard lint clean; optimized build
passed. Browser checks and owner test checklist are in frontend
`docs/studio-performance/README.md`. Source/classification and conservative snapshot
freshness warnings remain explicit. No commits, push or deployment. Step4 release
validation follows owner review and corrections.

## 13. Owner UI refinement — 2026-12-01

Owner requested larger bar totals, Spanish Abandonados/No-show terminology,
effective-versus-missed attendance subtabs and paired service sales charts with
shared category controls. These changes remain uncommitted on the same branch.

The two sales charts now cover identical six classifications in units and value.
`sales_units` is an additive monthly-authority aggregate: positive quantity,
non-negative-value service-purchase records, one record/pack = one unit. Membership
units follow activation month; all other units follow sale month, matching the
value chart. This is a sales-record count, separate from snapshot member counts
and the retained/new/reactivated population. Free trials can add units with zero
value; refunds/reversals affect signed value and do not add positive units. Missing
classification/activation stays unresolved. Prior nonmembership purchase counts
remain available unchanged. CSV includes the authorized new aggregate fields.
No source correction, schema migration or new permission is required.

Effective attendance is all attended visits, excluding no-shows/late cancels.
Private/massage attendances are a subset shown separately; charts are not additive.
Three/six-month totals use16px, twelve-month13px;12-month monetary labels use K/M,
while exact amounts remain in tooltip/table/CSV. Shared chart filters preserve
complete table/card/export figures and never hide the last category.

Validation for this refinement:126analytics tests passed and one PostgreSQL-only
test skipped on SQLite;131frontend tests passed, one existing skip; dashboard lint
clean and optimized build passed. Browser checked shared-filter changes in both
charts,12-month compact money labels, effective attendance and missed-booking tabs.
Owner testing pending. No commit, push, deployment or production database access.

2026-12-01 further owner refinement: Attendance navigation is Group vs Private &
massages; each tab shows attended visits and missed bookings for its category.
Added group_attended and group/private/massage no_show/late_cancel aggregates under
existing attendance authority. Existing global attendance figures are preserved.
Ambiguous classification remains outside category breakdowns, within global totals.
Contextual table follows attendance category; All metrics/CSV retain all totals.
Chart labels anchor to an actual visible stack segment's center instead of a
separate invisible label bar. No database migration or source changes. Analytics
regressions126passed/1PostgreSQL-only skipped; frontend132passed/1existing skipped.
Owner review pending, with no commit, push or deployment.


## 14. Final validation — 2026-12-01

Owner accepted the unified sales card and authorized final checks before committing.
See `STUDIO_PERFORMANCE_FINAL_CHECKS.md` for tests, scope/privacy/export evidence,
independent October snapshot reconciliation, timings and safe release boundaries.
No application-code blocker identified. Seven local Spanish catalog records remain
pending explicit classification; no source correction or rebuild was performed.
Commit approval remains separate; no commit, push or deployment.

Final combined PostgreSQL run:613tests passed, no skips/failures. Frontend132passed,
1existing skip. Migration drift and diff checks passed. Ready for commit approval;
known local Spanish catalog follow-up is documented separately.

Owner presentation override2026-12-01: hide the persistent snapshot-refresh alert
and Data access scope notice on Studio Performance. Keep actual permission/scope
enforcement and freshness metadata. This supersedes the earlier alert presentation
requirement and does not authorize source rebuilds or changes.

2026-12-01 publication gate: owner explicitly approved committing the accepted
dashboard on the feature branch and merging/pushing main. Data corrections and
production database actions are not included in these source commits.
