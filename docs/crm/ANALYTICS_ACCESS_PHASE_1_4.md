# Phase 1.4 — analytical access and scoped client response integration

Status: accepted by the owner on 2026-11-20 after the local acceptance checks worked.
Accepted work is being committed on `feature/client-follow-up` in both repositories. No push, merge, deployment or
production writes. No schema migration or automatic existing-user grant migration.

## Changes

Every registered analytics endpoint now has an explicit capability policy, including
aliases, trends, matrices, drill-downs, research exports and rebuild actions. A new
server CSV export makes export authorization authoritative. Permission and selected
location checks execute before report calculation. Invalid IDs are400; inaccessible
IDs are404; absent capabilities are403. Responses are private/no-store.

Dashboard permissions remain independent. Shared monthly/weekly transport may be
called by its standalone sections, but unrelated payload sections are removed/empty.
Trend fields have explicit domain allowlists. Overview summary grants authorize the
overview's own totals; they do not authorize detailed revenue/attendance/retention/
conversion/occupancy payloads. Named client samples/tables and drill-downs additionally
need profile access. A rankings-only user receives rankings, not directory rows or
profiles. Money still requires effective `can_view_money`.

Client identity is scoped using actual permitted attendance, purchases, sales,
monthly metrics or membership snapshots. Displaying a parent site is not evidence.
Explicit entire-site authority can see that site's clients; a selected studio needs
actual association. Directory metrics, lifetime spending, profiles, histories and
rankings all intersect the authorized AND requested location selection. The old
population-only studio filter no longer includes sibling-studio totals. Membership
auxiliary purchase histories and post-expiration attendance use the same scope.

An accessible membership snapshot does not grant access to its source purchase in
another studio. Purchase details/amounts are suppressed if outside scope; unsupported
activity drill-downs return404. Research exports apply the same rule. Occupancy's
unresolved counts and attendance matches are now scoped, including matrix/hour/staff
aggregates. Site-wide calendar closures apply to permitted studios as calendar facts,
without granting access to site-wide client records.

Money masking includes priority calculation: hidden monetary amounts do not produce
high-lifetime-value reasons or contribute to priority scores. Client history/profile
scope is explicitly returned and preserved by frontend links, filter changes and
drill-down requests. Screens explain that totals/spending reflect permitted selected
studios, not unrestricted lifetime totals.

CSV uses the same directory calculation/filtering as the page, calculates once, and
exports the existing directory metrics. Monetary columns are omitted without money
permission. Imported formula-leading text is escaped. Ordinary directory reads do
not grant the server export operation; manual copying of already-visible page data
is outside what an export permission can prevent.

## Shared services and SQLite compatibility

- `core_data.request_scope`: validated requested locations, query intersections,
  studio-evidence client identity and response scope contracts.
- `analytics.access`: complete endpoint policies, shared response boundaries and
  capability caching limited to the current request (no cross-request grant cache).
- `analytics.classification`: pure membership transition and post-expiration activity
  classifiers reused by existing reports. Existing member threshold/precedence and
  paid/unpaid/inactive definitions are unchanged. The new retained/abandoned
  non-member dataset remains Phase2.1 work.
- Directory calculation is separated from page/CSV transport and reused by export.
- Daily grouping uses DateField values directly and truncates DateTimeField values
  only. This fixes the audited SQLite DateField/TruncDate incompatibility while
  preserving datetime grouping behavior.

## Frontend behavior

- Independent routes, navigation and hub cards check the matching effective grant.
  Direct client-profile URLs require profile access. The named retention follow-up
  list requires retention plus profile access. Header client search needs profile access.
- Bundled cards and client-detail controls are hidden when their section/read grant
  is missing. Export controls require the export flag and call the protected CSV API.
- Only authorized sites/studios appear in scoped lookups. Single-studio users are
  automatically selected. Saved selections that have been revoked or belong to a
  previous login are normalized to authorized choices. Existing global-account
  filter preferences remain unchanged.
- English and Spanish scope notices describe the visible totals. Existing flexible
  groups/direct grants remain the policy source; there are no hardcoded CRM roles.

## Endpoint matrix

Alternatives use OR. Detail requirements and location/object checks also apply.
Rebuilds additionally require whole-site authority for site-wide operations;
class-match rebuilding supports an explicitly permitted studio. No-filter partial
studio requests cannot trigger a global rebuild.

