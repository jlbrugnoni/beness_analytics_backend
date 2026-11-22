# Guarded CRM workflow services — Phase 3.2

Status: accepted by the owner on 2026-11-21 after running the disposable workflow walkthrough. Local checkpoint commit authorized; no push, deployment or production write.

## Scope and boundaries

Adds `crm/access.py`, transactional `crm/services.py`, service regression tests and a disposable local walkthrough. Existing capabilities, user/group grants, classifications and models are reused. No new migration, public CRM action endpoints, serializers, board, dashboard buttons, automatic cases or messages/calls are introduced.

These are internal backend operations. Returned model instances are not public responses: future APIs must serialize authorized studio evidence, private notes and monetary fields explicitly. They must not expose raw opening snapshots, restrictions, audit metadata or a cached closing-purchase relation directly.

## Workflows

| Service | Behavior |
| --- | --- |
| `create_case` | Requires Create capability and visible client evidence at the responsible authorized studio. Recomputes the selected month's category, derives one reason, freezes a whitelisted opening snapshot and creates the first date-only/optional-time plan atomically. Current/past first-of-month reference dates only. Other requires context. No automatic self-assignment: explicit self-claim or assignment rights are checked separately. |
| `claim_case` | Claim permission, unassigned active case and current contact eligibility required; cannot take another employee's case. Updates the pending activity owner without changing its date. |
| `assign_case` | Assignment permission plus case access. Only active, contact-eligible employees with current studio scope may receive work. Returning to unassigned is explicit. Completed contacts retain their actual employees. |
| `transfer_case` | Transfer permission and both source/destination scope; same site only. Preserve an eligible owner, explicitly return to unassigned, or select a recipient with separate assignment permission. Pending date/time are preserved; completed-history studios and opening facts remain unchanged. Explanation required. |
| `schedule_contact` | Owner with contact access, or independent colleague-schedule permission with explanation. Updates the existing unattempted plan, adding an audit entry, rather than inventing a contact attempt. |
| `record_contact` | Contact permission and case access; other/unassigned cases additionally require Record colleagues' interactions. Stores actual actor/time, channel, direction, outcome and notes. Completing a planned attempt and saving the deliberate next step are one transaction. No answer is completed, not pending. Unscheduled calls/walk-ins create separate completed records. |
| `report_purchase` | Pause outreach, cancel the pending plan, record the reported purchase and require an internal review date. A report does not create a completed interaction or prove imported resolution. Owner/coordinator scheduling rights apply. |
| `reschedule_review` | Change only the internal review date with the appropriate scheduling rights; never creates client contact. |
| `resume_outreach` | Explicit explanation, scheduling rights, new contact date and no active restriction required. Restores an open case with exactly one plan. No automatic resume on a missing import. |
| `close_case` | Own/other closure rights, valid outcome and explanation required. Purchased / renewed requires qualifying imported evidence; a Mindbody-only report must await confirmation. Cancels remaining plans and preserves contact/audit history. Closing restricted review additionally requires the Do-not-contact closure capability. |
| `reopen_case` | Independent reopen permission, explanation and new date; no other active client/site case or active restriction. Preserves opening/interaction history. If the old owner is no longer eligible, an explicit authorized recipient/unassigned choice is required; assignment is not silently changed. |
| `set_do_not_contact` | Effective contact access and visible scoped client required. Creates the site-wide restriction, cancels pending outreach on any active same-site case, and places it in discoverable restricted manager review. This necessary site-wide side effect may affect an inaccessible sibling-studio case without returning it or copying the private opt-out note into that studio's activity. |
| `remove_do_not_contact` | Separate removal capability, current client/studio scope and explanation. Preserves the restriction record and leaves case state/plans unchanged: closed remains closed; restricted manager review remains review. |

Restriction existence is site-wide, while its explanation remains attributed to its originating studio. Create/remove actors and timestamps are always stored on the durable restriction record. Where a case exists, the action also appends a case audit event; when only a closed episode exists, the event is attached without reopening it. No private opt-out explanation is copied across studios.

## Permission and history contracts

- All mutation actors are reloaded from the database and must still be active. Action capabilities use the existing effective direct/group grants and prerequisites, never role names or frontend flags.
- `visible_cases` intersects responsible-studio grants with Own + Unassigned; View colleagues' cases extends it within the existing scope. Missing case/scope is not exposed through an action lookup.
- `visible_activities` requires independent interaction read access and filters by the activity's historical studio, not the case's new studio after transfer. Its read permission is independent of board ownership.
- Assignment selectors require assignment authority, expose only active contact-eligible users for the selected authorized studio and are rechecked on mutation. Read-only coordinators are not recipients.
- Recording a colleague's contact does not grant assignment, scheduling, closure or reopening. An unscheduled coverage contact can explicitly preserve the existing plan/review. Consuming/changing planned work requires independent scheduling or closure authority.
- Incoming contacts while awaiting confirmation or restricted review can explicitly preserve the review, including the owner who cannot resume outbound contact. Outbound contacts in those states are blocked. A repeated inbound opt-out may be recorded without creating a second restriction.
- A newly recorded explicit opt-out requires the restriction next step; a reported Already bought outcome requires purchase review, except a covering/incoming-review employee may preserve the current work and leave their report in the interaction for the authorized owner to review.
- Closing Not interested ends that episode, not future outreach globally. The explicit site-wide restriction is separate.

