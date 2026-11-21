# Monthly Clients interface — Phase 2.2

Status: accepted by the owner on 2026-11-21: “perfect, it looks good. let's finish phase 2.2 and discuss what we will do in phase 2.3.” Local checkpoint commits authorized; no push or production change.

## Delivered

The Clients entry now opens a monthly overview using the accepted Phase 2.1 API. The previous directory remains at `/clients/directory`, including its existing protected export. This phase introduces no case/contact actions or new export.

- Assigned site/studio selectors, automatic single-studio selection and month navigation.
- All, Members, Non-members and Trials tabs with overlapping scoped counts; primary category, not-renewed activity, non-member status and trial outcome filters.
- Search, sorting and pagination stored in the URL; filter changes reset pagination. Revoked scope and money ordering are normalized before requests.
- Desktop table and mobile cards, with read-only details separating selected-month facts from latest imported evidence. Current/future months and uncertain coverage are labelled.
- English/Spanish text; profile links and monetary facts follow their independent permissions. Pending/stale requests cannot replace the current scope/filter result.
- Profile return navigation preserves the overview filters; the old directory retains its own dashboard permission gate.

## Validation

31 frontend checks passed, including URL/filter state, scope options, permission boundaries, money/date formatting, translation coverage and parity with backend category enums. Changed UI files passed Next lint. An isolated production build was run without replacing the local development output.

Live local browser checks used the Estepona-only, no-money QA account against the private SQLite working copy: October 2026 All 466, Members 63, Non-members 83, Trials 25; Not renewed 6, then Inactive 4. Checked details without money, profile/back with filters preserved, empty search with spaces, current-month notice, trial tab, directory round trip, and 390px mobile cards with no horizontal overflow. The directory link warning found during QA was corrected. Money-enabled rendering is covered by permission/format checks; it has not been separately signed off in a browser in this subphase.

The existing backend dataset and its previously accepted tests are unchanged. Imported records do not establish complete coverage; no remaining-credit balance is inferred.

## Owner review

Open `http://127.0.0.1:3041/clients` and select October 2026. Use the existing private local QA accounts (never production passwords).

1. Switch tabs and categories; combine Not renewed with Inactive. Search, sort and change pages; refresh or navigate back to confirm filters survive.
2. Open Details and compare selected month with latest imported facts, warnings, trial outcomes and non-member products.
3. Open a profile and return; visit Detailed directory and return to the monthly overview.
4. Compare restricted and money-enabled QA accounts, assigned-studio limits and a phone-sized window.

Wait for owner acceptance before committing Phase 2.2 or starting Phase 2.3.

## Owner review corrections — 2026-11-21

The owner replaced the earlier overlapping member/non-member policy. Membership lifecycle now takes precedence: membership status, current/previous tracked coverage or positive tracked purchases in the selected month keep a client in the Members cohort, including not-renewed clients. Such clients receive no pack retention/abandonment status or new-non-member indicator and do not appear in Non-members or its status filters. Raw supplemental purchase/attendance evidence is preserved. Trials remain an independent historical indicator. This supersedes the overlapping-cohort descriptions in the accepted Phase 2.1 contract.

For October 2026 at Bella Vista, local source review confirmed client 100001964 is retained_member and 100002343 is reactivated_member. Both previously also appeared as returning_other_non_member; both now return only in Members, with no non-member status. Package-only attendance/purchase continuity remains unchanged. New regression coverage checks retained members with and without current supplemental purchases, first-pack-then-membership, not-renewed priority, filters and overlapping trial counts. All 35 monthly dataset tests and 31 frontend checks pass; dialog lint passes.

Member details now display membership name, purchase/activation/expiration dates and permitted amount instead of coverage/threshold evidence. Supplemental pack classification details are hidden for members; underlying purchases remain in history. Member trial details show only bookings and attended counts. Other clients use “Trial attendance date”; the window-end field is removed. Historical trial conversion calculations are unchanged.

### Additional details review

Trial attendance date is now displayed for members as well as non-members. The latest-information panel displays the six most recent imported service purchases (newest sale date/id first), replacing the single-purchase blocks. Each entry includes service name, purchase/activation/expiration dates and amount only when permitted. It includes trial, zero-value and adjustment records as imported, without implying that each is a qualifying conversion. Records remain limited to selected/authorized studios and are explicitly labelled as potentially after the selected month. No general merchandise sale history is claimed. Empty history has an explicit message. This is an additive API field, `latest_imported_facts.recent_purchases`; the existing latest-purchase facts remain unchanged for consumers.

All 36 monthly dataset tests and 31 frontend checks pass; dialog lint and diff whitespace checks pass. New history regression verifies the six-row limit, reverse chronological order, exclusion of a sibling studio and amount masking/enabling. Local backend restarted to load this revision. Await owner review; no commit/push.

### Category summary bar

Replaced the monthly-category dropdown with a horizontally scrollable row of category chips above the table/cards. Each chip displays its count and selected state; All categories clears only the category filter. Members and Non-members show their respective categories; Trials shows populated categories plus any current selection. Existing URL state, first-page reset and column sorting remain in effect.

The additive API `category_summary` contains total and primary-category counts after scope, search, segment and advanced filters, but before category or pagination. Thus choosing a category does not collapse the summary to the chosen count. No counts are calculated from just the current page. The bar is disabled during reload rather than showing stale-scope counts.

Validation: 37 backend dataset tests, 32 frontend checks and page lint passed. Live Estepona October review confirmed Not renewed 6 filters the URL/table while All categories 466 and other category counts remain available. Local backend restarted. Owner review pending; no commit or push.

### Purchases / attendance history tabs

The latest-information panel now switches between the six latest service purchases and the ten latest attended classes. Attendance entries include visit date, imported time, the pricing option that paid/claimed the visit (or explicitly Not recorded), and studio. Active attendance only: no-shows, late cancellations and superseded visits are excluded. Dates are not restricted to the selected month; the scope/help text makes that explicit. No purchase is inferred from an attendance pricing option, including Unpaid options.

The additive API field `latest_imported_facts.recent_attendance` is populated only for the current page using a single scoped window query, partitioned by client and capped at ten per client. It includes full historical attendance, even before the previous-month calculation window; visit date, raw imported time and id determine descending order. No per-client queries or monetary fields are introduced. Dialog tabs reset to Purchases when opening another client.

Validation: 38 backend dataset tests, 32 frontend checks and dialog lint passed. New regression covers history older than the calculation month, ten-row limit/order, time/price-option/studio fields, missing price option, sibling-studio exclusions, inactive records, no-shows and late cancellations. Existing read-only/query-growth checks pass. Local backend restarted. Owner can refresh, open Details and switch history tabs; client 100006627 should show the Nov 11 Bella Vista visit with the Unpaid price option when using a permitted Bella Vista scope. No commit/push; owner review pending.

## Acceptance checkpoint

Owner accepted the complete Phase 2.2 implementation, including review corrections, category summary bar and purchase/attendance history tabs. Final validation: 38 backend monthly-dataset tests, 32 frontend checks, lint and isolated production build passed. Phase 2.3 is discussion only until its scope is explicitly approved. The proposed split of Returning / other non-member was explained but not requested or implemented; classification remains as documented after membership-priority correction.
