# Step 1 delivery — definitions and layout

2026-12-02. Branch: `feature/finance-results-analytics` in both repositories.
Status: ready for owner review; uncommitted. Steps 2–6 remain pending.

## What I did

- Recorded the financial period, net result, fee, tax, adjustment and access contracts in PLAN.md.
- Added `/finance/results` within the existing Finance shell with English/Spanish text.
- Added independent category expansion, subcategory totals, example expense dialogs and 6/12-month trends.
- Separated operating activity, tax cost, tax balances and final management result.
- Included DR/DOP and Spain/EUR synthetic cases, month navigation and a restricted-detail example.
- Gated the preview behind `NEXT_PUBLIC_FINANCE_RESULTS_PREVIEW=1`; default builds do not expose the preview navigation.
- Created a fresh, isolated synthetic local review database. No operational financial records or settings were copied or changed.

## Verification

- Targeted Next lint: passed without warnings.
- Optimized Next build: passed after final formatting correction.
- Browser: local sign-in, Finance route, independent expansion, expense detail open/close, 6/12-month selector, country/currency change and month navigation passed.
- Checked the DR zero payable displays `0.00` rather than negative zero.
- Example October DR arithmetic: 1,000,000 sales − 35,000 fees − 720,000 net expenses = 245,000 activity; − 57,600 tax cost + 10,000 extraordinary inflows − 4,000 extraordinary outflows = 193,400 final result.
- Example October Spain arithmetic: 50,000 − 36,000 = 14,000 activity; + 500 − 200 = 14,300 final result. Example payable 6,340 is separate from profit.
- Sensitive staff amount links and export are disabled in this layout; this is not verification of future server-side authorization.

## What you should test

Open `http://127.0.0.1:3049/finance/results` in the local review app.
The dedicated synthetic review credentials are provided in the delivery message, outside Git.

1. Review sales, explicit fees, net expenses, operating result and the placement of taxes and final result.
2. Expand several categories together; open category and subcategory amounts.
3. Switch the detail trend between 6 and 12 months and close the dialog.
4. Switch DR/Spain and navigate months.
5. Confirm the layout is understandable before we connect it to operational records.

## Limits and next step

This is an illustrative layout, not operational accounting or real financial calculations.
Country recovery assumptions only demonstrate different presentations; they do not approve actual company tax treatment.
Studio allocation, export, real source details and live result calculations remain disabled or unimplemented.
Next: Step 2 expense tax capture with percentage/manual amount, unknown historical tax, source preservation, review locks and audit behavior.
No commit, push, deployment or production changes were performed.

## Owner layout revision — 2026-12-02

Replaced the main bordered table with a clean statement layout inspired by the supplied Alegra reference. Section headings, bold category labels, indented subcategories and distinct operating/final result bands establish the hierarchy. Expense amounts show a minus sign consistently.

The report now defaults to the current calendar month and always displays the preceding month alongside it. Historical selection moves the pair together. Each amount opens the detail and trend for its own column month. The detail dialog retains its compact record table. No financial recognition or tax eligibility rules changed.

Validation: lint and optimized build passed; browser verified current/previous headers, both month values and previous-month expense detail provenance. Owner should check readability, simultaneous category expansion, changing month/year and both amount columns. All figures remain synthetic.

## Aggregate chart links — 2026-12-02

Sales income and total net operating expense amounts are clickable in both month columns. They open chart-only dialogs, with a 6/12-month selector ending in the clicked column month. Expense trends show the positive cost magnitude; the statement keeps negative expense signs. Individual records remain available only through category/subcategory dialogs. All values remain synthetic.

Validation: targeted lint and optimized build passed. Browser verified November income with 6/12-month options and December total expenses with a chart and no record table. No commit or deployment performed. Owner should try both month columns and confirm the chart-only presentation.

## Month order — 2026-12-02

Owner requested selected month first (left numeric column), previous month second (right numeric column). Updated all statement values and chart/detail actions together; default remains the current calendar month.
