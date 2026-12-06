# Financial Results and Analytics

2026-12-02. Branch: feature/finance-results-analytics in both repositories.
Status: Steps 1–5 accepted, including the simplified, collapsed Tax analysis and
before/after-administration comparison. Step 6 technical checks passed; CSV owner
tests, real-source comparison and linked-refund delivery remain open. No commit,
push, deployment, operational source correction, grants to existing users or data
migration is authorized/performed by this step.

## Current sequence

DR operational Finance and Spain V2 are released. Studio Performance is separately
released. This work extends the finance Django app and existing Finance UI; it does
not replace imports, records, cash accounts, review locks, closures or history.
This plan supersedes old pending-phase summaries in ROADMAP/PROGRESS for the new
analytical work. Existing operational release documents remain historical evidence.

| Step | Deliverable | Owner gate |
| --- | --- | --- |
| 1 | Metric/period/tax contract, layout and reference cases | Review in-app illustrative table before implementing calculations |
| 2 | Expense tax capture/configuration, audits and imported-source preservation | Percentage/manual entry, unknown history and correction tests |
| 3 | Monthly company results and provenance API | Compare real complete months to Excel |
| 4 | Monthly tax ledger, opening credits, usage, settlements and adjustments | Confirm actual company tax treatment and carry-forward cases |
| 5 | Studio results, administration allocation and category trends/details | Reconcile studio/company totals and scoped detail |
| 6 | Full regression, historical correction/permission/export checks and release | Explicit commit/merge/deploy authorization |

Each step ends with What I did / What you should test. Owner tests and explicit
commit authorization precede committing/progression. No external review agent was
requested. Preserve existing transactional data and unrelated working changes.

## Accepted decisions

FR-01: One result layout for both companies; show sales/operating expenses excluding
tax. Operating activity result is a custom management subtotal before non-recoverable
purchase tax. Do not label it formal EBITDA without a separate approved definition.

FR-02: Sales less explicit processing fees less net operating expenses = operating
activity result. Subtract non-recoverable purchase tax below that subtotal, then add
extraordinary inflows and subtract extraordinary outflows for final management
result. Tax payable and recoverable credits are separate balance figures; do not
subtract a payable again from an already tax-exclusive result. Internal principal
movements do not create income/expense. Original company expense is counted once.

FR-03: Sales use payment date (owner2026-12-02); normally partial payments occur on
the same day. When payment dates differ, attribute each paid allocation once to its
payment month, not the full invoice on every payment. Invoice data supplies source
facts and tax evidence. Spain uses the existing authoritative Mindbody adapter,
not duplicated Alegra/service-purchase revenue. Activation-month revenue from the
Studio Performance report is NOT this financial module's recognition rule.

FR-04: Expenses use assigned expense month; preserve bank/payment date independently.
Administration uses studio gross-sales weights, before fees and including tax where
charged, in that expense month. Pending zero/non-positive or incomplete allocation
inputs are explicit; no studio-scoped recalculation of company-wide weights.

FR-05: Refunds, late fees and corrections restate the original purchase/transaction
month, including affected allocations, while retaining actual cash/payment dates
and audit history. This management restatement does not automatically amend filed
tax returns. Original transaction links are required; unknown links stay pending.
Tax-period correction policy needs business/accountant confirmation before Step4.

FR-06: Expense totals already include tax. Main entry is a configurable percentage:
net = gross/(1+rate); tax = gross-net. Support Spain21/10/no-tax/other/unknown and
DR18/no-tax/other/unknown as business presets, not statutory universal rules. Manual
TAX AMOUNT override handles mixed rates/rounding without invoice item breakdowns.
net = gross - entered_tax. Preserve gross source facts. New ordinary expense records use the owner-approved adjustable defaults (Spain 21%, DR 18%); existing and migration records are preserved. No automatic historical
backfill. No tax/zero and unknown are distinct. Values and corrections must use
server Decimal/currency rounding, never browser float calculations for posting.

FR-07: All tax paid appears in the tax analysis. Creditable purchase tax and tax
borne by the company are distinct. Recovery rules remain configurable and require
company/category confirmation; a tax rate alone does not establish eligibility.
No compulsory fully/partially recoverable selector in ordinary entry. Manual
exceptions may specify creditable amount; a general percentage/prorata subsystem
is not an MVP requirement without an actual business case. Unknown eligibility
must not silently create a credit or an expense, and final results remain provisional.

