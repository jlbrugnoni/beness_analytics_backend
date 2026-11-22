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

## Real-pilot observations: attendance evidence and board controls (ready for review)

The owner completed the real-client/import walkthrough and requested four additional
corrections. These are implemented locally and await owner acceptance:

- Recent class records now include active no-show and late-cancellation bookings.
  Their DTO includes an explicit outcome, matching the full client-history API.
  Client details, follow-up evidence and profile histories display consistent
  Attended / No-show / Late cancellation labels. Monthly attendance metrics retain
  their existing actual-attendance definitions; this is an evidence visibility fix.
- Repeated Studio queue text is removed from shared-mode cards and compact case
  summaries. The shared-workflow navigation remains available; assignment-mode
  owners still appear where applicable.
- Active and completed cases accept a validated `reason` filter. Outlined reason
  buttons with stable counts use the same scoped ownership/search/studio/date
  dataset as the list, before applying the selected reason. Completed reason counts
  span closure outcomes, while outcome counts honor the selected reason. Reasons
  whose opening context is unavailable are grouped separately and cannot be inferred
  through reason filters, including malformed numeric-looking JSON origins.
- Each board column now has an independently scrollable card area and a fixed
  heading outside it. Infinite loading observes the column rather than the page.
  Keyboard scrolling and overscroll containment are supported. Opening/closing a
  case restores both the page and originating column scroll position, including
  after the dialog's exit transition. A changed filter identity invalidates saved
  positions and previously loaded data. Reason counts remain visible during a
  reason-only refresh, but cached metadata is discarded across scope/identity changes.

Validation: 90 focused backend checks passed; the full clean backend candidate
completed 987 checks on SQLite (23 explicit skips) and PostgreSQL (one retired
planner-suite skip), without failures. All 117 frontend tests, targeted lint and
an isolated production build passed. Read-only checks using the usual account and
four actual client cases verified recent/full-history outcomes and reason counts.
The local follow-up route compiled with HTTP 200. No new demo records, production
updates, schema migration or screen inspection. Existing unrelated finance edits
were excluded from the regression candidate.

Owner review:
1. Open a client with no-shows/late cancellations in profile attendance and the
   follow-up's history: the records should appear with their status, time and service.
2. Select a case reason and All reasons; check the counts and all date columns.
   Try a reason together with Needs review and the studio/search filters.
3. Scroll a long column: its title stays visible, cards load as needed and other
   columns retain their own positions. Open/close a lower card and check its position.
4. Shared cards should show no redundant Studio queue owner line. Assignment-mode
   owner information remains available if that workflow is enabled later.

## Active-case status changes (ready for review)

The owner approved a Status changed / Estado cambiado filter and card badge,
retaining the original case reason and manual closure. Implemented locally:

- An active-board toggle shows the changed-case count and composes with studio,
  ownership/shared mode, search, case reason and Needs review. Counts and filtering
  are calculated across all matching cases before pagination. Reason facets reflect
  the changed subset while the toggle is active. Completed cases do not use this filter.
- Changed cards show the original reason followed by the current category, with a
  tooltip explaining that a month rollover may change classification and evidence
  must be reviewed before choosing to close. The original reason line stays intact.
- The calculation reuses the existing monthly `_client_row` classifier and the
  dialog's reason mapping, including not-renewed activity subcategories. Source
  inputs are grouped by client and responsible studio, using each studio's local
  date; other studios' purchases cannot be merged into the comparison.
- The projection uses a fixed set of bulk reads across all selected active cases,
  rather than one analytics request per card. It omits money totals and history DTO
  queries. It matches profile availability through scoped source records/metrics.
- Hidden or malformed opening context, transfers to another studio and unavailable
  current evidence are incomparable, not asserted changes. Their original reason is
  not revealed through the badge or changed-case counts.
- No schema or lifecycle writes: refreshes and post-import source freshness cause
  comparisons to be recalculated. No case, opening reason, next contact, interaction
  or closure decision is changed by the check. Reviewed-change acknowledgement is
  intentionally deferred; the filter describes the current difference from opening.

Validation: the complete SQLite candidate completed 996 checks without failures
(23 explicit skips). All 118 frontend tests, targeted lint and an isolated production
build passed. PostgreSQL's read-only query assertion was updated to accept its
parenthesized UNION SELECT syntax while retaining equal query-count and no-history-
write checks. The final PostgreSQL rerun completed all 996 checks without failures, with one
explicit skip for the retired routine-planner suite.

A SQL-write-forbidden verification using the usual account found six changed cases
among 38 real active cases at the time of testing. Four sampled comparisons matched
the case dialog exactly. No demo records were added and no real records were modified.
No screen inspection, production updates or pushes were performed.

Owner review: refresh Follow-ups, enable Status changed and inspect a flagged card.
Its original reason should remain visible, followed by the current category. Check
that the same situation appears inside the case. Combine the toggle with a reason
or Needs review; disable it to return to the other active cases. Cases remain open
until deliberately closed by an authorized staff member.

## Deliberate working-reason update (ready for review)

The owner approved updating a changed case's working reason while retaining its
opening reason and clearing the reviewed Status changed badge. Implemented:

- `FollowUpCase.primary_reason`, opening month and opening snapshot remain immutable.
  New nullable review metadata and an initially empty `working_reason` provide an
  effective reason, falling back to the original until an explicit review. The review
  records actor, timestamp and responsible studio. No automatic case updates occur.
