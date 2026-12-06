# Step 5 — studio allocation and expense details

2026-12-03. Implemented locally on `feature/finance-results-analytics` in both
repositories. Pending owner tests. No commit, production database access, source
correction, deployment or data reset.

## Business and calculation contract

- Results can show a company total or one permitted studio. Payment-month revenue
  uses the existing financial sources (DR Alegra receipts; Spain Mindbody paid sales).
  Studio comes from the receipt/payment assignment, falling back to the linked DR
  invoice only when the receipt has no studio. Spain split payments retain their
  individual studio assignments and conserve the source sale's explicit tax.
- Direct expenses stay with the assigned studio. Explicit Administration marks a
  shared expense. A shared category default applies only when no explicit studio
  assignment exists; it never overrides an explicit direct assignment.
- Administration weights are company-wide gross sales, before fees, for the
  expense month. They are computed before access projection; restricting a user's
  studios never changes the allocation basis. Negative/zero totals, missing studio
  assignments, incomplete invoice/payment linkage or pending sales import decisions
  keep allocation pending. There is no automatic equal split.
- Each shared expense's net, tax and tax-cost components are distributed in cents
  using the largest remainder, with studio ID as the stable tie-break. Studio gross
  shares equal their distributed net plus tax. All component totals conserve company
  cents. Creditable tax is distributed within each studio's tax share so rounding
  cannot make credit exceed tax paid or create a negative tax cost. Fees are estimated once per company/day/payment-method cell, then distributed
  across its studios; they are not rounded afresh independently per studio.
- Corrections recompute the original expense month's allocation on read; no duplicate
  expense, allocation posting or snapshot is written. Company expenses remain counted
  once. Company credits and tax settlements are never cloned per studio. An existing
  tax write-off is allocated once using the same month basis; invalid/pending basis
  remains pending. The detailed tax ledger remains hidden as agreed in Step 4.
- A studio with no sales gets zero shared cost when the company has a valid positive
  basis. If the company has no valid positive basis, shared category/chart amounts
  remain pending, not zero. Known direct and known allocated administration totals
  are shown separately as supporting rows, without presenting partial totals as final.

## Interface and privacy

The existing results page retains selected month left / previous month right and
collapsed Tax analysis. Studio is a dropdown. Category and subcategory amount dialogs
show the existing 6/12-month chart plus paginated expense records for the clicked
month: original bank date, expense month, descriptions, account/report provenance,
assignment, gross and net. Shared rows in studio views display allocated amounts.
Income and total operating-expense dialogs remain aggregate charts only.

Studio-restricted users receive only permitted studio options, cannot request a
company total or another studio, and do not receive other studios' sales/weights.
Company tax setup/history keeps its separate company-wide guard. Raw expense rows
additionally require existing full-account authority; sensitive category/parent
rows also require sensitive-finance authority. Restricted rows, IDs and descriptions
are omitted, including from accessible record counts. Aggregate chart totals retain
all contributions, with a restricted-detail notice. No new permissions are granted.
GETs are read-only; normal PostgreSQL reads use the existing repeatable-read snapshot.

## Local review example

Open `/finance/results` on port 3049, choose **Example allocation review DO**, December
2026. The new synthetic fixture is additive; existing local test entries are preserved.

| Metric | Company | Example studio DO | Example allocation studio B |
| --- | ---: | ---: | ---: |
| December gross sales | 4,000.00 | 3,000.00 | 1,000.00 |
| December estimated fees | 140.00 | 105.00 | 35.00 |
| December shared administration | 1,000.00 | 750.00 | 250.00 |
| December direct operating costs | 800.00 | 500.00 | 300.00 |
| December operating/final result | 2,060.00 | 1,645.00 | 415.00 |
| November shared administration | 1,000.00 | 500.00 | 500.00 |
| November operating/final result | 2,060.00 | 930.00 | 1,130.00 |

1. Switch company total → each studio; check totals and 75/25 versus 50/50 split.
2. Click administration December/November amounts; the dialog should show that
   month's shared software record and the allocated amount for the selected studio.
   Original bank date can be in the following month, independently of expense month.
3. Expand administration and open the subcategory; confirm the same contributing row.
4. Switch chart 6/12 months. Income/expense-total charts should have no raw record list.
5. Tax analysis starts collapsed. Final result remains visible.
6. Optional real-source owner review remains a release gate. No production data was
   used to assert a reconciliation with the owner's Excel workbook.

## Validation and next gate

Finance regression suite: 514 tests, six PostgreSQL-only skips, no failures. The final 41-test
results/allocation/tax-ledger selection passed after rounding and source-validation
refinements, including correction, write-off and partial-credit bounds. Optimized Next
build passed; browser review verifies the company/studio figures and detail dialog.
Migration consistency reports no model changes. PostgreSQL concurrency and actual-
source comparison remain Step 6 gates, together with export/release checks.

After owner acceptance, proceed to Step 6 only with the agreed owner gate. No commit
or merge is implied by completing this step.

## Owner refinement — before/after administration (2026-12-03)

Keep monthly gross-sales weights. Studio views now show this explicit bridge:

1. Direct operating expenses (net).
2. Studio result before administration = net sales − estimated processing fees − direct operating expenses.
3. Allocated administration (net, shown as a deduction).
4. Studio result after administration = before-administration result − allocated administration.

The after-administration result is the existing operating activity result; final
management tax/extraordinary adjustments continue from that amount, with no second
administration deduction. Company layout and company totals are unchanged. Both
month columns use the same bridge. Missing direct expense inputs make the before
result pending. Missing shared expense inputs or allocation weights make allocated
administration and the after result pending while retaining a valid before result.
Known partial costs are never substituted for complete cost totals in the bridge.

Synthetic December/November reference:

| Studio | Before Dec | Administration Dec | After Dec | Before Nov | Administration Nov | After Nov |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Example studio DO | 2,395.00 | 750.00 | 1,645.00 | 1,430.00 | 500.00 | 930.00 |
| Example allocation studio B | 965.00 | 250.00 | 415.00 | 1,630.00 | 500.00 | 1,130.00 |

Focused results/allocation/tax-ledger validation: 45 tests passed, including both
bridge identities and independent direct/shared missing-input behavior. No commit.