FR-08 (original contract; UI simplified by owner on 2026-12-02/03): Monthly
management tax periods remain the calculation basis. The original balance design shows output tax,
all purchase tax, creditable purchase tax, non-creditable tax, opening confirmed
credit, credit applied, estimated payable and closing credit. Company-perspective
signs: negative payable / positive eligible credit. These balances are not profit.
Actual settlements/reimbursements/carry-forward adjustments require explicit links
so bank payments and the analytical tax effects do not get counted twice. An unused
credit is not automatically lost or expensed. No tax filing or expiry assumption.

FR-09: Use a clean statement background with indentation by hierarchy, bold categories and visually prominent result subtotals. Show two aligned month columns: selected/current month first on the left, previous month on the right; selecting a historical month moves both columns together. Categories expand independently, then show subcategory totals. Category amount buttons
open scoped source expenses and 6/12-month trends. Sales income and total operating
expense amounts open aggregate charts only, ending in the clicked month. Keep original expense provenance;
sensitive-category totals can appear, individual salary rows/raw descriptions require
existing sensitive-detail authority. Charts/details/table/export share one scope.
No DOP/EUR blending. Studio allocation and real source drill-down are implemented
in Step 5. Studio views show results before and after administration allocation.

FR-10: Reuse feature flag, finance entry/money capabilities, existing scope and
sensitive/export/edit/reopen/settings gates. Aggregate access must not require the
sensitive-detail permission. No extra capability in Step1. New aggregate endpoints
in later steps must enforce permissions server-side and never rebuild/write on GET.

## Decisions still needed before corresponding implementation

- Source support: validate actual tax breakdown/rate on Alegra invoices and Spain
  Mindbody sales. PricingOption currently has no product tax-rate field; do not
  invent per-product tax facts or blindly apply current company defaults to history.
- Confirm company/category credit eligibility, opening credit balance/date and any
  actual settlement/expiry/refund cases with the owner/accountant before Step4.
- When tax is not yet classified, show missing counts/amounts and provisional totals;
  do not fabricate an exact net result from gross data or treat unknown as zero.
- Expense manual-tax bounds/signed refunds, rounding, historical revisions, reviewed
  locks and concurrent updates are Step2 discovery/test cases.
- Preserve prior sales cancellations/replacements/refunds: remove revenue once and
  do not apply a source cancellation plus bank refund as two reductions.

## Step 1 delivery

In-app route /finance/results is gated behind local NEXT_PUBLIC_FINANCE_RESULTS_PREVIEW=1
and existing finance entry. Synthetic figures only, clearly labeled, no financial
API, settings writes, tax records or real drill-down. Preview currency cases and
assumed credit rules demonstrate layout, not approved tax treatment. Existing source
and settings are unchanged. The preview export action is disabled until real API/
permissions/amount semantics are implemented. Source calculations live in later
backend steps, never promoted from illustrative browser arithmetic.

Validation and owner review instructions: [STEP_1_DELIVERY.md](STEP_1_DELIVERY.md).

Step 2 implementation and test contract: [STEP_2_EXPENSE_TAX.md](STEP_2_EXPENSE_TAX.md).

Step 3 source/aggregation/access contract and owner tests: [STEP_3_COMPANY_RESULTS.md](STEP_3_COMPANY_RESULTS.md).

Step 4 owner decisions, tax-credit calculation and link safeguards: [STEP_4_TAX_BALANCES.md](STEP_4_TAX_BALANCES.md).

Step 5 allocation, privacy and owner tests: [STEP_5_STUDIO_RESULTS.md](STEP_5_STUDIO_RESULTS.md).

Current final checks, export and remaining release gates: [STEP_6_FINAL_CHECKS.md](STEP_6_FINAL_CHECKS.md).

Owner-approved historical management-tax setup (2026-12-06): [HISTORICAL_TAX_SETUP.md](HISTORICAL_TAX_SETUP.md).

2026-12-06 owner revision: main monthly figures are provisional and tax-exclusive
at the operating subtotal. Missing links/classification/periods are warnings, not
whole-month blockers. See [current management calculation contract](PROVISIONAL_MANAGEMENT_RESULTS.md).

Pre-PR navigation and extraordinary drill-downs: [NAVIGATION_AND_EXTRAORDINARY_DETAILS.md](NAVIGATION_AND_EXTRAORDINARY_DETAILS.md).