- The case dialog offers Update follow-up reason for an open, comparable case when
  its current classification still calls for follow-up and no qualifying purchase
  is supported by the existing evidence rules. Ambiguous/incomplete evidence,
  purchase-supported cases, restrictions, transfers and hidden context do not offer
  the action. Missing purchase records are not asserted proof of non-purchase.
- Permissions reuse existing scheduling/case-management rules: eligible own/shared
  contact staff, or explicit colleague-management permission. The latter requires
  the existing coverage explanation. Read-only, assignment-only and closure-only
  access do not manufacture management authority.
- The server recomputes eligibility and the target reason, validates the case
  revision and responsible-studio source version, and writes an append-only
  `reason_updated` audit event. Original and working reasons are stored separately;
  next contacts, interactions, lifecycle and purchase-closure objectives are preserved.
- Cards and reason filters show the effective working reason. Changed-status
  comparisons use the last reviewed reason, clearing the badge after the action and
  flagging subsequent differences. Original-versus-current history remains available;
  the comparison UI identifies its reviewed baseline. Transfers retain review history
  without reusing another studio's baseline.
- POST `cases/<id>/reason-update/` and actor-scoped GET receipt recovery support
  idempotent retries. The frontend retains uncertain requests and prevents competing
  case actions until acknowledged. No new reminder date or confirmation dialog.

Migration `crm.0006` was applied only to the local SQLite working copy after a new
private backup. All pre-existing values in 17 client/user/CRM tables were compared
with the backup and preserved; all existing working reasons initially remained empty.
No real case reasons were updated by the agent in the working application.

Concurrency testing found and corrected an existing Studio/Client lock cycle with
purchase imports: CRM operations now use PostgreSQL FOR NO KEY UPDATE on Studio,
which still serializes workflow setting changes while allowing imports' FK KEY SHARE
checks to finish. Tests cover competing reason updates, duplicate retries, contact
saves and a simultaneous purchase. An imported purchase must either invalidate the
update or produce a subsequent changed-status flag; it never closes the case.

Validation: 1009 full backend checks completed successfully on SQLite (27 explicit
skips) and disposable PostgreSQL (one retired planner-suite skip). All 121 frontend
tests, targeted lint, production build and migration consistency checks passed.
A read-only review of five real changed cases found four eligible actions. A complete
reason update/retry was then verified using the usual account on a separate private
copy of the actual client database: badge cleared, original history and next action
preserved, one audit entry. No demo users or clients were introduced into the app.
No production writes, push or screen inspection.

Owner review: open an eligible changed case, select Update follow-up reason, and
check the new reason on its card and reason filter. It should leave Status changed
while remaining open with the same next contact. History -> administrative history
shows the previous/new reasons and actor/time; the opening-reference details retain
the original reason. Purchase-supported cases retain their purchase-review action.


### Dedicated permission for working-reason updates (ready for review)

Added `can_update_followup_reason` to user and group access profiles and the English/Spanish permission editor. It requires follow-up case viewing, with existing profile and studio scope prerequisites. Contact and scheduling permissions no longer grant reason updates; the dedicated permission works independently of those capabilities. Updating another person's case in assignment mode still requires an explanation. Shared mode does not require that explanation.

The context controls button visibility; the service, POST endpoint, receipt recovery and idempotent replay enforce the permission again. Revoking a user/group grant blocks retries as well as new requests. Existing regular users/groups receive no automatic grant; superusers retain access. Applied core_data migration 0025 only to the local SQLite copy after backup; existing access values and CRM history were compared unchanged. No production changes or demo records.

Review: in user/group settings, enable “Update follow-up reason” / “Actualizar motivo de seguimiento” for an account with case-view access. On an eligible status-changed case the button should appear; remove the grant (including inherited group grants) and it should disappear. A user without contact/scheduling rights may still update an accessible case when granted this permission. Another person's assigned case still requests an explanation; an inaccessible studio remains inaccessible.

### Phase 8 final UI corrections (awaiting acceptance)

Schedule, Data and Manual now have separate user/group capabilities (`can_view_schedule`, `can_view_data`, `can_view_manual`). Navigation and direct frontend routes require their respective capability; schedule management subpages additionally retain edit-data permission. These are section visibility permissions; shared reference-data APIs retain their existing authorization because other dashboards use them. New grants default false; superusers/global administrators continue to have effective access.

User add/edit forms manage group membership, language and studio/site scope, with read-only effective access summaries. They no longer expose or submit individual capability flags. Migration 0027 moves existing direct grants to a distinct group per affected user, preserving access, and clears the migrated direct flags. The underlying access-profile API remains compatible with existing integrations. Existing groups can be used for future permission management; migrated groups can be consolidated deliberately later.

User pagination now slices the loaded collection to match the selected page size, derives the total from the current collection and clamps the page after deletion. Automated coverage verifies 27 users split into 15 and 12, empty collections and larger page sizes. Local database migrations applied after private backup; all existing direct grants retained through groups and real cases, interactions and audit rows compared unchanged. No production writes or synthetic application users.

Review: grant each section capability in Settings > Groups and confirm visibility using an existing regular account after refreshing; open user settings to change groups and inspect the resulting summary; check 15-row pages in the users table when there are enough real users. No browser inspection performed by the agent.
