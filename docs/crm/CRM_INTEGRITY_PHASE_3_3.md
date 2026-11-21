# CRM request integrity and concurrency — Phase 3.3

Status: accepted by the owner on 2026-11-21 after running the rollback-only integrity walkthrough. Local checkpoint commit authorized; no push, deployment or production write.

## Delivered

All thirteen CRM mutation services now require an actor-scoped UUID `request_id`. Updates to existing cases additionally require the positive `expected_revision` that the caller observed. Removing a contact restriction requires its exact `restriction_id` and observed restriction revision. Creation has no existing case revision; a new explicit stop request is intentionally not conditional on a case version, so newer requests cannot be defeated by old scheduling work.

A new `WorkflowReceipt` stores actor, request UUID, action, a SHA-256 input fingerprint, completion time, target case/restriction and applied revision. It does not store request notes, client contacts, financial details or the full response. Actor/request uniqueness and receipt-result coherence are enforced in the database. Completed receipts cannot be rewritten through ordinary model/queryset APIs.

The receipt reservation, business changes, audit and successful completion are one transaction. A failed operation leaves no receipt or partial contact/plan. Only one simultaneous request can reserve a given actor/UUID. An identical successful retry rechecks current permissions/scope and returns the existing authorized target without performing the action again. Reusing the UUID with different input/action conflicts. Different actors have independent keys; version and domain uniqueness still prevent conflicting writes to the same work.

The returned internal model has `_crm_replayed`, `_crm_applied_revision` and `_crm_request_id` metadata. A replayed case reflects current authorized state, while applied revision identifies the original successful action; a replay never rewinds later work. Restriction replay identifies that particular restriction record, which may now be removed while a newer restriction is active. Future API serializers must independently load the current client-wide flag and must not infer “contact allowed” merely from the replayed old record. Raw internal models/metadata remain unsuitable for direct public serialization.

The request fingerprint includes the observed revision and normalized defaults. Retrying an uncertain save means the same UUID and same payload. Refreshing and deliberately changing the intended action means a new UUID/current version. Failed actions are rolled back and do not reserve their key permanently. No automatic external call/message is made by any of these services.

## Lost-update and lifecycle protection

- Existing-case actions lock the client before the case, then recheck scope and revision. PostgreSQL locks only the case row in the joined case query (`of=('self',)`); the client is already locked.
- Case completion uses a validated compare-and-swap update against the previous revision, advancing it atomically. A changed revision rolls back contact, plan, audit and receipt together.
- Final invariants require exactly one ordinary-open plan, matching the case owner/studio; all review/closed states have no outbound plan. Existing database constraints remain authoritative.
- Restriction removal uses a validated compare-and-swap against exact identity/revision and active state. Removing an old restriction cannot remove a later request for the same client/site.
- Known PostgreSQL serialization/deadlock/lock-timeout and SQLite busy/locked errors are rolled back and converted to a retryable conflict. No blind automatic action retry is introduced. Unknown database failures are not silently swallowed; the same successful-request receipt remains the recovery mechanism if the response was lost after commit.

### Newer opt-outs versus old removals

An explicit repeated stop request must not disappear merely because the site-wide flag is already active. `ClientContactRestriction` now has a revision, and the new append-only `ContactRestrictionAssertion` preserves every explicit request with its actor/time, originating studio and private note. Reasserting an existing flag advances its revision instead of creating a parallel active flag. Its original history remains immutable. The manager must refresh before removing a newer request.

A repeated incoming opt-out recorded on an existing restricted case also reasserts the restriction. It preserves the existing review date rather than granting the recording employee scheduling rights. A new restriction on an ordinary/awaiting case still cancels outbound work and moves it to restricted manager review. Site-wide existence remains separate from private request notes; `visible_restriction_assertions` requires interaction-read access and the assertion's historical studio scope.

If old removal commits first, the newer request creates a new active flag. If the newer request commits first, old-version removal fails. Either ordering preserves the newer explicit request. This is an integrity extension of the accepted site-wide restriction behavior, not automatic reopening or outreach.

## Migration and local environment

