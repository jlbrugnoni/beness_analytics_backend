# One-time historical management-tax setup

Owner request approved 2026-12-06. Implemented on feature/finance-results-analytics;
uncommitted. This is a management assumption applied by an explicit preview/apply
workflow, not an assertion about statutory tax eligibility or a tax filing tool.

## Approved defaults

| Company market | Sales | Expenses (tax included) | Purchase-tax management treatment |
| --- | --- | --- | --- |
| Dominican Republic | 0%, exempt/no tax | 18% | Company cost below operating activity |
| Spain | 21% included | 21% | Offset collected sales tax |

Only active expense movements with unspecified tax receive the rate. Explicit
no-tax, percentage and manual tax entries are preserved. Linked tax settlements,
internal transfers, refunds and credit movements are excluded. Invalid amount or
currency records are skipped and counted. No source total, bank description,
expense month, category, studio, operational review or reconciliation state is
changed. Missing operational fields remain missing; this tool does not approve
or invent them. Later exceptions use existing edit/reopen permissions and history.

The company's future expense default is updated too. Existing company-wide sales
and purchase-tax policies are deactivated with history, then replaced by the agreed
all-period baseline. Category-specific purchase-tax exceptions and manual credit
exceptions are preserved and disclosed in the preview. Opening balances, existing
credit adjustments and source links are preserved; unknown openings stay unknown.

## Spain source preservation

Raw Mindbody `_tax` fields and imported sales are never rewritten. A new explicit
`TaxSetup.use_sales_tax_profile` setting opts the financial results adapter into
the dated company TaxProfile. This calculates tax from the paid gross amount,
then allocates cents across split payments once. Studio Performance and daily
closure gross collections retain their source behavior. The result metadata and
coverage distinguish owner-approved management assumptions from report tax.
Without the opt-in, the previous source-tax behavior remains unchanged.

## Access, deployment and one-time behavior

Environment switch: `FINANCE_HISTORICAL_TAX_SETUP_ENABLED`, default **False**.
The server hides/disables the endpoint when off; no separate browser-only switch
can bypass it. The Initial setup page shows the tool only when its availability
endpoint and the existing permissions allow it. It requires migration permission,
company-wide settings, edit/reopen, bank-account and sensitive-finance access, with
full visibility of all company accounts. No new user/group permission is created.

Apply finance migration **0026_historical_tax_defaults** after 0024/0025 before
running the new backend. Enable the switch only while the approved administrator
uses the tool, then turn it off and restart/redeploy the backend. Completed markers
remain stored per company. Old setup clients preserve the sales-profile opt-in.

The owner reviews a signed, user/company-bound, one-hour preview before clicking
Apply once. A company/account lock and fresh state digest reject stale previews.
A persisted completion marker prevents rerunning a different migration plan;
retries of the same applied preview return the previous completion without new
writes. A failure rolls back expense annotations, policies, marker and audit events
together. Each changed expense advances its revision and has a before/after bank
event; settings and policy replacement also receive configuration history.

## Local delivery / tests

- Runtime-only operational settings enable the flag in the existing authorized
  local test database. Schema migration 0026 is applied locally.
- Read-only previews for both existing companies succeeded. **No historical defaults
  have been applied to those companies by the agent.** Owner applies from the UI.
- Full SQLite finance suite: **539 tests passed, 8 PostgreSQL-only skips**.
- PostgreSQL setup/schema suite: **8 tests passed**, including concurrent apply,
  idempotent replay, stale-preview rejection, transaction rollback, permission/flag
  denial, preserved known tax/review/source fields and Spain source-tax isolation.
- Optimized Next build passed. Changed frontend component lint passed.
- No production access, commit, push or deployment.

## Owner test

1. Refresh the local app. Open Finance → Initial setup and choose Beness Dominicana.
2. Select Preview tax setup. Verify 0% sales / 18% expense tax and company-cost
   treatment, plus updated/preserved/skipped counts. Close should make no changes.
3. Generate a fresh preview and select Apply once to this company.
4. Repeat for Beness España: 21% sales / 21% expenses, offset treatment.
5. Refresh Financial results and switch income/expenses to Net (tax excluded).
   Check the separate tax-cost adjustment in DR, and Spain's 21%-inclusive split.
6. Reopen a reviewed expense using normal permissions and change a rare exception
   to 10%, no tax, or a manual amount. Verify the result and its audit history.
7. Revisit the preview: the company should say the setup is already applied.
   Unrelated pending imports, invoice links, fee mappings or classifications are
   still separate checks. The setup does not conceal those gaps.
