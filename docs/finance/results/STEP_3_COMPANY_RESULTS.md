# Step 3 — read-only monthly company results

2026-12-02. Branch: `feature/finance-results-analytics` in both repositories.
Status: implemented locally, pending owner review. No commit, push or deployment.

## Delivered

- `GET /api/finance/results/companies/`: company-wide result scopes.
- `GET /api/finance/results/?company=ID&month=YYYY-MM&months=2|6|12`: aggregate statement and chart data.
- Existing `/finance/results` now uses those APIs, not browser-generated figures. Selected month stays left; preceding month stays right. The existing local feature flag remains the navigation gate during development.
- Actual catalog names/subcategories, operating net expense totals, sales tax and recorded purchase tax, dated estimated withheld fees, extraordinary flows and calculation coverage.
- Income, expense totals and category/subcategory amounts open aggregate charts. Individual expense drill-down and studio allocation remain Step 5. Removed the unused synthetic browser calculation module.

## Recognition and source contracts

**DR:** active Alegra receipt allocations, counted by payment date. Multiple dates contribute only their paid amounts to each month. Bank/cash customer collections are not added again. Invoice totals provide coverage checks, not a second revenue source. Missing invoice links remain flagged. A paid invoice without receipt coverage keeps the result pending.

The existing Alegra item parser does not retain tax breakdown columns. This step resolves sales tax from exactly one active company TaxProfile covering each payment date; no matching/known policy means pending net sales, not an inferred zero. DR no-tax treatment must therefore be explicitly configured. An inclusive policy is a configured calculation rounded per receipt, not a claim that item-level source tax was imported. Actual Alegra tax-field import support requires a source sample if needed beyond the current DR no-tax case.

**Spain:** the existing Mindbody Finance adapter groups the latest completed sales snapshot and preserves overlapping-report behavior. Its deduplicated item tax comes from the report's `_tax` amounts; an explicitly missing tax value is pending, not zero. Split-method item slices conserve item tax once. This is paid sales by sale/payment date, not the activation-month Studio Performance measure. Multiple active finance companies sharing one Mindbody site are rejected to avoid duplicate authority.

**Expenses:** use assigned expense month, across every company bank/cash account. Original bank date remains independent. Active expenses are counted once. Leaf category treatment controls operating/extraordinary classification; unknown treatment or missing expense month is visible and blocks an exact affected result. Sensitive-category aggregates are included, with no raw item/customer/salary details exposed.

Tax input uses the Step 2 backend Decimal breakdown. Unknown tax makes the net group/total pending; known partial expense/tax amounts remain available in coverage. Unknown tax on an explicitly extraordinary expense does not hide an otherwise known operating result, but blocks the final extraordinary/tax-adjusted result.

## Fees, exclusions and corrections

- Withheld fees reuse the existing daily/payment-method estimate and dated FeePolicy. Full deposits contribute zero withheld fee; cash/transfer without a withholding policy use the existing zero-withholding convention. Unknown method/policy yields a pending fee, not zero. Nonzero estimated fees mark results provisional.
- Separate bank charges remain ordinary recorded expenses. No extra expense rows are manufactured. Actual withheld-fee replacement/adjustment needs explicit supporting evidence before implementation; this step does not infer it from generic bank debits or overwrite estimates with unrelated fees.
- Internal movement principal is excluded. Extraordinary credits enter the separate extraordinary inflow, never operating sales. Bank/cash collections are the independent closure side.
- A cancelled invoice explicitly treated as refund removes its original receipt allocations once, in their original payment months. Processing-fee treatment remains pending. Other cancellation treatments (pending, no-refund, replacement) are flagged rather than silently inventing revenue treatment.
- Outgoing customer refunds and incoming reimbursements cannot be attributed to an original transaction from the current ledger fields. They are excluded from ordinary expenses/sales and visibly flagged as pending linkage. The result is not declared final. Original-transaction links are a remaining adjustment/release requirement; no auto-amendment of tax returns is performed.
- Pending committed bank/payment/invoice import decisions surface as coverage warnings and block an exact affected activity result. Reports left only in upload preview are not represented as posted money.

## Tax section and limits

Recorded output tax and expense tax can be shown now. Credit eligibility, opening credits, usage, payable/closing credits are null until Step 4, rather than guessed from country. Where total purchase tax is known to be zero, tax cost is also zero; otherwise the tax-cost adjustment/final result remains pending. Tax payable is never subtracted a second time from net profit.

The response always says source coverage is not automatically verified. Empty periods contain zero recorded amounts, not a certification that every report was uploaded. Review warnings do not mutate operational review states. Studio allocations, expense-item details, export, confirmed tax-credit policies, actual fee adjustments and linked historical refunds remain later delivery gates.

## Access, history, concurrency and performance

Aggregate endpoints require Finance + View Money and whole-company site scope. They intentionally do not require sensitive-detail access. A partial studio grant cannot obtain company totals; studio views remain Step 5. All company/currency filters are enforced server-side. No customer names, original descriptions, file contents or unit-level source identifiers are returned. Category names/IDs and aggregate counts provide provenance without bypassing private detail permissions.

GETs do not rebuild membership/source snapshots, write events, create copied sales or alter review/closure flags. Responses use `private, no-store`. On ordinary PostgreSQL requests, report reads use a read-only repeatable-read transaction; SQLite review uses its transaction snapshot. A caller already inside a transaction retains that transaction's isolation. PostgreSQL concurrent-edit validation remains a release gate.

Policies/catalogs are loaded once per report; monthly trends do not invoke the calculation separately for each displayed category. The Mindbody bridge still selects latest complete groups over its source history once per request; production-sized timing/index checks remain required before release.

## Verification

- Initial full finance suite: 487 tests run, 6 PostgreSQL-only skips, no failures.
- New result tests cover paid allocations spanning months, net/gross/tax math, no duplicate bank income, daily fees, unknown inputs, cancellations, extraordinary flows, private aggregate access, partial studio denial, invalid filters, GET-no-write and latest Mindbody/split-item taxes.
- Final focused result suite: 10 tests passed, including unknown extraordinary tax preserving operating activity.
- Targeted Next lint and optimized build passed. No additional schema migration is required for Step 3.
- Browser: DO/ES company selection, selected/previous ordering, recorded income/expenses, pending coverage, and 6/12-month recorded income charts passed.

## Owner tests

Use `http://127.0.0.1:3049/finance/results` and the same local review credentials. Companies remain **Example tax review DO/ES**, containing synthetic persisted source/expense records only. Operational databases and production were not accessed.

1. In December 2026, compare both month columns. DO November has example sales 1,500.00, estimated fee 52.50 and net operating expenses 100.00: activity 1,347.50. December intentionally contains incomplete inputs; owner edits from Step 2 also affect it.
2. Spain November has gross 121.00 / tax 21.00 / net sales 100.00; December gross 242.00 / tax 42.00 / net sales 200.00.
3. Expand categories and open amount charts in both columns. Switch 6/12 months.
4. Expand Calculation coverage to see missing tax/review/treatment and source counts.
5. Edit an expense's month or tax in Records, return/reload Results, and confirm the calculation changes without altering original bank amounts. Missing required operational assignments still use the existing review workflow.

A real complete-month comparison against the owner's Excel remains pending owner-uploaded sources in this isolated environment. Synthetic fixtures validate behavior, not production balances. Owner acceptance precedes the next step and explicit commit authorization is still required.