`crm.0002_contactrestrictionassertion_workflowreceipt_and_more` adds receipts, restriction revisions/assertions and their constraints. A consistent backup was created before applying it:
`.local-crm/backups/working-pre-phase33-20261121T185730Z.sqlite3`.
Only the CRM migration was applied to `.local-crm/working.sqlite3`; no unrelated finance migration was applied. Backend restarted after migration. Framework migration/content-type/default-model-permission registrations changed as expected; no user/group grants changed.

PostgreSQL 16.8 was already installed. A new disposable cluster was initialized under `.local-crm/pg-phase33`, with no production data or copied credentials. It uses a private owner-only Unix socket on its own port, peer authentication, and no TCP listener. Tests create/destroy only `test_crm_phase33` in that cluster. Private settings explicitly override all connection values; no production connection is used. The server was stopped after verification.

## Verification

- SQLite regression: **290 checks**, **282 passed and 8 PostgreSQL-only tests explicitly skipped**. Includes CRM, analytics and the six current `core_data.test_*` modules; the existing obsolete `core_data/tests.py` exclusion remains unchanged.
- PostgreSQL: **98 CRM checks passed**, including all **8 simultaneous-transaction/lock tests**. No skipped concurrency checks are counted as PostgreSQL proof.
- Actual PostgreSQL races cover identical contact retries, duplicate creation, competing claims, contact versus closure, transfer versus contact, scheduling versus opt-out, and an old restriction removal versus a newer stop request.
- A separate PostgreSQL test holds a client row lock and observes the competing backend in `pg_stat_activity` waiting on a lock, then confirms completion after commit. This verifies actual blocking, not only a final uniqueness result.
- Request tests cover absent/invalid identifiers and revisions, changed-key payload conflicts, replay after newer work, permission/studio revocation, actor key isolation, failed final-step/receipt writes, transient errors, compare-and-swap conflicts, private assertion scope, immutable receipts and stale restriction identities.
- Django system checks, Python compilation, whitespace and CRM migration-drift checks passed.
- Local walkthrough ran successfully and rolled back all examples. Checksums/row counts for **85 existing data tables** matched the pre-migration copy; all **six CRM tables are empty**. Private evidence: `.local-crm/phase33-local-verification.json`.
- No frontend changes or public CRM endpoints. No production writes or immutable-snapshot changes. Existing finance working-tree changes remain separate.

## Owner review

Run from any Terminal directory:

```sh
/Users/joseluisbrugnoni/Beness_analytics/.local-crm/verify-phase33.sh
```

Expected walkthrough:

1. Same creation request reuses one case/plan.
2. Same contact save creates one attempt/next plan.
3. Changed input cannot reuse a successful request UUID.
4. An outdated screen cannot overwrite the newer schedule.
5. An invalid next step leaves no partial attempt/audit/receipt.
6. A newer stop request defeats a stale removal.
7. `PASS: all synthetic integrity examples rolled back. Existing clients, users, grants and imports unchanged.`

The command is restricted to the exact isolated working SQLite copy and has no commit mode. It does not claim to reproduce PostgreSQL row locking; that was verified separately above.

For optional local PostgreSQL reproduction, `.local-crm/verify-phase33-postgres.sh` starts the existing private cluster if needed, runs all 98 CRM tests, and stops it if the script started it. It never accesses production. The Phase 3.2 walkthrough was updated to pass observed versions and UUIDs and remains tested.

Wait for owner acceptance before committing this subphase. Phase 4's dashboard Create/Open case integration requires a separate discussion and explicit start approval.

## Acceptance checkpoint

Owner confirmed: “perfect, it worked. let's finish phase 3.3 and discuss what we will do in phase 4.” Record the accepted integrity/migration/test checkpoint locally. Validation remains 98 PostgreSQL CRM tests (including all eight concurrency checks), and 290 SQLite regression checks (282 passed, eight PostgreSQL-only checks explicitly skipped). Local examples rolled back, 85 existing data tables matched, and all six CRM tables remained empty. The disposable PostgreSQL server is stopped. Phase 4 remains discussion only until explicit start approval. Unrelated finance changes remain excluded.
