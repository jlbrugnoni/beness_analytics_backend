# Phase 5.4 — deliberate next steps and manual closure

Implemented locally and accepted by the owner on 2026-11-21 after successful
manual testing. Recorded in feature-branch commits. No push, production write
or schema migration. Phase 5 is now accepted through Phase 5.4.

## Interface and workflow

Recording an ordinary interaction now requires an explicit Next step selection:

- Schedule next contact: date required, time optional in the studio's local calendar.
- Await purchase confirmation: review date and reported purchase details required.
  When the actual outcome is Already bought, its required interaction notes supply
  the purchase report; other outcomes display a separate report field.
- Close case: explicit closure outcome and explanation, or qualifying imported
  purchase evidence for Purchased / renewed. Both interaction and closure save
  together, with neither committed if any part fails.
- Keep existing next action: only permitted unscheduled coverage or incoming contact
  during review/restriction; no implicit ownership or schedule change.

The chooser contains only currently permitted paths and starts unselected. A changed
actual outcome/direction clears the previous choice and hidden resolution details.
Not interested never silently selects closure. A new Do-not-contact request still
forces the persistent restriction flow rather than allowing a conflicting next call;
that explicit outcome itself determines the mandatory next step. An authorized
reviewer can subsequently close the restricted case without removing its flag.

Client situation also contains a standalone Close case section for users with
closure authority. This creates no actual interaction and does not require contact
permission. It reuses the same outcome/evidence controls. Purchased / renewed is
unavailable without visible qualifying evidence; explanatory text distinguishes a
reported purchase from imported resolution evidence. The selected purchase's service,
date, studio and validity dates are visible; monetary masking remains unchanged.

After closure the board and monthly list refresh, the case leaves active work, and
the open dialog shows closed status, outcome and studio-local closure time. History
remains accessible there; contact controls are disabled. A later dedicated completed
case list/reopening UI remains Phase 7. No history or client data is deleted.

## Authority and evidence

Own-case and colleague-case closure use their separate capabilities. Restricted
review or active do-not-contact work additionally requires restricted-case closure
permission. Closing a case never removes the persistent site-wide restriction.
No role names imply these permissions. Viewing history, recording contacts,
scheduling colleagues' work and closing cases remain independent controls.

Evidence selection is a bounded preview of qualifying purchases from the latest 100
visible purchases for this client in selected authorized studios. It uses the same
validation as the final service, without granting access to hidden transactions:

- Membership objectives require a new qualifying tracked membership with valid
  coverage and extended expiry, rather than extra classes or the original source.
- Trial and non-member objectives retain their existing positive-purchase/date rules.
- Trial options, future purchases and other invalid evidence are excluded.
- The public API also checks selected-studio evidence scope before a new mutation;
  an injected hidden/unselected transaction ID is rejected generically, even if the
  actor has the separate cross-studio-confirmation capability.

The trusted service's cross-studio confirmation behavior is preserved for future
Phase 6 work; this step does not expose hidden purchase IDs, details or financials.
The candidate preview is not an automatic closure recommendation or exhaustive
purchase search. Broader reconciliation, evidence discovery and suggestions remain
Phase 6. Source classifiers and existing closure qualification rules are unchanged.

A recorded Already bought result may close only when the explicitly selected
outcome is Purchased / renewed and qualifying imported evidence passes validation.
Otherwise it must remain a permitted purchase review/coverage action. The service
now permits this explicit evidence-backed combination, without allowing an unverified
client statement to resolve the case. Qualification is factored into one shared
validator used by preview and mutation.

## API and request integrity

Existing POST `/api/crm/cases/<id>/contacts/` accepts next_step close plus explicit
closure_outcome, closure_note and purchase_id. Non-closure steps reject meaningful
closure fields. Transactional workflow services continue to validate the observed
revision, active state, recording and closure permissions, restriction and evidence.
Errors roll back actual attempt, next plan/closure, audit and receipt together.

