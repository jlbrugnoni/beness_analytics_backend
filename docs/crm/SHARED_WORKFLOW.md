# Optional per-studio shared follow-up workflow

Accepted by the owner on 2026-11-22 as part of the completed correction checkpoint.
Implemented on feature/client-follow-up. Local commits only; no push or production
migration. User requested retaining assignments for later.

## Behavior

Shared mode makes a studio's cases visible to its case readers, within existing
studio/site grants. Contact-authorized staff can record any visible studio case
and schedule its next contact/review without colleague-record/manage permissions
or an ownership-change explanation. Each actual contact still records its actor,
actual/recorded timestamps, direction, outcome and notes. Do-not-contact, purchase
confirmation, revision, one-active-case-per-client/site and money/history boundaries
remain. Case creation still requires its separate permission.

The board becomes Studio queue, with date columns and review counts. Assignment
controls, individual employee filters, ownership tabs and unassigned summary are
hidden in entirely shared scopes. Mixed scopes include shared work plus the user's
permitted assignment work; assignment-mode ownership rules remain for other studios.
Stale shared/employee URL filters normalize to the current mode. Completed cases,
client profiles and case dialogs use the same mode-aware visibility. Stored owners
are hidden in shared DTOs, not cleared. Assignment/claim writes are rejected in
shared mode. Newly created shared cases intentionally have no individual owner.

Closing/reopening remain separate grants: in a shared studio either existing ordinary
close grant permits closure of a visible shared case; restricted closure still
requires its additional permission. No contact grant manufactures closure/reopen
permission. Shared reopening preserves a stored ineligible former owner without
making that user eligible for assignments. The actor recording contact must still
be active, contact-authorized and studio-scoped. Existing owners and plan assignments
stay matched and become operational again if shared mode is disabled. New ownerless
cases remain unassigned when returning to assignment mode.

## Management and integrity

Settings -> Studios -> Follow-up workflow has a switch per authorized studio.
The new can_manage_followup_settings capability is independent of contact and user
management, and defaults false for user/group profiles. Existing superuser behavior
applies. Permission forms include the new capability; no closed role presets exist.
The UI explains the target mode and effects before a confirmation dialog submits.

StudioFollowUpWorkflow stores studio, mode and revision. Missing policies retain
legacy assignment behavior, allowing unconfigured/new studios to be enabled
deliberately in Settings. Migration 0004 initializes existing studios in shared mode
for the agreed first version. It advances existing case revisions to invalidate
old forms, while preserving owners, activities, lifecycle status and audit history.
The accompanying core_data 0024 adds the management flags. No finance migration is
part of this feature.

Explicit mode changes append immutable StudioFollowUpWorkflowAudit records with
studio, actor, time, old/new mode, request UUID and revisions. Settings lists show
the latest actor/time. Successful duplicate requests acknowledge one change;
changed inputs/stale revisions conflict. Studio locks are acquired before client/case
locks in workflows and mode changes, so settings and saves serialize. A setting
change advances the studio's case revisions and changes its scoped freshness token.
Old forms must refresh; unrelated studios' tokens are unaffected. Settings access
and audit DTOs remain limited to authorized studios.

## Validation and local setup

- 484 backend tests passed, with 13 PostgreSQL-only skips on SQLite.
- All 286 CRM tests passed on isolated PostgreSQL, including concurrent mode/contact
  saves, competing mode changes and identical-request replay.
- All 101 frontend tests passed; changed-file lint and migration/whitespace checks
  passed. Clients, Follow-ups and Settings routes compiled via local HTTP.
- Live API tests verified shared visibility/contact permissions without colleague
  rights, denied staff settings access, denied foreign-studio changes, settings
  replay and a mode-off/on round trip on the secondary QA studio.
- Eleven pre-migration original tables retained their rows; case revisions alone
  were excluded as deliberate invalidations. Original owners, activities, contact
  history, source data and user grants were unchanged. Two QA setting audit entries
  demonstrate the tested round trip. No actual contact was recorded by live tests.

A private SQLite backup was saved before migrations in .local-crm. Both migrations
were applied only to the working copy. Existing studio policies are shared; no
production database was accessed. One new QA manager (studios 20/21) and one synthetic
ownerless case provide repeatable review without editing original account grants.
Private guide: .local-crm/SHARED_MODE_REVIEW_ES.txt. No browser or screen inspection
was performed, following the owner's standing instruction.

Stop for owner review before committing this correction batch or starting Phase 8.