| Handler | Effective capability requirement |
| --- | --- |
| `client_export_view` | `can_export_client_data` |
| `client_directory_view` | `can_view_client_dashboard` or `can_view_client_rankings` |
| `client_search_view` | `can_view_client_profiles` |
| `client_profile_view` | `can_view_client_profiles` |
| `client_history_view` | `can_view_client_profiles` |
| `churn_research_dataset_view` | `can_export_client_data` + `can_view_client_profiles` |
| `summary_view` | `can_view_monthly_dashboard` or `can_view_weekly_dashboard` |
| `revenue_view` | `can_view_revenue_dashboard` |
| `attendance_view` | `can_view_attendance_dashboard` |
| `trial_conversion_view` | `can_view_conversion_dashboard` |
| `retention_view` | `can_view_retention_dashboard` |
| `retention_followup_view` | `can_view_retention_dashboard` + `can_view_client_profiles` |
| `retention_followup_activity_view` | `can_view_retention_dashboard` + `can_view_client_profiles` |
| `retention_purchase_history_view` | `can_view_retention_dashboard` + `can_view_client_profiles` |
| `retention_client_purchase_history_view` | `can_view_retention_dashboard` + `can_view_client_profiles` |
| `dashboard_monthly_view` | `can_view_monthly_dashboard` or `can_view_revenue_dashboard` or `can_view_retention_dashboard` or `can_view_conversion_dashboard` |
| `dashboard_monthly_trends_view` | `can_view_monthly_dashboard` or `can_view_revenue_dashboard` or `can_view_retention_dashboard` or `can_view_conversion_dashboard` |
| `dashboard_monthly_retention_tables_view` | `can_view_retention_dashboard` + `can_view_client_profiles` |
| `dashboard_weekly_view` | `can_view_weekly_dashboard` or `can_view_attendance_dashboard` or `can_view_occupancy_dashboard` or `can_view_conversion_dashboard` |
| `dashboard_weekly_trends_view` | `can_view_weekly_dashboard` or `can_view_attendance_dashboard` or `can_view_occupancy_dashboard` or `can_view_conversion_dashboard` |
| `dashboard_weekly_occupancy_hour_matrix_view` | `can_view_occupancy_dashboard` |
| `dashboard_occupancy_view` | `can_view_occupancy_dashboard` |
| `occupation_view` | `can_view_occupancy_dashboard` |
| `weekly_report_view` | `can_view_weekly_report` |
| `unresolved_attendance_matches_view` | `can_edit_data` |
| `rebuild_attendance_class_matches_view` | `can_edit_data` |
| `rebuild_membership_months_view` | `can_edit_data` |
| `rebuild_client_metrics_view` | `can_reset_data` |

Core `/clients/` metadata also requires profile access or the existing upload-data
capability, plus studio-evidence scope. Its basic lookup is not the analytical Clients
dashboard. Existing imported/raw data routes retain their upload/edit gates and money
masking. Finance company/account authorization and the separate finance working-tree
changes were left untouched.

## Existing users and local acceptance data

No dashboard, export, profile or contact grants were automatically applied to the
8 existing snapshot users. Inactive and ordinary Admin behavior remains as accepted:
ordinary Admin gets no new analytical flags by name; active technical superusers
retain full access. Before any production rollout, review and explicitly approve
existing-user compatibility grants. The earlier preview remains a proposal only.

For acceptance, created three synthetic users ONLY in `.local-crm/working.sqlite3`,
after a private SQLite backup. They all have only the Estepona studio, no groups and
no CRM contact permission. Existing8 profiles/grants were verified unchanged.

- `crm-qa-occupancy@local.invalid`: occupancy dashboard only.
- `crm-qa-clients@local.invalid`: Clients dashboard and profiles; no money/export.
- `crm-qa-export@local.invalid`: Clients dashboard/profiles plus money and export.

Credentials are private, mode0600, outside Git:
`.local-crm/PHASE14_TEST_ACCOUNTS.txt`. No credentials, DB, tokens, actual client
exports or private evidence are part of this repository delivery. These QA accounts
are not production roles or a compatibility migration and can be removed after testing.

## Verification

- 166 current backend tests passed across `core_data.test_*`, analytics and finance
  closure/workspace access regressions. New tests cover every registered route's
  default denial, API alias/bundle boundaries, direct object lookups, actual studio
  evidence, selection narrowing, nested histories, monetary masking/revocation,
  source-purchase disclosure, CSV/error paths and rebuild authority.
- The pre-existing obsolete `core_data/tests.py` import of removed models (including
  `Center`) is still excluded from the current-module run, as recorded in Phase1.3.
- 18 frontend capability/route/location tests passed. Changed-file lint passes with
  existing hook dependency warnings. Final isolated production build passed (46 pages),
  without rebuilding the running local dev directory.
- 12 read-only snapshot comparisons passed: occupancy, bundled monthly, client
  directory and retention follow-up in September, October and November2026 against
  accepted Phase1.3 `dd07935`. Removed only new scope metadata before equality checks.
  The old baseline required the date-grouping compatibility fix to run on SQLite;
  no business calculations were changed in that baseline. Evidence is private.
- Local QA API checks with SQLite query_only confirmed October occupancy capacity1632;
  both client QA views return124 scoped clients, with profile/history access; the
  no-money account hides spending and receives403 on export, while export account
  receives200. Occupancy-only is denied clients. No client names printed in evidence.
- Actual localhost HTTP login/report checks passed for all3 QA accounts. Local login
  screen was observed rendering. The complete interactive walkthrough is for owner
  acceptance below; this does not claim a production pilot or browser end-to-end suite.

## Owner tests

Use http://127.0.0.1:3041/loginPage. Credentials are in the private test-account text
file above. Sign out between QA accounts; your existing login remains unchanged.
Choose October2026 for populated reports.

1. Occupancy account: dashboard hub should offer occupancy only. Estepona should be
   selected automatically. Open the monthly chart/matrix. Clients navigation/search
   should be absent; opening `/clients` directly should return to Home.
2. Clients account: open Clients. Only Estepona's scoped clients should appear (124 in
   October). Open a profile and attendance/purchase history. Spending should be hidden
   and there should be no CSV download control. Other studios must not be selectable.
3. Export account: same studio/month/client population. Spending should be visible
   and CSV download should work. The downloaded data must remain within Estepona.
4. Use your normal local technical-admin login to check the existing dashboard/report
   screens, including attendance daily grouping, retention and occupancy comparisons.

The new monthly Clients classifications/tabs and CRM case screens are not part of
this subphase. They remain Phase2 and later. No production/frontdesk rollout is
implied. Owner acceptance on 2026-11-20: “it worked. lets continue”. Commit this subphase,
propose Phase2.1 and await explicit start approval.
