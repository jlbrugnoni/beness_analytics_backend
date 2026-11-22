# Phase 6.3 — reported Mindbody purchases and internal review

Implemented locally and accepted by the owner with the simplified interface after
successful manual review. Recorded in feature-branch commits. No push, deployment,
production writes or schema migration. Unrelated finance work remains untouched.

The owner subsequently requested a simpler frontdesk interface. The current UI
is described in [Follow-up simplification](FOLLOWUP_UI_SIMPLIFICATION.md); the
workflow and API guarantees below remain applicable.

## Workflow

The existing Already bought interaction outcome still pauses outreach and cancels
the contact plan while retaining the original interaction. The new Client situation
panel shows the report author, timestamp, studio, note and internal review date.
An overdue review is internal work; reaching its date never resumes outbound
contact. The purchase report itself is not imported proof of resolution.

Users with existing scheduling authority can explicitly:

- Postpone internal review, choosing today or a later date and an explanation.
  The case remains awaiting_confirmation with no planned contact.
- Resume client follow-up, choosing today or a later contact date, optional local
  time and an explanation. The case becomes open with exactly one next-contact
  plan. It retains the original report and appends the review decision to history.

The Phase 6.2 evidence panel remains separate. A qualifying imported purchase
allows an authorized user to review and explicitly submit closure. Extra classes
are not membership-renewal evidence. No import, review deadline or review action
automatically closes a case or creates a completed call/message.

## Authority and privacy

An assigned owner with contact permission or a user with manage-other-case-activities
permission can manage review work within readable selected studios. Contact/history
access alone does not grant this authority. A manager can manage internal work
without contact permission. Closure retains its independent permissions.

Report body/author/time/studio require client-interaction-history permission and
visibility of the historical report studio. The latest awaiting_confirmation audit
event must match the saved report's author and note; missing or inconsistent legacy
provenance is hidden rather than assigned to the current studio by assumption.
Transfer does not make the old report visible to users limited to the new studio.
Amounts in imported evidence retain the existing money permission behavior.
Restricted and closed cases cannot use the new purchase-review actions, even when
the user can manage schedules. Existing do-not-contact protections remain intact.

## Contract and retry handling

- Contact context gains a whitelisted purchase_review DTO; no raw snapshot/audit
  records are serialized. GET is read-only and private/no-store.
- POST cases/:id/purchase-review/ accepts only postpone/resume, UUID, expected
  revision, explanation and the date/time fields appropriate to that action.
- A guarded transaction locks client/case, reloads actor permissions, checks the
  current state and revision, appends administrative events and saves a receipt.
- Exact UUID/payload replay acknowledges once; changed input conflicts. Current
  case scope/authority apply to retries and acknowledgements.
- GET cases/:id/purchase-review-requests/:uuid/ acknowledges the actor's own saved
  decision. Unknown requests return unconfirmed without disclosing another actor.
- The browser stores uncertain submissions by actor/case and retries the same
  immutable intent. Definite validation/stale errors require refresh. Pending saves
  block competing contact/closure/assignment actions in the dialog.
- The review and closure components have distinct React keys so refresh cannot
  duplicate or preserve an unrelated action panel. Future review dates are kept
  as the initial date when reopening the postpone form.

## Validation

- SQLite: 420 tests, 412 passed and eight PostgreSQL-only tests skipped.
- Private PostgreSQL: all 228 CRM tests passed, including concurrency coverage.
- Frontend: 87 tests passed; lint clean for all changed components.
- CRM migration dry-run: no changes; both repository diff checks clean.
- Local HTTP: seven labelled scenarios, owner/history-reader/manager profiles,
  masked money, scoped notes, paused outreach, no workflow writes on reads.
- Final API verification maximum response 0.067 seconds. Ten original data/user/
  access tables compared to the immutable snapshot: no original records changed.
- Browser: repeated postponement, explicit resume with date/time, qualifying
  purchase closure, reader with evidence but no review/closure actions; mobile
  dialog width and scrollWidth both 390 pixels.
- Eight synthetic cases installed privately. Browser postpone remains awaiting
  confirmation with Nov 25 review; Browser resume has Nov 24 10:30 plan; Browser
  close is closed as Purchased / renewed. All eight have zero completed contacts.

Private installer, manifests, credentials, screenshots, logs and owner review
instructions remain under .local-crm outside both repositories. Detailed checklist:
PHASE63_REVIEW.txt. Post-import refresh/correction/rollback work is Phase 6.4 and
has not started.
