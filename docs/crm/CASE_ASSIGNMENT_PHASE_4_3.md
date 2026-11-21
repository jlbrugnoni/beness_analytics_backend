# Phase 4.3 — claiming and reassignment

Implemented locally and accepted by the owner on 2026-11-21 after successful
manual testing. Recorded in a feature-branch commit. No production writes, push,
migration or import change in this step.

## Behavior and permissions

The case summary now includes assignment controls. Eligible contact users with
`can_claim_followup_cases` see Assign to me on unassigned active cases. Users with
`can_assign_followup_cases` may select an eligible employee or explicitly return a
case to Unassigned, with an optional audit note. Neither permission implies the
other. Existing studio scope and own/colleague visibility continue to apply.

Inactive employees and employees without effective contact permission or studio
access are excluded from the selector. A warning remains visible in the case
summary when the current owner is no longer eligible. This does not silently
unassign or close the case. Managers without contact permission may coordinate
assignments but are excluded from contact-user choices. Closed cases have no
assignment controls. Assigning restricted/paused work does not resume outreach.

The existing service updates the case owner and its planned activity atomically,
preserving the scheduled date/time and completed historical contacts. Every change
records the actor and old/new owner in the audit history. Assignment cannot transfer
the responsible studio; transfer remains a separate permission/workflow.

## API and retry behavior

- GET `/api/crm/cases/<id>/assignment-context/`: current revision, permitted actions,
  current-owner eligibility and eligible employee choices only when assignment is permitted.
- POST `/api/crm/cases/<id>/assignment/`: action claim/assign, UUID request ID and
  observed expected_revision. Assign requires an explicit employee ID or null;
  claim rejects assignment fields. Unknown fields are rejected.
- GET `/api/crm/cases/<id>/assignment-requests/<uuid>/`: actor-specific successful
  receipt; otherwise 202 Unconfirmed, never a guarantee that a write failed.

All endpoints enforce current studio filters and scope. Mutation authority, employee
eligibility and revision are checked again by the transactional service. Stale work
returns 409 and requires deliberate refresh. Retry with identical UUID/input confirms
the existing successful operation without another audit or overwriting later work.

A user who assigns a case away without colleague visibility gets a generic success
acknowledgement, the dialog closes and the list refreshes. Successful receipt recovery
does not grant access to case details or employee history. Current action permission
and responsible-studio access are required when recovering a successful receipt.

Pending changes are retained in tab sessionStorage before submission, scoped by
actor/case. The stored payload includes an optional assignment note. Confirmed saves
and definitive rejections clear it; logout clears session storage. Network failures,
storage-busy responses and ambiguous access failures retain the original UUID and
payload for safe retry. Restoring the dialog checks the actor-specific receipt.
Normal unsaved choices/notes are not persisted. Refresh after a definitive conflict
reloads current state rather than automatically submitting the old assignment.

## Validation and owner review

SQLite regression: 330 tests, 322 passed and eight PostgreSQL-only skips.
Private PostgreSQL CRM suite: 138 passed, including concurrency tests; the private
cluster was stopped after the run.
Frontend: 51 tests passed; changed-file lint clean. No CRM migration changes.
Twelve new API scenarios exercise claims, reassignment/unassignment, planned-contact
preservation, retries, actor-specific receipts, invisible assigned-away cases,
permission/studio revocation, stale revisions, strict payloads and closed cases.

Browser checks on labelled synthetic cases verified self-claim, a competing change
while the dialog was open, the resulting refresh-required conflict, refreshed current
owner, successful reassignment, preserved contact date and inactive-owner warning.
The browser test touched only the case labelled Browser claim and reassignment.

Review locally at Clients, October 2026, Estepona, search `CRM QA 4.3`:

1. Log in as `crm-qa-followup-self@local.invalid`, open Ready to claim and select
   Assign to me. It should show your name and preserve the contact date.
2. Log in as `crm-qa-followup-manager@local.invalid`, open Ready to reassign,
   choose an eligible QA employee and save. The list and summary should update.
3. Open Ineligible owner. Check the warning and confirm Former contact QA does
   not appear as an eligible choice. Reassign to a QA employee or Unassigned.
4. The self-claim account must not see assignment controls for colleagues' cases.

Use the existing private QA password from `.local-crm/PHASE42_TEST_ACCOUNTS.txt`.
Fixture IDs and the local-only installer are recorded outside both repositories in
`.local-crm/phase43-demo.json` and `phase43_demo.py`. Four labelled synthetic
clients/cases, four attendances, one trial option and one inactive synthetic employee
were added; original users and imported customer data were not edited. A read-only comparison
against the immutable snapshot confirmed original client, attendance, purchase, sale
line and original user/profile/grant rows remain unchanged.

The board/contact interface remains Phase 5; no activity completion, outreach,
case closure or production-side automation is included here.
