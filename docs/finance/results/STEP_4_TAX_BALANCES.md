# Step 4 — management tax balances, credits and links

2026-12-02. Branch: `feature/finance-results-analytics`, both repositories.
Status: implemented locally; pending owner tests. No commit, push or deployment.

## Owner decisions at this step

- Opening month/credit can stay unconfirmed. This is a studio management tool, not an accounting/tax-return system.
- Preserve every existing expense tax assignment. Start new expense records with an adjustable default: Spain 21%, DR 18%. Apply changes gradually; no historical tax backfill.
- Select existing bank/cash movements and the tax month they settle, to avoid counting payments/refunds twice.
- The percentage answer establishes a tax-input default, not credit eligibility. No company/category offset-vs-cost assumption has been assigned to a real company. Eligibility stays unconfirmed until explicitly configured.

## Delivered UI and endpoints

Results has a **Tax balances and assumptions** dialog with Setup, Credit rules, and Movements and adjustments. Existing edit/settings/reopen permissions apply; there are no new role grants outside the isolated synthetic review account.

- `GET /api/finance/tax-ledger/?company=ID`: setup and settings authority.
- `POST /api/finance/tax-ledger/setup/?company=ID`: default expense rate, optional opening month/credit, notes; expected revision required.
- `/api/finance/purchase-tax-policies/`: existing configuration-style dated policy create/edit/archive flow. Company or category scope; unknown/offset/cost treatment. Subcategory overrides category, which overrides company. An explicitly unknown override blocks inference from a broader known rule. Rules use complete management months and cannot overlap within the same category scope.
- `POST /api/finance/tax-ledger/settlement/?company=ID`: explicit source movement + kind + month/amount allocations + reason + expected movement revision.
- `POST /api/finance/tax-ledger/adjustment/?company=ID`: explicit increase, decrease or write-off, month, amount, reason and idempotency key.
- `POST /api/finance/tax-ledger/void/?company=ID`: reverse a link/adjustment without deletion; reason and expected revision required.
- `GET /api/finance/tax-ledger/events/?company=ID`: scoped records/history, including actor, date and before/after changes. Numeric formatting differences are not presented as business changes.

Migration 0025 adds TaxSetup, PurchaseTaxPolicy, TaxSettlement, TaxAdjustment and optional expense credit override/origin fields. No existing source amount, tax input or review flag is rewritten. The migration was applied only to the isolated local review database.

## New expense defaults and exceptions

No setup row: use the owner-approved country default for new ordinary entries (21/18). Saved setup can choose another percentage or disable the default. Ordinary imports initialize the rate once when a new debit is created; overlapping/reused entries keep their existing inputs. Historical migration entries remain unspecified. Defaults are cached once per import/account operation, avoiding per-row settings lookups.

New manual expense forms display the default. Unedited defaults are resolved server-side with a stale-default check; an idempotent retry returns its original entry even if settings subsequently changed. Explicit No tax, Unknown, percentage or manual amount always wins. Manual fact edits preserve an existing annotation rather than applying a new default.

`tax_origin=company_default` marks an estimate; explicit operational recognition records `default_reviewed`. Explicit tax edits record manual origin. Default estimates are visible in result coverage and do not claim imported invoice tax evidence.

The optional Credit exception under expense tax permits a creditable amount from zero to that expense's included tax. Empty uses the policy. It does not change gross or included tax and follows the same edit/review lock. Source corrections can never turn an invalid override into an automatic credit.

## Monthly calculations

A monthly comparison always uses **expense tax paid − sales tax collected**, whenever both are known. It is labelled a comparison, not an agency-confirmed credit or refund claim. It remains useful without an opening balance.

Purchase rules resolve known included tax into creditable tax and tax borne as company cost. Zero tax has zero credit/cost without requiring a rule. Unknown input/eligibility stays null and provisional. Non-recoverable purchase tax remains below the operating activity result, as agreed.

With an explicit opening month and non-null opening credit (zero must be entered deliberately), derive the chain chronologically:

- available credit = opening + current eligible purchase tax + explicit increases − decreases − write-offs;
- credit used = min(max(available, 0), output tax);
- payable for that month = max(output tax − available, 0);
- closing credit = max(available − output tax, 0) − explicitly linked tax refunds.

Credits carry forward without automatic expiry. Corrections to an earlier month recalculate later management balances. Missing earlier information blocks the affected carry-forward and identifies the blocking month; it never silently starts a later month at zero. Months before the opening anchor stay unconfirmed.

Credit decreases can reveal an additional payable; they do not automatically create an expense. An explicit write-off is a cost below operating activity and reduces the credit once. A write-off above known available credit stays pending rather than manufacturing a tax debt. A refund above available credit also stays pending. Tax payable is never subtracted again from an already tax-exclusive profit result.

## Settlements and source preservation

A settlement references a complete, editable/unreviewed, unreconciled movement in the same company/currency. Payments require an expense debit; refunds require a refund/extraordinary credit. Reviewed entries must first be reopened through the existing authority. The actual bank date remains independent from the assigned management tax month.

