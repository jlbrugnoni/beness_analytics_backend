# Step 2 — tax-inclusive expense entry

2026-12-02. Branch: `feature/finance-results-analytics`, both repositories.
Status: implemented locally, awaiting owner tests. No commit, push or deployment.

## Business contract

- Source expense totals include tax. Imported amounts, bank dates, references and descriptions are unchanged.
- Expense classification supports `unknown`, `no_tax`, `rate`, and `manual` tax input. A missing tax input is not zero tax.
- Percentage calculation: net = gross / (1 + percentage / 100), rounded half up to two currency decimals; tax = gross − rounded net. Current finance accounts use two-decimal DOP/EUR values.
- Manual amount calculation: net = gross − entered tax. Use this for mixed rates or invoice rounding without itemizing the invoice.
- Rate must be greater than zero and at most 100. Use No tax for a zero-tax expense. Manual tax must be nonnegative and cannot exceed the total. All-tax/zero-net entries are allowed.
- Country shortcuts: DR 18%; Spain 21% and 10%. Other percentage supports custom values; shortcuts never automatically classify an expense or establish legal eligibility. No company recovery policy is inferred.
- Ordinary expense tax capture does not require a tax recovery selector. Eligibility, credits, settlements and carry-forward policies remain Step 4.
- Tax unknown/invalid does not reset operational review. Existing migration review flags remain intact; future analytical results must expose pending tax information separately.
- Internal movements, customer receipts and outgoing customer refunds are not ordinary expense-tax entries. Changing an expense to another type clears its expense tax annotation. Original sale/purchase adjustment linkage remains later work.

## Implementation and safety

`BankMovementClassification` receives three additive fields: `tax_mode`, `tax_rate`, `tax_manual_amount` (migration 0024). Existing/new imported expenses default to unknown. No historical backfill, source replacement or reset occurs.

The existing assignment and manual-entry endpoints validate inputs under the existing account/company transaction locks and revision checks. Existing edit, money, sensitive-detail and account scope gates apply. Reviewed records require authorized reopening; reconciled records remain locked.

The API returns a read-only `expense_tax` breakdown with `gross`, `net`, `tax` and `status` (`complete`, `unknown`, `invalid`, `not_applicable`). Browser values are inputs only; persisted monetary calculations use backend Decimal. Raw input changes and original source totals are retained in the existing before/after audit events, with actor, timestamp and optional comment.

Computed amounts are derived from the current source total. Overlap imports preserve annotations. Explicit source corrections recalculate percentage-derived amounts. If a new source total is below an existing manual tax amount, preserve that input/history but return invalid/null net and tax until corrected. Do not silently fabricate a negative net or exact analytical result.

Manual full edits preserve existing tax inputs if omitted by an older client and revalidate them against a changed total. Mode changes clear obsolete inputs. Import matching, balances, closures, operational classification requirements and reviewed flags are unchanged.

## UI

Both the imported expense editor and manual expense create/edit forms contain Tax included in total: Not specified, No tax, country rate shortcuts, Other percentage, or manual tax amount. Saved net/tax/gross appears below the fields. History includes tax mode/input changes. Inputs obey the same read-only/reopen state as other business assignments. The summary explicitly describes saved values, not unsaved edits.

The Step 1 result screen still uses synthetic figures. It is not yet connected to expense tax data.

## Verification

- Full finance suite: 475 tests run, with 6 PostgreSQL-only skips and no failures using the isolated SQLite test configuration, before final additional source-correction/scope cases.
- Additional focused expense-tax tests: source correction, pending invalid manual tax, scoped access and GET-no-write behavior covered. The final focused expense-tax/manual-ledger run passed all 22 tests, including the added cases and older-client mode-change handling.
- Existing review workflow, migration, classification and manual ledger tests passed together (62 tests).
- Next targeted lint, optimized build and finance pagination tests passed.
- Browser: edited an imported example expense at 18% (118 gross → 100 net + 18 tax); switched to manual tax 17.50 (100.50 net); created/reopened a manual cash expense at 18% and verified persisted 100/18/118 breakdown.
- Migration applied only to the fresh synthetic review database. PostgreSQL concurrency/integration checks remain a release gate, not claimed as validated by SQLite.

## What the owner should test

Use `http://127.0.0.1:3049/finance/records` and the existing local review login. Choose **Example tax review DO** or **Example tax review ES**. These companies and all entries are synthetic; no operational records/settings were copied.

1. Open an editable example expense. Try 18% in DR, or 21%/10% in Spain. Confirm saved net + tax = unchanged total.
2. Try Other percentage, manual amount, No tax and Not specified. Manual amount above the total must be rejected.
3. Create a manual cash expense with tax; reopen it and check the saved values.
4. Open the reviewed example. Tax fields must be read-only. Reopen using the existing permission, edit and save/review again.
5. Open Correction history and check tax changes. Operational review and tax completeness are separate.

## Next gate

Owner tests/adjustments precede committing or advancing. Step 3 will connect monthly results to real sources and expose incomplete tax totals. Actual source sales tax evidence must be examined before that work; no automatic historical tax inference is approved.
