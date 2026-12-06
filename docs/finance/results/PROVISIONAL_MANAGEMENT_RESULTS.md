# Provisional monthly management results

Owner-approved refinement, 2026-12-06. Supersedes the earlier requirement that
incomplete invoice links/classification/import review block the main monthly
result. Keep the operating result tax-exclusive; prioritize a useful estimate of
how the month went. No commit or deployment implied.

## Calculation

Use valid, active, posted sales payments, once, with explicit tax where applicable
or the agreed management assumptions (DR sales exempt; Spain 21% included).
Unpaid/unlinked invoices do not manufacture additional income. Imports still
awaiting a posting decision remain excluded, with a warning.

Use valid posted expense totals, minus explicit included tax when available;
otherwise estimate from the configured company expense default, or the agreed
DR 18% / Spain 21% baseline. This is read-only estimation, never a write/backfill.
Missing expense months use the bank month for the estimate, without changing the
saved month. Unclassified expenses provisionally count as operating, with warnings.
Explicit extraordinary expenses remain below the operating result.

Net sales − estimated withheld processing fees − net operating expenses =
**provisional operating activity result (tax excluded)**.

Then deduct non-recoverable purchase-tax cost and posted tax write-off adjustments,
add extraordinary inflows and deduct net extraordinary outflows. DR purchase tax
is a cost; Spain purchase tax offsets output tax under the agreed management
assumption. Specific valid tax entries and overrides remain authoritative.
Tax is counted once, including tax on extraordinary purchases. Company opening
credits and tax-return completeness do not block this monthly management figure.

Known fee estimates are retained. If part of the fee estimate is unavailable, show
the known amount and explicitly warn that unestimated fees are excluded and the
result may be overstated. Invalid source amounts/currencies, unposted decisions,
and original-transaction refunds/reimbursements without sufficient linkage remain
excluded with warnings; no missing source facts are invented. A provisional result
can change when these are resolved. Empty recorded periods are not certified complete.

## Studio scope and allocation

Shared administration uses the same company-wide recorded gross-sales weights
before fees, based on valid posted assigned payments. Invoice-link/review warnings
do not block those weights. Scope is projected afterward; never recompute weights
from only the studios visible to the user. A genuinely missing studio assignment
or zero sales basis still cannot be allocated reliably: show a studio estimate
using attributable costs and warn that unallocated costs are omitted. Do not expose
other studios' sources or invent a split. Company totals include their posted costs.

## Consistency and diagnostics

The read-only result API retains the earlier strict calculations for diagnostics
and adds a `management` projection to each month. Main UI statement, category charts,
company/studio before-after comparisons and default CSV use that same projection.
All monthly management figures are labelled provisional. Category expense details
request `basis=provisional`, show estimated net amounts consistently with the chart,
and flag inferred values while preserving original source dates/periods. Raw-row
account/sensitive permissions are unchanged.

Default CSV monetary calculation rows have `status=provisional`. Recorded rows
remain `status=recorded`; genuinely unavailable figures stay blank/pending.
`basis=strict` remains available for diagnostic exports. Detailed hidden tax balances
remain strict; their missing opening balances do not hide the management estimate.

## Verification and owner review

- Full SQLite finance suite: 546 tests passed, eight PostgreSQL-only skips.
- PostgreSQL provisional/snapshot suite: eight tests passed, including concurrent
  source correction with consistent strict and estimated figures.
- Explicit cases cover missing invoice coverage + expense month + category + tax,
  preservation of saved records/revisions, DR tax cost without double deduction,
  Spain 21% net operation without source rewrites, known fees with missing policies,
  scoped studio weights, details and CSV consistency.
- Real local October DR read-only comparison confirms the recorded gross bridge
  equals the provisional final result, while operating activity remains net of tax.
  No amounts or source descriptions are copied into repository documentation.
- Owner should refresh October, check operating result before purchase-tax cost,
  final management result, warnings, studio before/after administration, category
  charts and CSV. No mass review or source-data reset is required.
