# CRM persistence — Phase 3.1

Status: accepted by the owner on 2026-11-21 after running the verification walkthrough. Local checkpoint commit authorized; no push, production migration or production write.

## Scope

Registered the new `crm` Django app and created its initial migration. Existing client/site/studio/user identities are reused; no additional client collection, hardcoded roles, contact-preference model or studio-policy model is introduced. No public routes, serializers, admin screens, signals, background jobs or automatic follow-up cases are added in this phase.

## Models

| Model | Contents |
| --- | --- |
| `FollowUpCase` | Client/site, responsible studio, optional assignee, lifecycle state, one primary opening reason, first-of-month reference date, immutable opening snapshot/note, internal review date, reported-purchase note/actor/time, closure outcome/note/actor/time and optional purchase reference, revision counter, creation/update timestamps. |
| `FollowUpActivity` | Case, studio at scheduling/contact time, owner at that time, planned/completed/cancelled status, optional scheduled date/time (date required for a plan), channel/direction/outcome, actual employee, completion and recording timestamps, notes, cancellation actor/time/explanation. |
| `FollowUpAuditEntry` | Case, event studio, actor/time, event type, optional activity/restriction links, explanation and before/after metadata. Records changes; never represents a future contact. |
| `ClientContactRestriction` | Client/site-wide restriction, originating studio for private explanation scope, requesting reason, actor/time, removal actor/time/reason. Removed restrictions remain as history; a later request creates a new restriction record. |

Case states: Open, Awaiting purchase confirmation, Restricted manager review, Closed. The first three count as active for duplicate prevention. Restricted review is storage for the already-agreed manager review requirement; it does not add a new approved board column. Its review date is optional; awaiting purchase confirmation requires an internal review date and a reported-purchase note/actor/time.

Reasons support trial, all agreed not-renewed activity distinctions, non-member categories, member categories and Other. The current Returning / other non-member category remains unchanged. The service layer will derive the opening reason from scoped monthly facts; arbitrary public creation is not exposed.

Closure outcomes match the accepted specification. An explanation is required except Purchased / renewed with a supporting purchase reference. The reference must belong to the case's client/site, but may be from a sibling studio. Whether it qualifies for the case objective and what the caller may see are service-layer decisions in later steps.

## Integrity and preservation

Database checks/conditional unique indexes enforce:

- At most one active case per client/site, across responsible studios; awaiting and restricted cases also count. Closed episodes do not block a new episode.
- At most one planned activity per case.
- Valid lifecycle/reason/outcome/channel/direction/event codes, positive case revision and first-of-month opening date.
- Required/mutually consistent closure metadata, confirmation review/report fields and activity planned/completed/cancelled metadata. A scheduled time cannot exist without a date.
- At most one active contact restriction per client/site and coherent explained removal metadata.

Ordinary `save()` runs validation, including client/studio/site consistency, planned studio/owner matching, restriction and case-state checks for new planning, and purchase/audit references. Opening reference fields, completed/cancelled activities and removed-restriction history cannot be rewritten through ordinary saves. Audit instance/queryset updates, deletes and bulk upserts are blocked. Ordinary CRM instance/queryset deletes are blocked; referenced client/studio/actor/purchase records use PROTECT foreign keys to preserve history.

Date-only scheduling is supported explicitly. Planned contacts do not count as attempts. No answer is a completed attempt with actual actor/time, and a subsequent plan has a new identity. Inbound/unscheduled completed activities can coexist with an existing plan and record the actual covering employee. The activity's historical studio is retained independently of later case transfers.

### Limits intentionally reserved for Phase 3.2 / 3.3

A model/schema is not an authorized workflow API. Assignment eligibility, case/history visibility, own/colleague capabilities, qualified closure evidence, setting/removing a restriction and revision/idempotency checks are not public operations yet. Roles/grants remain unchanged.

SQL row checks cannot require a child activity to exist while creating a parent case, nor atomically cancel plans when changing a case/restriction. The next service phase must wrap complete workflows in transactions: create case plus first plan; complete contact plus deliberate next step; cancel outreach while awaiting/restricted/closing; validate reopening against restrictions and other active cases. The example command performs explicit model operations to illustrate storage, not production service authorization. Removing a restriction alone never reopens a case or creates outreach.

`clean()`/ordinary save protections can be bypassed by trusted low-level bulk SQL. Database checks still protect their row-level invariants, but append-only/cross-row rules are not claimed as database triggers. Services and regression coverage will guard these write paths. SQLite does not prove PostgreSQL locking/race behavior; concurrency checks remain Phase 3.3.

Snapshot/audit JSON fields are internal structured objects. The service/serializer contract must whitelist evidence and enforce historical-studio/note/money scope rather than copying the full dashboard response or exposing raw JSON. Site-wide restriction existence is visible separately from the originating studio's private explanation. No such data is exposed by this phase.

## Local migration and verification

Before applying the migration, a consistent private SQLite backup was created:
`.local-crm/backups/working-pre-phase31-20261121T163852Z.sqlite3`.
The plan contained only `crm.0001_initial`; the unrelated pending finance migration was not applied. The backend was restarted after the CRM migration.

- 25 CRM model/verification tests passed.
- Broader regression: 217 tests passed (`crm`, `analytics`, and the six current `core_data.test_*` modules). The obsolete pre-existing `core_data/tests.py` suite is excluded as in previous phases.
- `manage.py check` passed and `makemigrations crm --check --dry-run` reports no drift.
- Five existing local real-data API smoke checks passed (site/studio lists, occupancy, retention follow-up, client directory).
- Checksums/row counts for all 81 existing non-framework data tables matched the pre-migration working copy, including original users, access grants, imports, attendance, purchases and finance data. Framework migration/content-type/default-permission tables receive the expected new CRM registration; no role memberships or capability grants change.
- The four CRM tables are empty after the walkthrough. Private comparison report: `.local-crm/phase31-local-verification.json`.
- No frontend source changes/build required. No production database connection or immutable-snapshot modification.

## Owner verification

From the shared project root run:

```sh
.local-crm/verify-phase31.sh
```

This invokes `manage.py verify_crm_models` against the exact isolated local SQLite working copy. The command refuses other settings/database paths, uses synthetic identities with an unusable password/inactive test actor, and always rolls back all example writes. There is no `--commit` mode. No existing imported client is changed.

Expected walkthrough:

1. Date-only planned contact (no time required).
2. Completed No answer plus a distinct next contact; previous attempt retained.
3. PASS: duplicate active case at a sibling studio rejected by the database.
4. Awaiting confirmation has an internal review date and no planned outreach.
5. PASS: do-not-contact blocks planning; cancelled history remains.
6. PASS: all synthetic examples rolled back, with no lasting users/clients/cases/restrictions.

No new section appears in the website yet. Accept this checkpoint before it is committed locally. Phase 3.2 (guarded workflow services) requires a separate explicit start approval.

## Acceptance checkpoint

Owner confirmed: “perfect, it worked. let's finish phase 3.1 and discuss what we will do in phase 3.2.” Record the accepted model/migration/test checkpoint locally. Phase 3.2 remains discussion only until an explicit start approval. Existing unrelated finance changes remain excluded from the checkpoint.