New POST `/api/crm/cases/<id>/close/` accepts strict request_id, expected_revision,
outcome, note and purchase_id fields. It invokes close_case and creates no contact.
GET `/api/crm/cases/<id>/close-requests/<uuid>/` checks the actor-specific successful
receipt or returns 202 Unconfirmed. Current case scope and closure authority apply.
The contact workspace context adds explicit closure authority, outcomes and safe
candidate DTOs. Responses remain private/no-store.

Standalone closure and combined interaction saves retain the existing safe-retry
contract: persist a frozen actor/case-scoped intent in tab sessionStorage, reuse the
original UUID/input, and confirm the successful receipt without applying it again.
A definite validation/revision failure requires review/refresh; ambiguous network,
busy or access failures retain the pending request. Ordinary unsaved closure fields
are not persisted. Logout clears tab sessionStorage. Closing the dialog and switching
tabs are blocked during a save; pending intents remain recoverable afterward.

The contact payload adds default-empty closure fields, which match the service's
previous defaults. Existing Phase 5.3 receipt fingerprints and pending intents remain
compatible; the browser accepts legacy pending payloads with their original UUIDs.

## Validation

- Backend regression: 378 tests, 370 passed and eight PostgreSQL-only skips.
- Private PostgreSQL CRM suite: 186 passed, including transaction races; cluster
  stopped after verification.
- Frontend: 72 tests passed; changed-file lint and whitespace checks clean.
- Twelve new API scenarios cover standalone closure without contact authority,
  own/other/restricted permissions, combined atomic closure/retry, rollback,
  membership vs extra-class evidence, imported confirmation, hidden ID rejection,
  stale revisions, revoked access, receipts and strict payloads.
- New frontend tests cover explicit next-step intent, required explanation/evidence,
  outcome compatibility, canonical payloads, closure pending-intent isolation and
  legacy contact recovery. Existing contact tests now require explicit choices.

Browser checks on synthetic fixtures verified an initially disabled save until a
next step is selected, interaction + Not interested closure with retained history,
manual purchase-review choice with mandatory report, and purchase-supported closure
by a reviewer with no contact permission. The latter had no completed interaction;
its administrative history showed the reviewer closing the case. The membership
selector offered only the renewed membership, excluding the extra-class pack.
The 390px fullscreen evidence form had equal clientWidth/scrollWidth; viewport reset.
No calls, messages or emails were sent.

## Owner review

Local URL: `http://127.0.0.1:3041/follow-ups?site=2&studio=20&search=CRM+QA+5.4`.
Private QA account details: `.local-crm/PHASE54_TEST_ACCOUNTS.txt`.

- Closing owner: contact + own closure; cannot close restricted work.
- Closing reviewer: case/history read + own/other/restricted closure; no contact
  permission. Select All cases, then close from Client situation.

Ready to choose, Ready to close, Purchase evidence, Membership evidence and Restricted
case remain for owner review. Browser standalone close also remains untouched.
Browser atomic close is closed with one actual interaction; Browser evidence close
is closed from its purchase with no interaction; Browser purchase review is awaiting
confirmation. All retain their audit history.

The private installer added nine labelled synthetic clients/cases and visits, five
purchases, three price options and two new QA users, only in working SQLite. Manifest
and installer remain outside both repositories (`phase54-demo.json`, `phase54_demo.py`).
Original imported clients, purchases, attendance and original accounts/grants are not
modified by fixtures or browser actions. A read-only comparison confirmed original
rows unchanged across ten client/import/user/profile/grant tables. Private verification
`phase54-verification.json` records the three save outcomes, six untouched review
cases, closure-only authority, masked membership evidence and a 0.059s live context
read. This is a local smoke measurement, not a production load benchmark.

Test selecting each permitted next step; missing explanation/evidence; trial versus
membership evidence; normal owner versus restricted-case reviewer; and closure from
both recording and Client situation. Verify closed cases leave the board, while the
open dialog retains interaction and administrative history. No outbound communication
is required to test these paths.
