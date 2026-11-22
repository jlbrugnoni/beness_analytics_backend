# Phase 5.3 — client contact workspace and interaction recording

Implemented locally and accepted by the owner on 2026-11-21 after successful
manual testing. Recorded in feature-branch commits. No push, production write
or schema migration. Existing guarded workflow services remain
unchanged; this step exposes explicit read/write API contracts and the dialog UI.

## User interface

Cards and existing monthly Clients actions now open a tabbed workspace:

- Client situation: case status, owner/studio, contact details, opening reason/month
  and permitted opening note. Current scoped monthly category is shown separately
  as provisional imported information, with last six purchases and ten attended
  visits in tabs. Amounts require current money permission. This reuses the existing
  classifier; full reconciliation and closure suggestions remain Phase 6.
- Record interaction: channel, incoming/outgoing, scheduled/unscheduled where
  applicable, actual device-local date/time, result, notes and next contact/review.
- Interaction history: newest actual contacts across this client's cases, limited
  to selected authorized historical studios; staff member, actual time, channel,
  direction, result and notes. Expandable administrative history is separate.
- Assignment: existing Phase 4.3 controls and eligibility warning remain available.

Call, WhatsApp and email links are shortcuts only. They require current outbound
permission, never send or log anything automatically, and are disabled during
purchase review or a contact restriction. WhatsApp requires an explicit international
number; unrecognized/unsafe contact values do not become links. No outreach was
performed during development tests. Synthetic numbers and email are QA placeholders.

Actual time uses the device timezone, is sent with its explicit UTC offset, and must
not be in the future. History formats it in the responsible studio's IANA timezone;
next-contact dates/times use that studio's local calendar. The default actual time
is refreshed when the recording tab is first opened. Tabs stay above the scrolling
body, preserving draft fields across tab changes and keeping the outer page stable.
During a contact save, switching tabs and closing the dialog are disabled.

## Save rules

Normal own-case contacts atomically record the actual attempt and schedule the next
contact. No answer is a completed attempt, not an untouched planned activity.
Incoming/unscheduled contacts create their own completed record. The existing
service either reschedules the remaining plan or creates a new one as appropriate.

Colleague recording requires `can_record_other_case_interactions`. This does not
imply `can_manage_other_case_activities`. Permitted unscheduled coverage can keep
an owner's existing next action; changing it additionally requires scheduling
permission and an explanation. An unassigned case is treated as coverage rather
than silently assigned to the recorder.

The explicit safety outcomes are included in this step:

- Already bought with scheduling authority requires a review date and report in
  Notes, records the interaction and pauses outreach awaiting purchase confirmation.
  Coverage without scheduling authority can record the report while preserving
  the owner's existing action; it cannot silently change ownership or workflow.
- Requested no further outreach requires explanation, records the interaction and
  applies the site-wide persistent restriction. No next outbound contact is created.
- Permitted incoming contacts during review/restriction can preserve the existing
  internal review, without resuming outreach. Outgoing recording remains blocked.

Not interested does not silently close the case. The complete deliberate next-step
chooser and closure controls are Phase 5.4. This step exposes schedule, permitted
preserve, mandatory purchase review and mandatory restriction paths; no close action.

## API, authorization and privacy

- GET `/api/crm/cases/<id>/contact-context/`: explicit workspace facts and current
  recording capabilities, scoped to the currently readable case and selected studios.
- GET `/api/crm/cases/<id>/history/?kind=contacts|events&page=1`: history permission
  required separately. Twenty records per page, stable newest-first ordering.
- POST `/api/crm/cases/<id>/contacts/`: strict payload whitelist, UUID request ID,
  observed revision and actual aware timestamp. Calls the existing transactional
  record_contact service, which rechecks ownership, scheduling, restrictions and scope.
- GET `/api/crm/cases/<id>/contact-requests/<uuid>/`: actor-specific successful
  acknowledgement or 202 Unconfirmed. Absence is not proof of a failed in-flight save.