## Dates and evidence

Scheduling stores a local calendar date with optional local wall time; date-only work is not converted to midnight UTC. Current site mappings are explicit: ES → Europe/Madrid and DO → America/Santo_Domingo. A transfer within these sites preserves the exact scheduled date/time. Unknown site calendars fail closed. New studios requiring a different timezone within a site need an explicit configuration extension before use; this step does not silently infer arbitrary new zones. Actual contact timestamps must be timezone-aware and no later than recording time; the recording timestamp is stored separately.

Opening snapshot fields are whitelisted: reference month/category/activity, originating studio, provisional/warning codes, relevant trial/expiry dates and source purchase identifiers. Client contacts, money, purchase arrays and free-form source notes are not copied.

Purchased / renewed remains a manual closure action. Evidence must belong to the same client/site, be a positive non-trial service purchase, not be future-dated, and satisfy the objective’s date/coverage boundary. Trial closure additionally requires a positive amount and may use a later purchase outside the historical 30-day KPI. Membership-related reasons require a new tracked membership with at least 15 days of validity and a later expiry than the opening membership when known; extra class packs cannot resolve renewal. Prepaid renewals may be sold before the reference month if their new coverage reaches that month and extends the opening expiry. The original opening source/latest purchase is not treated as new resolution evidence. This is a conservative manual-evidence gate, not the Phase 6 import-refresh/suggestion engine.

Evidence outside the actor's transaction scope requires Cross-studio resolution confirmation. Without it, hidden and nonexistent purchase IDs receive the same unavailable response. With it, the audit records only generic support confirmation, never the hidden transaction ID/name/amount. Money access is not granted by confirmation. The raw internal closing-purchase reference must still be filtered by future API serializers.

## Transactions and the next integrity step

Every write runs in a transaction; invalid next-step/permission/evidence input rolls back the completed contact, plan and audit together. Ordinary open cases finish with exactly one plan. Awaiting/restricted/closed states finish with none; confirmation requires its review date. Client-first, then case row locks establish consistent ordering for case creation, updates and site-wide restrictions on databases with row locking. Existing database uniqueness remains authoritative.

Case revisions advance and an optional `expected_revision` already rejects stale calls. No client-facing revision/idempotency protocol or SQLite concurrency guarantee is claimed. Phase 3.3 remains the dedicated step for mandatory request revisions, repeated submissions, contention/retry behavior and disposable PostgreSQL validation. Future APIs must call these services rather than performing independent ORM writes.

## Verification

- 73 CRM checks pass (26 persistence/walkthrough checks plus 47 workflow/calendar checks).
- Broader regression: 265 tests pass across `crm`, `analytics` and the six current `core_data.test_*` modules. The pre-existing obsolete `core_data/tests.py` exclusion remains unchanged.
- `manage.py check`, Python compilation, whitespace checks and CRM migration-drift check pass. No migration is generated or applied.
- The local service walkthrough passed against the existing private SQLite working copy. Every synthetic identity, grant, visit, purchase, case, activity, audit entry and restriction is rolled back; no phone/message integration is invoked.
- A repeat-run table checksum/count report is stored privately at `.local-crm/phase32-local-verification.json`. No production connection or immutable snapshot modification is used.
- No frontend source changes; no new browser workflow to review in this step.

## Owner verification

Run this command from any Terminal directory:

```sh
/Users/joseluisbrugnoni/Beness_analytics/.local-crm/verify-phase32.sh
```

It demonstrates case creation, denied coordinator assignment, eligible claiming, duplicate prevention, completed No answer plus next plan, colleague walk-in with denied schedule change, reported-purchase review, imported-evidence closure, reopening, opt-out and removal without automatic reopening. Expected ending:

`PASS: all synthetic workflow examples rolled back. Existing clients, users, grants and imports unchanged.`

The command refuses non-local settings/database paths and has no commit option. Wait for owner acceptance before committing Phase 3.2. Discuss Phase 3.3 and obtain its explicit start approval separately.

## Acceptance checkpoint

Owner confirmed: “perfect, it worked. let's finish phase 3.2 and discuss what we will do in phase 3.3.” Record this accepted workflow/access/test checkpoint locally. Final regression: 265 tests passed. The walkthrough rolled back all examples; all 88 local tables matched before/after checksums and the four CRM tables remained empty. Phase 3.3 remains discussion only until explicit start approval. Unrelated finance changes remain excluded.