A movement can have only one active tax link. Its full principal can be allocated across up to 60 distinct months, allowing a quarterly payment to cover monthly management periods. Partial/mixed tax/fee amounts are deliberately unsupported: leave them for a separate split review and do not create duplicate money entries. Separate fee rows remain expenses.

Active links exclude their principal from ordinary/extraordinary result flows. They create no bank/cash transaction. Payments reduce that tax month's outstanding payable; excess payments are shown separately and are not automatically carried as an eligible tax credit. Refunds consume the linked month's credit and propagate forward.

Settlement figures are explicitly **linked posted movements to date**, not cash movements made within the displayed tax month. The list shows source bank date/account/amount alongside tax-month allocations. These figures do not amend any filed return.

Links snapshot source facts, advance the money revision and create bank/configuration events. Linked sources cannot be changed/voided/corrected until unlinked. Business assignments are locked except recognition and description. Recognized links require an authorized reopen before unlinking. Stale or externally changed source evidence makes the balance pending. Voided links remain in history and allow a corrected new link without deletion.

## Access, concurrency and performance

- Aggregate tax results retain Finance + View Money and full-company scope; no sensitive-detail grant is needed for totals.
- Setup, credit policies and adjustments require company-wide finance-settings authority. Sensitive category rules retain the existing category authority check.
- Links require edit + bank + sensitive + full account scope. Reversal additionally requires reopen authority. Partial studio grants cannot use company ledger endpoints.
- Detailed link/history data is filtered by bank/sensitive or settings authority. No source contents leak through aggregate results.
- Writers use company/account/movement locks and expected revisions. Adjustments use unique request keys; retries cannot duplicate credit.
- GETs do not post credits, rewrite expenses, generate transactions or amend closures. Existing read-only repeatable-read result snapshots are reused where supported.
- Historical carry-forward reads its required source period once, not a full rebuild per month. Pending-import counts use three batched queries rather than three queries per month. A 600-month guard bounds an accidental opening range.

## Verification

- Full finance suite: 505 tests run, 6 PostgreSQL-only skips, no failures before final display-only history/source-label refinements.
- Cases cover payable/credit signs, carry-forward, historical corrections, unknown setup/eligibility, expense-tax cost below activity, category precedence, bounded overrides, settlement deduplication, review/scope/reopen protection, source changes, allocations, excess refunds/write-offs, idempotent adjustments, reversal history, defaults, historical preservation and stale-default retries.
- Final focused tax-ledger/manual-money run: 28 tests passed after the history/source-label refinements. Targeted frontend lint and optimized build passed after the final UI changes. Migration consistency and diff checks passed.
- Browser: saved 18% with opening month/credit left blank; saved a dated Unknown credit rule; linked the existing synthetic payment for 100; created and voided a one-unit synthetic test adjustment; verified actor/date/before-after history. No opening or recovery assumption was confirmed.
- PostgreSQL concurrency/index checks remain a release gate. No real operating-company or production database was accessed.

## Owner tests

Use `http://127.0.0.1:3049/finance/results`, same local credentials, and the Example tax review companies.

1. Open Tax balances and assumptions. Confirm DR 18% / Spain 21% defaults and blank/unconfirmed opening values.
2. Create a new expense; check its default percentage, then override it. Existing expenses should retain their previous tax inputs.
3. Compare expense tax paid and sales tax collected. Credit carry-forward stays pending until opening and rules are explicitly set. For a synthetic test only, an opening/rule can be entered and later changed with history retained.
4. Inspect the linked **Example tax payment for linking** under Movements and adjustments. Unlink/relink with a reason and check it never creates another movement or another expense.
5. Inspect tax change history. The one-unit UI-test adjustment is voided, not an active credit.

Steps 1–3 were accepted. Step 4 is pending owner review; no commit is authorized. Next is Step 5 studio allocation and real expense drill-down/trends, followed by Step 6 full validation/release gates. Actual-source tax treatment and production balances still require owner validation; this feature does not prepare tax returns.

## Owner scope revision — 2026-12-02

The owner found the tax-balance interface too large and complex for the intended
studio management use. Hide it from the results UI: opening/closing credit,
credit usage/adjustments, payable, settlement/refund totals, outstanding balances
and overpayments, plus the Tax balances and assumptions entry point. The creditable
purchase-tax row and credit-chain-only coverage messages are also hidden. Keep the
simple sales-tax / expense-tax comparison, tax-cost adjustment and management
result. A nonzero existing write-off remains visible as Other tax adjustments so
an applied cost is never silently omitted from the statement.

This is a presentation/scope deferral. Preserve tax setup, policies, source links,
history and backend calculations. Do not erase data, infer eligibility, or change
profit/settlement treatment. The hidden interface remains in the branch for later
reuse, with no results-page entry point. Relevant missing tax inputs or costs
still remain pending; hiding the balance does not convert unknown tax into zero.

### Tax analysis disclosure — 2026-12-03

Tax analysis is now collapsed by default, with a keyboard-accessible heading and
chevron to expand/collapse the existing breakdown. Operating activity and final
management results remain outside the disclosure and always visible. This changes
presentation only; amounts, tax calculations and pending-input behavior are unchanged.
