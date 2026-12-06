# Step 6 — final technical checks and release gates

2026-12-03. Both repositories: `feature/finance-results-analytics`.
Steps 1–5 and the before/after-administration UI accepted by the owner.
No commit, merge, push or deployment performed. This document is the current
readiness assessment; earlier delivery documents describe the state at each step.

## Validation performed

- SQLite full finance regression before the final new checks: 523 tests passed,
  six PostgreSQL-only skips.
- Final **PostgreSQL finance regression: 528 tests passed, no skips**. It used a
  newly initialized, localhost-only disposable cluster and synthetic test databases;
  no application or production database was accessed.
- Includes existing bank/invoice/payment concurrent-posting checks, a new report
  snapshot test (a concurrent source correction cannot combine old revenue and new
  expense values), and a real migration preservation test from finance 0023 through
  0024/0025. Reviewed status, assigned month/studio, descriptions, original source
  and event count survive; historical tax remains unknown, without a rate backfill.
- Export/allocation checks verify permission denial, studio scope, no raw sensitive
  source rows, signed amounts, pending-versus-zero, CSV formula escaping, stable
  month order and equality with API totals.
- Django system check and migration consistency passed. Backend/frontend diff
  whitespace checks passed. Optimized frontend build and lint of changed finance
  components passed without errors or warnings.
- Browser download verified for Example allocation review DO / company total /
  December 2026: 36 aggregate CSV rows, December then November, sales 4,000.00 and
  final management result 2,060.00 in each month. Studio/detail/before-after browser
  checks from Step 5 remain valid. CSV has no individual expense descriptions or
  customer/salary rows.

## Completed CSV export

`GET /api/finance/results/export/` accepts the same company, studio, month and
2/6/12-period filters as the result API. It requires the existing financial export
capability in addition to financial/money access and applies the same server-side
scope. The UI exports its two displayed months. UTF-8 BOM supports Excel; column
names/metric codes are stable English identifiers. Unknown amounts are blank with
`status=pending`; zero remains numeric zero. Expense/fee deductions are negative.

Rows include category/subcategory breakdowns and statement subtotals, not separate
transactions to sum indiscriminately. `section` and `metric` identify each row's
meaning. Both months include provisional status and coverage issue codes. Tax
analysis is included, but hidden company credit/settlement balances are not exported.

The button appears only for users with `can_export_finance`. The capability was
enabled only for the isolated synthetic review account to test download; no existing
operational or production user/group grants were changed.

## Remaining gates — do not equate passing tests with production acceptance

1. **Real-source comparison:** compare a complete DR month and a complete Spain
   month against the owner's reviewed records, including income, direct/shared
   expenses, fees, classifications and studio/company sums. This run used synthetic
   data and does not certify production balances or source completeness.
2. **Original-transaction refund/reimbursement linkage:** current bank customer
   refunds and supplier reimbursements do not have a completed original-transaction
   linking workflow. Affected results remain explicitly pending. Cancelled invoices
   remove the original paid allocation once; processing-fee treatment remains
   pending. Completing the approved historical attribution requires a separate
   linked-adjustment delivery and owner test, not a claim that Step 6 tests solved it.
3. **Tax data completeness:** older/migration expenses retain unknown tax inputs.
   Purchase-tax cost treatment also remains pending when no eligible/cost rule or
   explicit exception exists. Opening credits may remain unconfirmed as agreed;
   those hidden balances are not a requirement for a known operating subtotal.
4. **Rollout:** the results navigation/page remains gated by the build-time
   `NEXT_PUBLIC_FINANCE_RESULTS_PREVIEW=1` flag. For a later authorized deployment,
   keep existing backend `FINANCE_ENABLED`/permissions, apply migrations 0024/0025
   using the established pre-deploy migration step, and enable the frontend flag at
   build time. No local database or synthetic account/configuration is shipped.
5. **Authorization:** owner tests of the completed CSV and explicit commit/merge/
   deployment instructions are still required. A feature-branch checkpoint commit
   can preserve the tested work without asserting full production release readiness.

## Suggested owner test

Refresh the local results page; select Example allocation review DO, December 2026.
Export company total, then each studio. Check the selected/prior month, currency,
known zero versus blank pending values, and before/administration/after amounts.
The existing Step 5 document lists the expected studio figures.

## Direct local-data pilot — 2026-12-06

