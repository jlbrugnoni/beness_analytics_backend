# Finance navigation and extraordinary details

2026-12-06. Owner-requested refinements before PR, on
`feature/finance-results-analytics` in both repositories. No commit or deployment.

## Navigation and selection

Records, Closures and Financial results are primary destinations. Tools contains
Upload reports and Settings. Setup & migration contains Initial setup and Restore /
transfer category catalog. Existing capability gates still apply; this grouping
adds no access. Financial results retains its preview flag.

Company and reporting month travel in navigation URLs and are remembered for the
browser session. Explicit URL values take precedence. Restored company IDs must
exist in the user's authorized company list. Refresh and browser navigation retain
selection. Support pages preserve context when returning to daily work.

Records retains its independent date filters and is not silently restricted to the
reporting month. Applying a date range within one month also selects that month for
Closures and Financial results.

## Extraordinary details

Selected/prior-month extraordinary inflow and outflow amounts open the existing
6/12-month trend dialog, now with contributing records and pagination.

Read-only endpoint: `GET /api/finance/results/extraordinary-details/`, with company,
month, optional studio, kind (inflow/outflow), basis, offset and limit. Default basis
is provisional, matching the management statement. Existing aggregate access,
studio/account scope and sensitive-category restrictions apply server-side. Hidden
source records remain hidden; the dialog discloses restricted details.

Inflows use operation month (bank month fallback), amount received and extraordinary
movement type. Outflows use expense month (bank month fallback), category treatment,
tax assumptions and administration allocation from the statement. Ordinary customer
receipts, transfers, refunds/reimbursements and active linked tax settlements are not
silently added. No classification or source data changes.

## Verification and owner test

550 finance tests passed, eight PostgreSQL-only skips. Four new tests cover periods,
estimates, pagination, scope/privacy and settlement exclusion. Optimized frontend
builds and changed-file lint passed. Separate synthetic browser QA confirmed company/
month continuity, refresh/back, upload context, secondary menus and both extraordinary
dialogs. Read-only October checks against both companies in the existing local testing
database reconciled extraordinary details with the statement; SQLite query-only mode
prevented writes. Production untouched.

Owner test: select company/month in Closures, move to Results and back, then try Tools
and Setup & migration. Open extraordinary amounts in either month and compare records.
Owner accepted the local behavior and authorized commit, merge and push on 2026-12-06.
