# Clients page correction checkpoint

Accepted by the owner on 2026-11-22 after successful manual testing, including
optional scheduling when recording a response. This correction checkpoint is
complete; Phase 8 remains unstarted. Local feature-branch commits only, no push or
production writes. The detailed sections below record the implementation and review
sequence; this acceptance supersedes their earlier pending-review status.

## Corrections

- Removed the redundant matching-client count and historical-collection explanation
  above the category badges, as requested during owner review.

- A user with multiple studios sees an explicit Select a studio prompt. No monthly
  dataset or freshness polling starts until one is selected. Existing automatic
  selection for a single assigned studio remains. Choices stay permission-scoped.
- Desktop table height is unrestricted, leaving one vertical scroll area in the
  page shell. Columns wrap to fit; current follow-up is the last column; client names open details.
  Tablets/mobile below 1200px use existing client cards rather than cramped columns.
- A single ordinary header replaces Selected month / Latest imported information
  group headers and their sticky/transparent layers. Date headers read Last visit
  and Last purchase; selected-month activity remains explicitly monthly.
- Filter/month/category/sort/page navigation captures page-shell scroll position,
  reserves the previous result-panel height while loading, and restores position
  during the update. New shorter results can naturally clamp to the page end.
  Repeated selection of the same filter is a no-op. No previous client rows are
  shown under new filters or permission scope while their replacement is loading.
- Tabs read Memberships / Bonus (Membresías / Bonos). A quiet caption explains
  that groups include current and former clients, so counts are not active totals.
- Recurring scope banners are removed from Clients routes and profiles. The current
  month caveat is a small neutral caption. Actual errors, future-month warnings,
  contact restrictions and source-change notices remain visible.
- The owner requested a whole-page redesign after reviewing the inline separator.
  Main categories now use a compact navigation row with counts and an underline
  for the selection. Not renewed opens a clearly labeled secondary row underneath
  for Paid visits, Unpaid visits, Inactive and Unknown. Choosing another category
  hides the secondary row; clicking Not renewed again or the selected subgroup
  clears the activity selection. Counts and filtering behavior remain unchanged.
- The filter card is quieter: title-case main tabs, no redundant visible explanatory
  line, and a secondary directory link. Source-change alerts remain at the top,
  while routine imported-record dates stay in the footer.
- Table headers have a muted background. Extra indicators appear beneath the main
  category, removing a mostly empty column. Client names use dark text and a hover
  underline. Follow-up actions use a compact text treatment in this table only;
  all existing action permissions and behavior remain in place.


## Summary counts and validation

The API adds category_summary.not_renewed_activity. For the Memberships tab, summary
counts ignore the selected category/activity so every subgroup remains available;
actual rows still apply both filters. Studio/search/other filters and permissions
remain enforced. Other segments retain their existing summary behavior.

All 40 monthly client backend tests and 95 frontend tests passed. A dedicated
regression verifies paid/unpaid/inactive counts and stable summary when selecting a
subgroup, including search scope. Changed Clients files lint without warnings;
mainPage retains its two pre-existing hook dependency warnings. Whitespace checks
passed. Browser checks verified the studio prompt, renamed tabs, subgroup counts,
column order, a single vertical scroller and exact retained scroll position through
a category change. Mobile uses cards and has no horizontal page overflow at 390px.

Private .local-crm/CLIENTS_CORRECTION_REVIEW_ES.txt contains owner review steps.

The redesigned version passed changed-file lint and all 95 frontend tests. Browser
checks verified main-category switching, contextual subcategory visibility, paid-visit
filtering (two data rows), and mobile cards without horizontal page overflow at 390px.

Owner refinement: month navigation is now outside the filter card, displaying a
localized month/year (e.g. October 2026) with previous/next arrows. Studio sits
beside client search in the primary filter row, and Site is under More filters
when multiple permitted sites exist. Browser checks confirmed October/November
navigation and no mobile horizontal overflow. Lint and all 95 frontend tests pass.

## Current-first client profile refinement

The owner approved opening client profiles on the current situation independently
of the month on the Clients list. The API now adds a separately computed
current_situation (responsible studio local day, current-month classification,
scoped purchase/attendance evidence and record freshness) plus a permission-scoped
current_follow_up. Historical monthly_detail and analytics contracts remain.

