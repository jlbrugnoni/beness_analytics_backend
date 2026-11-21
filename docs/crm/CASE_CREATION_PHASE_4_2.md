# Phase 4.2 — deliberate follow-up creation

Implemented locally and accepted by the owner on 2026-11-21 after confirming
that case creation worked. Recorded in a feature-branch commit. No push,
production write or schema migration in this step.

## Behavior

Create follow-up opens from the monthly list or details. The reference reason and
month come from the selected monthly classification. Latest scoped attendance and
qualifying non-trial purchase are shown separately; historical months and newer
purchases carry review reminders. Money follows the current money permission.

Choose a relevant authorized responsible studio, an eligible employee or Unassigned,
a first contact date, optional time and opening note. Other requires an explanation.
Assignment and self-claim remain separate permissions; creation alone grants neither.
Saving atomically creates the case, first planned activity, audit and request receipt.
The dashboard refreshes and opens the summary only when current read permissions
allow it, using the created case studio even if it differs from the list filter.

## API and safety

- GET `/api/crm/clients/<id>/creation-context/`: scoped preview and eligible choices.
- POST `/api/crm/cases/`: strict whitelist, UUID request ID and signed preview required.
- GET `/api/crm/creation-requests/<uuid>/`: actor-specific successful receipt, otherwise
  202 Unconfirmed. An absent receipt is not proof that an in-flight write failed.

The 15-minute signed preview binds actor/client/studio/month and a hash of the
server-derived monthly row. The service recomputes and validates it under the client
lock before creation. A changed or expired preview requires refreshing; reasons and
snapshots cannot be supplied by the browser. Current scope, assignment eligibility,
site-wide restrictions and the one-active-case rule are rechecked on save.

Retries reuse the original normalized payload and UUID. A matching completed receipt
can confirm success after preview expiry. Creators without colleague-case visibility
receive only a generic success acknowledgement when appropriate; no case ID or details
are revealed. Permission and studio changes still apply to recovery requests.

The browser persists an unconfirmed intent in the current tab sessionStorage before
sending. Fields remain frozen until confirmation or a definitive validation rejection;
network errors and ambiguous server failures retain the original request for retry.
Reopening or reloading checks its status. The pending payload includes its opening
note, so this is tab-local storage, cleared by successful confirmation or logout;
normal unsaved drafts are not persisted. There is no cross-device recovery UI.

## Validation

- SQLite regression: 318 tests, 310 passed and eight PostgreSQL-only skips.
- Private PostgreSQL CRM suite: 126 passed, including concurrent write tests;
  private cluster stopped after the run.
- Frontend: 46 tests passed; changed-file lint clean.
- Browser: saved one synthetic unassigned case and its first plan; saved a second
  synthetic case to another authorized studio and opened its correct summary.
  Checked historical reference and newer-purchase warning with amount hidden.
  Fixed the form markup after the browser caught a non-submitting primary action.
- API tests cover stale/expired/forged previews, duplicates, retry/recovery, assignment
  and scope revocation, self-claim, Other explanation, restrictions and privacy.

## Owner review

Use the local Clients dashboard, October 2026, Estepona, search `CRM QA 4.2`.
Private local account details and fixture IDs are outside the repositories in
`.local-crm/PHASE42_TEST_ACCOUNTS.txt` and `phase42-demo.json`.

Five labelled clients remain uncreated: Ready to create, Other reason, Newer purchase,
Studio choice and Self-claim. Two additional labelled clients were used for browser
save verification. All new fixture users, attendance, purchase and case records are
synthetic local-only data; imported production clients are not used for case writes.

Review creating an unassigned or assigned case, requiring Other explanation, the
newer-purchase reminder, optional time and repeated opening after save. For multiple
studio selection use the multistudio QA account; for self-assignment without assigning
others use the self QA account. Existing-case claiming/reassignment UI is Phase 4.3.
The board and contact recording remain Phase 5.
