# Follow-up and client activity improvements

Status: implemented and owner-tested locally on `feature/follow-up-improvements`; approved for merge to main on 2026-12-10. Both repositories have isolated worktrees created from current main (`71f3ce2` backend, `b50c61d` frontend). Existing finance edits and other worktrees are untouched. The owner authorized merging and pushing both repositories directly to main. No Railway configuration change or database refresh is part of this release.

## Agreed behavior

- Follow-up comparison uses the last meaningful situation when a later month is empty. This also preserves historical not-renewed membership activity and abandoned pack situations; it does not carry those cohorts into monthly dashboard totals. Expiration and the month following pack activity are evaluated, so inactivity can itself be a genuine change. Historical not-renewed situations recheck post-expiration attendance through today; later qualifying purchases remain real changes.
- A month rollover alone does not turn an unresolved attended-trial case into “Status changed → Other”. Follow-up relevance uses the responsible studio's actual trial/purchase history; monthly cohorts remain monthly.
- Genuine post-trial non-trial purchases remain visible for review, including late purchases outside the conversion report's 30-day window. Actual recorded membership evidence can still represent a change. Future records, refunds and another studio's purchases do not convert this studio's trial. Closure is still manual and existing conversion-report/closure policies remain unchanged.
- Trial records remain in purchase history, and attended trial classes count as attendance. Monthly and lifetime purchase counters exclude trial options and invalid/refund records. A pack is one purchase record, irrespective of its credits/quantity.
- The overview adds lifetime attendance and purchase counts, and replaces its monthly spending column with lifetime General Sales spending. Trial payments and recorded refunds remain in spending; service-purchase amounts are not added to General Sales, avoiding double-counting. Monthly General Sales spending remains in monthly details.
- Lifetime means all imported history through the response's as-of date, independent of the selected analysis month. Attendance excludes inactive records, no-shows and late cancellations. Selected studio/site scope and existing money permissions remain enforced.

## Implementation

`analytics/client_overview.py` adds `row.lifetime`:
- `attended_visits`
- `service_purchase_rows`
- `general_sales_spending` (null without money permission)
- `currency`
- `as_of_date`

New ordering fields: `lifetime_visits`, `lifetime_purchases`, `lifetime_spending`. Backend spending ordering remains permission-gated, including the legacy monthly field. Frontend bookmarks using the old monthly spending ordering now select lifetime spending; the API keeps the monthly ordering for compatibility.

New optional nonnegative whole-number filters: `min_lifetime_visits`, `min_lifetime_purchases` (up to 999999999). They apply across the matching collection before category counts, ordering and pagination. Both are under More filters. Cards retain sorting and use a compact historical metrics grid; desktop has sortable historical columns and a local table scroller.

`crm/current_status.py` supplies the common follow-up comparison rule. Board projection reuses the history already loaded by its bulk monthly classifier, adding no board queries. Case details reuse their existing actual-trial/latest-purchase lookups and the same authorized bulk classification projection as the board. The projection considers event/boundary months and existing membership snapshots without per-card queries. `last_meaningful_status` includes `situation_month` to distinguish historical evidence from the current monthly category. `monthly_reason` remains separate from the effective follow-up `reason`; compact dialogs explain pending trials instead of displaying Other. Status badge/filter, case comparison and reason-update eligibility share this result.

Saved original/working case reasons, opening snapshots, interaction history, assignments and closure data are not rewritten. A deliberately reviewed working reason is respected. No model changes or new database migrations are required.

## Verification completed

- Full SQLite regression: 1155 tests, passed, 30 backend/database-specific or retired-suite skips.
- PostgreSQL CRM/workflow/concurrency and client overview/lifetime suite: 430 tests passed, no skips.
- Frontend tests: 139 passed, including matching backend/frontend ordering catalogs, filter URL round trips, money restrictions and compact trial-situation labels.
- Changed frontend files lint clean. Production build passed. Migration drift check: no changes detected.
- Read-only checks on an isolated copy of the existing real local data: ten clients' lifetime/monthly counts and spending matched independent SQL aggregates; changing analysis month preserved lifetime totals; three pending-trial case contexts and reason-update restrictions matched the board. Case/activity/audit hashes were unchanged after reads.
- Historical-situation targeted suite: 24 tests passed, including the final unknown-service attendance regression. Read-only local API checks found 17 historical cases and compared ten board/detail projections successfully; case/activity/audit hashes remained unchanged.
- Browser visual review is pending sign-in to the new preview origin. Do not describe it as completed until recorded below.

Local preview: http://127.0.0.1:3043/loginPage (backend 8043). It uses its own SQLite file under `.follow-up-improvements/runtime`, not Railway development or production. No synthetic users/clients/cases were added to this preview. Automated fixtures exist only in disposable test databases. Private real-data examples and logs are in that runtime directory.

## Owner review after the technical checks

1. Open Clients, select an authorized studio and a month with records. Check that monthly activity counts an attended trial but excludes the trial price option from purchases.
2. Inspect the new historical columns/card figures. Change the month; lifetime values should remain current and unchanged for the same client/studio, while monthly activity changes. Monthly spending should still be visible in details for money-authorized users.
3. Sort by each lifetime field; try descending order and another page. Apply the minimum attendance/purchase filters in More filters, then clear them. Totals/categories/pagination should match the full filtered list.
4. With a user who cannot view money, confirm lifetime spending is absent and its ordering cannot be selected. Check another studio: counts must follow the selected scope.
5. Open a case created for a previous month's attended trial with no subsequent non-trial purchase. It should remain a pending trial, lack the misleading status-change badge, and not offer a reason refresh just because of the month change.
6. Compare a client who did purchase after the trial. The case should still show a genuine change and purchase evidence for manual review. No case should close or have its saved reason rewritten automatically.
7. Repeat the cards/details check on phone/tablet widths and in Spanish. Ensure headings, historical counts, filters, money formatting and close/return behavior remain readable.

Release decision: after successful local owner testing, the owner approved merging both feature branches and pushing directly to main. Retain existing databases and deployment configuration.

## Additional owner checks: historical follow-up situations

- Open a not-renewed / inactive case from an earlier month, with no subsequent purchase or attended visit. An empty current month should leave its situation unchanged and omit the status-change badge.
- A later unpaid or paid attended visit should change that case to the appropriate not-renewed activity reason. No-shows, late cancellations and another studio's activity should not do so.
- A new membership or pack purchase should still flag a genuine change. Pack inactivity can become abandoned and remain meaningful in later empty months.
- Refresh the reason on an eligible returned-attendance case: preserve its original reason/history and clear the badge against the reviewed working reason.

The local preview was refreshed after this extension. No real cases, clients or interactions were created or rewritten during implementation.