The default profile shows current situation, membership dates and validity today,
latest attendance/purchase and the accessible active follow-up. The existing case
dialog provides authorized interaction history/actions. Monthly category is labeled
explicitly, independently of whether the source membership is active/expired/future
today; incomplete validity evidence remains unconfirmed. Money remains masked.

The primary month/period controls are moved under View previous months. The selected
month's situation and latest recorded membership snapshot are secondary there.
Purchase/attendance history remains readily accessible. Historical statistics stay
optional. Opening an old-month link still shows the current situation first; the
old month is retained for optional historical analysis and the back link. Changes
to actor/location/capabilities invalidate profile and case selections.

Verification: all 107 analytics tests, 96 frontend tests, changed-profile lint and
whitespace checks passed. Regression tests cover month independence, current
purchase money masking, case-read permission and membership validity boundaries.
Local HTTP tests confirmed unchanged current situation across two historical months
and no workflow writes. Original rows in ten source/account tables remain unchanged.
No browser or screen inspection was performed, following the owner's instruction.

## Trial purchasers below the monthly retention threshold

Owner examples: Mindbody IDs 100006516, 100006605 and 100006584 in Bella Vista.
Read-only inspection of the local production copy confirmed valid trial attendance
and imported membership purchases. October conversion flags were already true,
but primary category was Trial because monthly membership coverage was below the
existing 15-day retention threshold (8/0/0 days). The membership segment hid the
conversion message, and missing retention source purchase produced a misleading
no-purchase display. All three correctly classify New member in November.

The row now includes the latest qualifying membership purchase sold in the selected
month, independent of monthly retention eligibility. Monthly details fall back to
that evidence and show trial conversion even for membership-segment clients. A
green conversion indicator makes this visible in the list. Trial conversion also
contains its specific membership-purchase evidence. Retention thresholds, primary
monthly classification, conversion window and cohort counts remain unchanged.

A separate scoped trial_history fact retains the first trial and its conversion
through today after the trial month ends. Current profiles use it; monthly trial
cohort fields and filters remain unchanged. Future records and unauthorized-studio
purchases cannot enter that through-today history. Purchase amounts remain masked
without money permission. No cases are automatically changed.

Regression coverage reproduces all three purchase/activation patterns, historical
trial visibility, scope/future exclusions and the conversion indicator. A private
read-only script verified the three actual clients with no workflow writes. No
screen inspection was performed, per the owner's standing instruction.

## Current-month groups, active-case emphasis and full client follow-up history

Owner refinements implemented locally and accepted. Clients now opens on
Memberships for the current calendar month. Its only groups are Memberships, Bonus
and Trials; All clients is available through Detailed directory. Clear filters keeps
the selected group. Old all-group URLs normalize to Memberships. Main category
controls use the group name for their total, then short labels: Retained/New/
Reactivated/Abandoned for memberships; Retained/New/Abandoned/Other for Bonus;
New member/New Bonus/Trial for Trials. Spanish client labels use Bonos.

Trials use the already computed 30-day conversion outcome to project those three
categories and filter/count them consistently. The underlying primary monthly
classification and retention coverage threshold remain unchanged. List/dialog
category labels use this trial projection only within the Trials view. Tests
cover future activation after a converted trial, all three buckets and stable
counts across category selection.

Only visible active follow-ups give client rows/cards a muted highlight and left
edge marker. Closed cases and inaccessible cases do not cause highlighting.

The profile's history adds an interaction/follow-up tab. A new scoped read-only
client-history endpoint no longer requires an active-case anchor. Contact and
administrative histories include authorized-studio activity across case episodes,
even after closure, under interaction-history permission. Case history separately
requires case-read permission and respects own/other/unassigned visibility; users
without interaction permission can see permitted case statuses/outcomes but no
closure notes or contacts. Closed cases can be opened using the existing dialog.
The history tab is retained after case changes and its contents refresh. Reads
create no contacts/audit/workflow records. Pagination is bounded to 20 records.

Validation includes closed episodes, no-active-case history, permission separation,
colleague-case visibility, selected-studio isolation, pagination and unchanged
workflow counts. No browser/screen inspection was performed. Local HTTP verification
confirmed closed-case history, recorded contacts and all three reported real-client
trial conversions under the New member trial filter.

Final refinement checks: 419 backend tests passed (10 PostgreSQL-only skips), all
98 frontend tests passed, changed-file lint/whitespace checks passed, and both
Clients routes compiled through local HTTP. Live API checks verified that case-only
users can read permitted closed-case summaries but cannot read contacts/notes.
The strict old snapshot comparison found only an existing user's local language
preference change (en to es); it was preserved. No original source-data or permission
change was made by this work. Changes remain uncommitted pending owner review.