Owner authorized direct use of the existing disposable local deployment database,
without making a backup/copy. The active deployment was confirmed to use
`.local-crm/working.sqlite3`; the older `.local-finance/finance.sqlite3` is a separate
file. The results preview on ports 3049/8039 now uses that same existing local test
database via runtime-only `results_operational_local_settings`, not the synthetic
layout database. Local configuration/database files and financial contents are not
part of the repository changes.

Applied finance migrations 0023–0025 only. Pre/post hashes over every existing column
of movements, classifications, invoices and receipts match exactly, including review
flags, source facts and assignments. No backup, reset, historical tax backfill,
new user/permission grant or production access was performed.

Read-only API smoke checks succeeded for Beness Dominicana / September 2026 and
Beness España / October 2026, using an existing authorized local user. Existing
inputs leave exact results pending: historical expense tax, some DR invoice/payment
coverage, category/expense-month review, Spain fee policies and unresolved bank
import decisions. These were reported, not silently corrected. This verifies local
connectivity and real-record parsing; it does not complete the Excel reconciliation
or the original-transaction refund-linking gate. The previous synthetic preview
login does not exist in this database; use the existing local-deployment credentials.

## Owner refinement — recorded amounts stay visible (2026-12-06)

A missing invoice/payment link or historical expense tax must not make the month
look empty. The statement now leads with Recorded totals (tax included): posted
sales payments and recorded expense amounts for each displayed month/selection.
These rows reuse the existing scoped `sales_gross` / `expense_gross` aggregates,
include 6/12-month charts, and explicitly describe completeness as provisional.
Studio figures remain limited to available direct/allocated amounts in that scope;
pending assignment/allocation checks remain visible.

A compact pending summary appears alongside each month's totals, prioritizing
missing expense tax, invoice payment coverage, payment links and classification.
The rest can be expanded. These are individual check counts, not a sum of unique
records. The separate Calculation excluding tax section retains unknown net and
final values as pending. No gross total is substituted into a net result, and no
historical tax rate/review flag is changed automatically.

CSV includes the same two recorded rows under `section=recorded_totals`, with
`status=recorded`, while unknown calculated amounts stay blank and pending. The
recorded status describes observed posted amounts, not certified report coverage.
31 focused result/allocation/export tests passed, including the incomplete-invoice
and unknown-tax combination; optimized frontend build passed. The available browser
session requires the owner's existing local login after the database switch, so
this refinement's real-data visual acceptance remains an owner check.

## Owner refinement — recorded hierarchy, no duplicate summary (2026-12-06)

The separate Recorded totals section was redundant and did not make category rows
usable when tax was unknown. It is removed. Income and operating-expense hierarchy
now default to Recorded (tax included), with a compact basis selector offering Net
(tax excluded). Every displayed month/category/subcategory and its chart uses the
same selected basis. Missing category rows in one comparison month remain true
zero, rather than inheriting the other month's gross amount.

The recorded operating-expense subtotal is computed in server Decimal from those
category groups. It excludes expenses explicitly classified as extraordinary;
classification-pending expenses remain visible and flagged. All-expense gross totals
remain available in coverage/export. A genuinely unknown studio allocation remains
pending even in recorded mode; zero is not substituted for an unknown allocation.

Calculated studio/company results and tax/final adjustments stay explicitly
separated under Calculated results (tax excluded). Missing calculated values render
as Pending/Pendiente, not empty-looking dashes. This display change does not infer
historical tax, require every record to be reviewed, or fabricate a final profit.
CSV includes recorded category/subcategory rows and subtotal alongside explicit net
rows, with distinct metric/section identifiers.

34 focused tests passed, plus optimized frontend build. Real local October DR
read-only check confirms all recorded category amounts are available and category,
subcategory and operating subtotal amounts reconcile. No operational records,
review states or source classifications were automatically modified. No commit.

## Current owner-approved management scope — 2026-12-06

The owner has accepted a provisional management estimate in place of blocking
the whole month for incomplete source reviews. The prior strict release-blocking
interpretation for invoice links/tax completeness is superseded for the main
statement. Those checks remain visible warnings and strict diagnostics; missing
refund linkage and unposted records can change estimates and remain disclosed.
See [current calculation and test contract](PROVISIONAL_MANAGEMENT_RESULTS.md).