Case-read authority does not imply interaction history or contact authority. The
historical activity's studio controls its visibility, even after a case transfers.
History can include prior cases/colleague interactions in that authorized studio;
it does not expose their raw case snapshots. Administrative entries return only
actor, time, event, historical studio and permitted note, never raw before/after
JSON, purchase evidence or hidden-studio restriction explanations. Opening notes
require history access and selected authorized opening context.

Safe retry follows prior phases: persist the frozen pending payload in actor/case
scoped tab sessionStorage before posting; reuse its original UUID/input after an
unconfirmed response; recover the original receipt when reopening. Success clears
the pending intent. Definitive validation/revision failure requires refresh; busy,
network and ambiguous access failures retain it. Stored intent includes interaction
notes and is tab-local; logout clears sessionStorage. Ordinary unsaved drafts remain in memory while the dialog is open, including
explicit refresh, but are not persisted to sessionStorage. Confirmed receipt recovery never grants another person's case access.

## Validation

Frontend: 65 tests passed; changed-file lint clean. New tests cover planned vs
unscheduled payloads, aware actual time, mandatory safe outcome transitions, coverage,
validation, pending-intent isolation, contact URL safety and English/Spanish parity.
Backend regression: 366 tests, 358 passed and eight PostgreSQL-only skips.
Private PostgreSQL CRM suite: 174 passed, including concurrency tests; private
cluster stopped afterward. No CRM migration changes.

Browser checks on labelled synthetic cases verified:

1. No-answer scheduled call recorded once, next contact scheduled for tomorrow,
   dialog switched to history and board refreshed.
2. Already-bought report moved the case to awaiting confirmation; outbound shortcuts
   disabled and review date appeared separately from contact scheduling.
3. Explicit opt-out created a persistent restriction and manager-review state;
   outgoing controls disabled, incoming-only recording remained available.
4. History-only account saw two staff members' prior interactions and no money,
   while recording and outbound shortcuts were disabled.
5. Mobile 390x844 fullscreen dialog: width/scrollWidth both 390, incoming form usable;
   temporary viewport reset. No contact shortcuts were activated.

The standalone API tests additionally cover revision conflicts, revoked scope,
colleague recording vs scheduling, invalid timestamp/next action rollback, identical
retries, actor-specific receipts, historical studio privacy, cross-case history,
admin whitelisting and pagination.

## Owner review

Local board: `http://127.0.0.1:3041/follow-ups?site=2&studio=20&search=CRM+QA+5.3`.
Accounts/passwords remain private in `.local-crm/PHASE53_TEST_ACCOUNTS.txt`:

- Contact owner: existing self-claim QA account.
- Coverage recorder: new synthetic coverage QA, with colleague recording but no
  permission to change colleagues' next activities.
- History-only: new synthetic history QA, with history/colleague visibility but no
  contact permission. Select All cases to view these fixtures.

Ready to contact has one synthetic purchase, one trial attendance and two seeded
interactions by different staff. Incoming during review remains available for an
incoming-only recording test. Colleague coverage remains untouched for the coverage
account; existing next action must be preserved. Browser planned attempt, Browser
purchase report and Browser optout were used for save checks and retain that history.

Six synthetic clients/cases, six visits, one purchase, two price options and two QA
accounts were added only to the private working SQLite copy. Manifest and installer:
`.local-crm/phase53-demo.json` and `phase53_demo.py`. Neither is in a repository.
Original imported customers, original accounts and grants are not edited by fixtures.
A read-only comparison against the immutable snapshot confirmed no changes to original
rows across ten client/import/user/profile/grant tables. Live authenticated workspace
and history reads also verified history-only authority and monetary masking (0.073s
and 0.016s in this local smoke check). Three browser-save fixture outcomes were
verified directly: completed attempt counts, next plans and persistent restriction.

Test opening situation/purchase/attendance tabs; logging a call or message with its
next date; incoming contact during review; coverage without schedule changes; history
read-only permissions; administrative history; and narrow-screen navigation. Close
and reopen a case to verify its recorded history persists. No outbound messages need
to be sent to test the module.