## Badge and column cleanup requested during review

Removed per-client Provisional chips and the redundant membership-after-trial list
indicator. Current-month results instead have one page-level provisional notice.
Underlying conversion, membership evidence and warning data remain available in
the details/profile; no analytical classifications changed. Category reset labels
now read All / Todos. The separate Details column and duplicate mobile Details
button are removed; client names still open the details. Row/card highlighting
is removed. Active follow-up status badges use filled colors: Open primary,
Awaiting confirmation info and Restricted review warning. No permissions changed.

All 98 frontend tests, changed-file lint and whitespace checks passed. No screen
inspection was performed. These refinements remain uncommitted for owner review.

## Follow-up board: automatic card loading (accepted)

Active and review queues now append 12 cards at a time as the bottom of each
column approaches the visible area. Previously loaded cards remain in place;
there are no previous/next page controls. A load-more fallback is available for
keyboard users and browsers without IntersectionObserver. Completed-case tables
retain their existing pagination.

Opening a case pauses automatic loading and background focus/date refreshes.
Closing it restores the main scroll container's saved position. Saving a change
refreshes the entire previously loaded range without clearing cards during the
request. Pages are deduplicated by case ID; access errors clear cached cards,
filter/identity changes invalidate them, and failed requests offer a retry.

Validation: 105 frontend tests passed, targeted lint passed, and local
`/follow-ups` compiled with HTTP 200. No browser/screen inspection performed.

Manual acceptance checks:
1. Open Follow-ups with a column containing more than 12 cases. Scroll down:
   more cards should appear automatically without removing earlier cards.
2. Open a card well down the page, then close it with X, Escape, and Cancel
   where available. The page should stay at the same position.
3. Record an interaction or reschedule a case. Check its resulting column and
   confirm the list updates without duplicate cards or jumping to the top.
4. Change studio, search, or ownership. Only cases matching the new filter
   should remain. Also try the narrow layout and the review queue.
5. Completed cases should continue to use their existing table pagination.

## Awaiting-reply interactions: backend foundation (accepted)

Outgoing WhatsApp, email and SMS interactions can now have the original outcome
`awaiting_reply`. No review date, deadline or automatic timeout is introduced.
The existing `FollowUpActivity.status=completed` describes the action of sending
the message; its logical `interaction_state` remains `awaiting_reply` until an
explicit completion exists. Previously recorded contacts remain completed.

`ContactReplyResolution` is an append-only one-to-one extension of the original
activity: final outcome, response note, completion author and completion time.
This avoids editing the original sender, note or timestamp, or keeping redundant
state flags that could disagree. History DTOs expose `interaction_state` and a
nullable `response` object; the original outcome remains historical information.
An additional sent message never silently resolves an earlier one.

The transactional `resolve_contact_reply` service requires current contact,
case visibility and interaction-history permissions, both the current case studio
and the original message's history scope. Shared mode allows eligible colleagues
to complete the interaction. Assignment mode retains the extra permission and
explanation for working on another owner's case. Actor-scoped request receipts,
case revisions and row locks prevent duplicate or competing completions.

Completion normally preserves the existing plan. Reported purchases use the
existing purchase-confirmation workflow; explicit opt-outs use the existing
site-wide restriction workflow. Closing a case does not resolve pending messages.
An authorized user may complete historical metadata on a closed case while
preserving its closed state; changing its workflow requires reopening it.

Migration `crm.0005` was applied only to the local working SQLite database after
creating `.local-crm/working-before-awaiting-reply.sqlite3`. All records in the
nine existing CRM tables were compared with that backup and are unchanged.
No production database access or updates, commits, or pushes were performed.

Validation: 502 backend regression tests completed successfully (16 PostgreSQL-only
skips under SQLite). The complete 302-test CRM suite passed on disposable
PostgreSQL, including the new concurrent-completion tests. Migration consistency
checks also passed. All 18 final awaiting-reply tests also passed on PostgreSQL.

This step has no new visible controls to test. On acceptance, the next step adds
the response API/form, pending badge on cards, and the prominent pending-message
section inside the case dialog. User acceptance checks for that step will cover
sending a pending message, shift handover, response completion and no-response
completion without entering a new date. Phase 8 remains pending.

