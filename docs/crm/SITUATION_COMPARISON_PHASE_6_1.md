# Phase 6.1 — opening reference versus current imported situation

Implemented locally and accepted by the owner after successful manual testing.
Recorded in feature-branch commits. No push, production write, migration or change
to classification/lifecycle services.

## User interface

Client situation now contains a two-panel comparison, stacked on narrow screens:

- Opening: original reason, reference month, opening time/studio and the saved
  membership expiry, trial attendance date and latest non-trial purchase date.
- Current responsible studio: current calendar-month category, explicit as-of date,
  monthly membership source and its purchase/activation/expiry dates, validity today,
  latest recorded attended class, attended count this month to date, first recorded
  attended trial and latest qualifying non-trial purchase dated through the as-of day.

The banner says Same monthly category or Monthly category differs, rather than
asserting the entire client situation is unchanged/resolved. Membership and purchase
reference differences are separate descriptive indicators. Category periods and case
opening time are distinct: a historical reference month does not imply the case was
created in that month. Month rollover alone can change a category without a purchase.

Calendar-month classification still uses the existing shared classifier. It can
include recorded future dates within that month, so it is explicitly labelled a
monthly analysis and provisional. Dated latest-attendance/purchase evidence below
it is limited to the as-of day. Validity of the membership selected by monthly
analysis is shown separately: valid, expired, not started, unknown, unavailable,
invalid dates, future-dated purchase or an untracked membership source. Missing
expiry is unknown; the classifier's monthly fallback is not presented as confirmed
membership validity. An untracked source is not described as an active membership.

The purchase/attendance history tabs remain available below, with an explicit label
that they follow selected authorized studios. Monetary visibility is unchanged.
Existing contact, assignment, closure and history permissions/controls are unchanged.

## Honest historical reference

Opening facts are whitelisted from the immutable saved opening snapshot. They are
never rebuilt from corrected or renamed current purchases/attendance. Original
membership name, activation and purchase date were not stored in snapshot version 1;
this step does not invent them from today's source row. The original expiry and
other saved dates are shown when recorded. Legacy/missing snapshots show the known
case reason/month and explain that additional facts were not captured.

Malformed saved dates and arbitrary snapshot fields are not returned. No raw opening
snapshot, opening source purchase IDs, warning payloads or captured monetary values
are exposed from the historical snapshot. Current visible purchase facts retain
the existing scoped identifier and money-permission contract. The comparison adds
no private opening notes. Existing opening-note access remains gated
by interaction-history permission and selected authorized origin studio.

## Studio and privacy basis

Current comparison classification is always computed at the responsible studio,
even if the viewer selects several studios. Another studio's membership cannot
silently change the comparison cohort. If the existing selected-scope row already
has exactly that studio, it is reused; otherwise one additional scoped single-client
classification is read. This comparison runs when opening a case, not per board card.

Opening context requires the origin studio to be in the selected authorized studio
set, as in prior phases. If unavailable, the entire opening panel and all change
indicators are hidden. No hidden origin date, category, source ID or money is leaked.

For a transferred case with both studios selected, opening and responsible studios
are named separately and no client-status/evidence change claim is produced from
that scope difference. Selecting only the destination hides the original reference.
If current imported client evidence is unavailable, the current panel is unavailable;
it is not replaced with a fabricated Other/abandoned category.

Attendance excludes inactive rows, no-shows, late cancellations, future dates and
other studios. Latest qualifying non-trial purchase uses the same positive-item
criterion as the shared dataset, excludes trial options/future dates, and is limited
to the responsible studio/client/site. This is descriptive purchase activity, not
proof that the follow-up objective is resolved. No record absence proves no activity.

## Implementation and no-write boundary

The existing GET `/api/crm/cases/<id>/contact-context/` adds a `comparison` DTO with
explicit opening/latest data, state, studio/period comparability and nullable change
indicators. `does_not_resolve_case` is always true. Legacy unknown references and
unresolved membership sources do not become false change assertions.

Reads do not change opening reason/month/snapshot, case revision/status, plan,
assignment, restriction, interaction, audit or receipts. This applies to open and
closed cases alike. There is no automatic closure/reopening, closure recommendation,
purchase confirmation or import-triggered refresh in this step. Those remain
Phases 6.2–6.4. No API mutation contract or schema changes are included.

## Verification

- SQLite regression: 390 tests; 382 passed and eight PostgreSQL-only skips.
- Private PostgreSQL CRM suite: 198 passed, including transaction races; cluster
  stopped after verification.
- Final focused comparison suite: 12 passed after the final comparability/validity
  refinements. Covers saved-vs-corrected dates, month-only changes, unchanged
  categories with changed purchase references, renewal/validity/money, studio union,
  transfers, hidden origins, missing/future/invalid evidence, legacy snapshots,
  scope revocation and no-write reads including already closed cases.
- Frontend: 75 tests passed; changed-file lint and whitespace checks clean. New tests
  cover indicator gating, legacy unknowns, complete comparison/validity labels and
  English/Spanish parity. No CRM migrations required.
- Browser: renewal retains original expiry beside new source/expiry; unchanged member
  stays Same monthly category; month-only change shows no new purchase; missing
  evidence leaves the case open; transfer and destination-only masking behaved as
  specified. A no-contact/no-history viewer could read permitted comparison facts
  without acquiring those action/history permissions. Mobile 390px dialog had equal
  client/scroll widths; viewport reset. No workflow actions were performed.

## Local review

URL: `http://127.0.0.1:3041/follow-ups?site=2&studio=20&search=CRM+QA+6.1`.
Use the existing Closing owner account from `.local-crm/PHASE54_TEST_ACCOUNTS.txt`.
For transfer scope, use the existing multi-studio QA account from
`.local-crm/PHASE42_TEST_ACCOUNTS.txt`, All cases and All authorized studios.

Six labelled scenarios remain open for owner review:

1. Unchanged member: same monthly category and saved references.
2. Renewed membership: saved old expiry versus new membership/expiry.
3. Trial with later purchase: original trial reference versus a recorded class pack.
4. Month change only: different month/category, no recorded qualifying purchase.
5. Transferred scope: distinct studios; destination-only selection masks opening.
6. Evidence unavailable: original reference remains, current source unavailable.

Private manifest/installer/report: `.local-crm/phase61-demo.json`, `phase61_demo.py`,
`PHASE61_REVIEW.txt`. Six synthetic cases/clients, seven visits (one intentionally
inactive), four purchases, three price options and one non-login scoped QA setup
user were added only to working SQLite. No original client/account/grant is edited.

Review opening/reference dates versus current membership, attendance/purchases,
month-only differences, selected-studio masking and narrow-screen stacking. Case
status/reason must remain unchanged while reviewing. This step provides the facts;
manual resolution suggestions and richer purchase review will follow separately.

Live verification (`.local-crm/phase61-verification.json`) confirmed all six expected
comparison states, destination-only masking, current monetary masking, all cases
still open, no workflow record-count changes and unchanged original rows across
ten client/import/user/profile/grant tables. Maximum response time across the
seven local context reads was 0.097s; this is a current-volume smoke
measurement, not a production load benchmark.