## Awaiting-reply controls and API (accepted)

The interaction form offers Awaiting reply / Esperando respuesta only for outgoing
WhatsApp, email and SMS. It preserves the existing next action and hides the next
step/date fields for that outcome. A pending-message panel above the contact
actions shows the original message, author, channel and timestamp. Each eligible
message has a Record response action. Ordinary completions need no date; reported
purchases still use the existing internal purchase-review workflow, and opt-outs
retain the site-wide restriction behavior.

Cards show an amber badge (including the pending count when greater than one)
and the latest sender/channel/time. Only interaction-history viewers receive
these details, and both board and dialog restrict them to authorized, selected
historical studios. Badge reads use batch queries for the current board page.
The bounded-query regression allows two additional fixed permission queries for
history access; its equal-query-count check across small and large queues remains.

POST `cases/<case_id>/replies/` validates the selected original activity, uses the
transactional completion service, and returns an actor-scoped acknowledgement.
GET `cases/<case_id>/reply-requests/<request_id>/` confirms only that actor's
committed request. The form retains uncertain request IDs and payloads in
actor/case-scoped session storage, prevents competing workflow submissions, and
can recover or replay the original save safely. History displays the original
message and its separately authored/timestamped completion, including in profiles.

Validation: 511 backend regression tests passed (16 PostgreSQL-only skips),
313 CRM tests passed on disposable PostgreSQL, 113 frontend tests passed, targeted
lint and diff checks passed. Local API checks exercised sending, pending-card
metadata, colleague completion, no-response completion, recovery/replay, and
history. Follow-up and client-profile routes compiled with HTTP 200. No screen
inspection was performed.

Local synthetic review client: `CRM-QA-AWAITING-REPLY-1`, name
`CRM QA — Awaiting reply`, Studio 20 (Estepona). A WhatsApp message recorded by
the QA frontdesk remains pending; a completed synthetic email demonstrates
history. The private Spanish test guide is
`.local-crm/AWAITING_REPLY_REVIEW_ES.txt`. No production updates or pushes.

The approved backend foundation was saved locally as commit `501a0ca`; these
new API and interface changes remain awaiting acceptance before their milestone
commit. Phase 8 remains pending.

### Response completion: optional next interaction scheduling

The response form now defaults to **Keep existing next interaction**. For users
with current scheduling permission, it also offers **Schedule next interaction**,
showing a date and optional studio-local time, initially populated from the
existing plan. Purchase-review and opt-out outcomes retain their dedicated flows.
Coverage users without scheduling permission can still complete a response while
preserving the plan. Closed, paused and restricted cases cannot gain outbound
plans through this action.

The response and plan change commit in one transaction, update the existing
planned activity, and retain its scheduling audit trail. Invalid dates, permission
failures and concurrent changes leave the message pending. Retrying the original
request cannot create a duplicate plan or completion. Optional scheduling fields
are excluded from non-scheduling fingerprints when null, preserving receipts and
session recovery payloads created before this change.

Validation: 320 CRM tests completed on SQLite (16 PostgreSQL-only skips), all
320 passed on disposable PostgreSQL, and all 116 frontend tests passed. Targeted
lint, diff checks, local route compilation and local HTTP tests passed. The HTTP
checks used the separate synthetic `CRM-QA-REPLY-SCHEDULE-1` client to verify both
explicit rescheduling and preservation of the resulting date/time by default.
No new migration, production updates, pushes or screen inspection.

Review: open an awaiting-reply message, record a response without changing Next
step, and confirm its next interaction date/time stays unchanged. Repeat with
Schedule next interaction, choose another date and optional time, save, and
confirm the updated date in both the case and its board card.


## Final correction checkpoint acceptance — 2026-11-22

Owner confirmed the final response scheduling change worked and requested closing
the correction checkpoint. All corrections described here are accepted. The final
change passed 320 CRM tests on SQLite (16 PostgreSQL-only skips), all 320 CRM tests
on disposable PostgreSQL, 116 frontend tests, targeted lint and diff checks, and
local HTTP verification of preserving/rescheduling the next interaction. No screen
inspection was performed. Only documentation changed after these checks.

Record the accepted code and documentation in local `feature/client-follow-up`
commits in both repositories; exclude unrelated finance changes, exports, snapshots,
credentials, logs and QA fixtures. Phase 8.1 requires its separate start approval.
