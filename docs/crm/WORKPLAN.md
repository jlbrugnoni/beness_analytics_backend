# Client overview and follow-up module — agreed work plan

Updated 2026-11-22. Branch in both repositories: `feature/client-follow-up`.

## Working agreement

- Production is read-only for the initial snapshot. All development, uploads, repairs,
  permission changes and acceptance work use the isolated local SQLite working copy.
- Use one feature branch per repository with matching names. Use an accepted-step
  commit per repository when that repository changes. Do not create phase branches
  unless an isolated experiment or parallel release actually needs one.
- Complete one agreed subphase at a time. Report changes, validation, limitations,
  and specific owner test instructions; then STOP and wait for acceptance.
- Owner acceptance permits recording the accepted work in a commit. Explain the
  next step and discuss open decisions; wait for explicit approval to START it.
  Approval of the current step is not approval to start the next step.
- Do not push, merge to main, deploy, or perform production writes without the
  relevant explicit authorization. Earlier feature release approvals do not apply.
- No automatic production case creation, seeding, data reset or local DB publication.
- Never commit databases, snapshots, reports, credentials, private logs or exports.

## Accepted product direction

Frontdesk and managers can use the monthly Clients dashboard. Studio selectors
include only assigned studios (including multiple assignments); a single studio is
automatically selected. Backend scope applies across API, profiles, searches,
aggregates, exports, interaction histories and assignment targets.

Reuse existing monthly retention categories and trial/purchase evidence. Cases are
created deliberately, with an opening reason/month snapshot and latest situation
shown separately. V1 closure is manual and supported by evidence/suggestions.
Do not interpret a changed filter/month, an omitted client, or missing imported
purchase as proof of resolution. No automatic eligibility generation in V1.

The new `crm` app owns FollowUpCase, FollowUpActivity and FollowUpAuditEntry.
An activity moves from planned to completed/cancelled; no answer completes an actual
attempt. Completing an attempt and scheduling the next contact are atomic. One
planned contact per active case. Audit entries record changes, not future contacts.
Defer broad contact-preference/studio-policy models; retain a durable do-not-contact
control. Case reason can be stored on the case unless multiple independent reasons
are approved. One active case per client/site with a responsible studio is proposed;
confirm the cross-studio privacy/ownership behavior in Phase 0.

Board: Overdue, Today, Upcoming, Awaiting purchase confirmation. Column placement
comes from next activity and case lifecycle. Accepted corrections add per-studio
Shared mode for V1, retaining assignment mode for later use. Studio/site grants
and independent view/contact/close permissions still apply. Cards load on scroll.
Outgoing WhatsApp/email/SMS messages can await reply without a new date; response
completion keeps the existing next interaction by default, with optional authorized
rescheduling. Original messages and separately recorded responses remain auditable.

## Preparation checkpoint — isolated environment (accepted)

- [x] Create matching feature branches from current local main.
- [x] Verify the actual Analytics production project, environment and backend repo.
- [x] Export a consistent read-only PostgreSQL snapshot to verified local SQLite.
- [x] Preserve an immutable baseline and create a separate writable working copy.
- [x] Start isolated localhost backend/frontend with visible environment label.
- [x] Verify row counts, row-level fidelity, foreign keys and SQLite integrity.
- [x] Owner accepted preparation with “we can continue”; individual manual test results were not separately recorded.
- [x] Owner accepts the preparation step; record the accepted setup in feature-branch commits.

Evidence: snapshot 2026-11-18T21:38:04.480375+00:00, 84 verified tables,
SQLite integrity and foreign keys passed. The untouched baseline is separate from
the writable working copy. Read-only local API smoke checks passed for sites,
studios, monthly occupancy, retention follow-up and the client directory. Local
health/login returned HTTP 200, the environment badge rendered, and the compiled
login client targeted localhost:8041. Three conversion/fidelity tests and changed-file
frontend lint passed. Owner accepted this checkpoint on 2026-11-18. Preparation
is recorded in feature-branch commits; no push, deployment, production mutation or
CRM schema change is included.

Preparation is accepted and committed (backend2704cc0, frontend7289f71).
Phase0.1 was explicitly approved to start and has now been accepted by the owner.
Phase0.2 and all six decisions, including site-wide do-not-contact handling, are
accepted and committed (backend92b184f). Phase0.3, including its consolidated
remainder, is accepted by the owner on2026-11-19. The design is permissions-first;
role bundles remain editable, rather than hardcoded Frontdesk/Manager behavior.
Phase1.1 read-only audit is accepted by the owner. Its documentation was committed as `36c69ad`. Phase1.2 was explicitly approved
and is accepted by the owner following the local permission test. No production operations
or automatic grant changes were performed.
No CRM functionality or new permissions are implemented in preparation.

## Phase 0 — business definitions and agreed interface

0.1 Confirm monthly categories, overlapping indicators and retained non-member definition.
    Accepted by the owner. [Accepted specification](CLASSIFICATIONS_PHASE_0_1.md)
    documents source behavior, six site/month snapshot comparisons, anonymized cases,
    and D-01/D-02/D-03 decisions. D-03 now records the owner's attendance-and/or-
    purchase rule for Retained and Abandoned non-members. Overall Phase0.1 is accepted;
    this step has no code/data changes. Commit the accepted specification.
0.2 Confirm case boundaries, cross-studio purchases, date-only scheduling, closure,
    awaiting-confirmation and do-not-contact behavior. Accepted by the owner;
    [accepted decision record](CASE_RULES_PHASE_0_2.md). All six decisions and the
    consolidated subphase are accepted; documentation only.
0.3 Approve permission matrix and Clients dashboard, board and dialog layouts.
    Accepted by the owner. [Accepted specification](PERMISSIONS_UI_PHASE_0_3.md)
    captures accepted permissions-first direction and contact-user assignment
    eligibility, including case/interaction read prerequisites. Explicit entire-site
    and selected-studio union rules are also accepted. View colleagues' cases is an
    accepted configurable read permission. Separate coverage interaction recording
    is also accepted. Separate creation/claim/assignment/transfer permissions are
    accepted. Colleague scheduling and own/colleague closure/reopening permissions
    are accepted. The consolidated restriction/information-access/UI/acceptance
    proposal and overall Phase0.3 are accepted; this step is documentation only.
Deliverable: versioned specification and testable acceptance criteria.

## Phase 1 — permissions, scopes and shared classification services

1.1 Audit all current dashboards/profile/search/export access paths and aggregates.
    Explicitly authorized and completed; [audit](ACCESS_AUDIT_PHASE_1_1.md) and
    [route inventory](ACCESS_SURFACE_PHASE_1_1.md) are accepted by the owner.27 routes
    inspected and19 local in-memory/read-only probes recorded. No permission
    implementation, user grant changes or production access. Separate finance
    working-tree changes are left untouched. Do not begin1.2 before its start gate.
1.2 Add independent view, contact, create, self-assign, assign-others, studio-wide
    visibility, close/reopen, profile and dashboard-section permissions; preserve
    existing users through an explicit reviewed compatibility migration.
    Implemented locally and accepted by the owner: [delivery and owner tests](PERMISSION_FOUNDATION_PHASE_1_2.md).
    Additive default-false schema plus read-only compatibility preview; no automatic grants.
1.3 Implement consistent studio-scoped access and assignment eligibility.
    Implemented locally and accepted by the owner after the studio-scope preview:
    [delivery and owner tests](LOCATION_ACCESS_PHASE_1_3.md). Shared scope rules,
    display-only parents, recipient checks and protected assignee lookup are included.
    Full dashboard/client API guards and response integration remain Phase1.4.
1.4 Extract reusable analytics calculations without changing existing results.
    Implemented locally and accepted by the owner on 2026-11-20:
    [delivery and owner tests](ANALYTICS_ACCESS_PHASE_1_4.md). Includes the outstanding
    endpoint guard inventory, selected studio client/history/aggregate/export contracts,
    navigation guards, shared classification helpers and SQLite date grouping fix.
    Existing-user compatibility grants remain an explicit production rollout review.
Acceptance: capability/scope/money tests and existing dashboard regression comparisons.

## Phase 2 — read-only Clients dashboard

2.1 Monthly dataset: one client row with applicable indicators, filters/counts,
    pagination/search/sorting and agreed category definitions. Implemented locally
    and accepted by the owner on 2026-11-21:
    [dataset contract and owner review](MONTHLY_CLIENT_DATASET_PHASE_2_1.md).
    Backend only; read-only monthly overview API, no new screen until2.2.
2.2 Dashboard with assigned-studio selection, month navigation, Members/Non-members/
    Trials tabs and category/activity filters; no case actions yet.
    Implemented locally and accepted by the owner on 2026-11-21:
    [UI delivery and review steps](MONTHLY_CLIENT_UI_PHASE_2_2.md).
2.3 Scoped profiles and histories; hide monetary amounts without can_view_money.
    Implemented locally and accepted by the owner on 2026-11-21:
    [profile delivery and review steps](CLIENT_PROFILES_PHASE_2_3.md).
Acceptance: compare representative real months; test single/multiple-studio users.

## Phase 3 — CRM persistence and lifecycle services

3.1 Models: FollowUpCase, FollowUpActivity, FollowUpAuditEntry, durable do-not-contact.
    Implemented locally and accepted by the owner on 2026-11-21:
    [models, integrity boundaries and verification](CRM_MODELS_PHASE_3_1.md).
3.2 Guarded create/claim/assign/schedule/complete/report-purchase/close/reopen actions.
    Implemented locally and accepted by the owner on 2026-11-21:
    [guarded workflows and verification](CRM_WORKFLOWS_PHASE_3_2.md).
3.3 Constraints, revision checks, duplicate submissions, atomic next activity creation,
    history preservation and concurrency tests. SQLite cannot prove PostgreSQL locking.
    Implemented locally and accepted by the owner on 2026-11-21:
    [request integrity, PostgreSQL races and owner verification](CRM_INTEGRITY_PHASE_3_3.md).
Acceptance: model/service/permission tests; no auto-generated production cases.

## Phase 4 — deliberate case creation and assignment

4.1 Dashboard Create/Open actions and existing-case owner/next contact indicators.
    Implemented locally and accepted by the owner on 2026-11-21:
    [scoped case summaries, read-only dialog and QA review](DASHBOARD_CASE_SUMMARIES_PHASE_4_1.md).
4.2 Creation dialog with reference snapshot, newer evidence, studio/assignee/date/note.
    Implemented locally and accepted by the owner on 2026-11-21 after successful case creation:
    [creation API, retry handling and QA review](CASE_CREATION_PHASE_4_2.md).
4.3 Self-claim and manager reassignment; surface disabled/ineligible employee work.
    Implemented locally and accepted by the owner on 2026-11-21 after successful manual testing:
    [assignment permissions, retry behavior and QA review](CASE_ASSIGNMENT_PHASE_4_3.md).
Acceptance: each category, historic-month warnings and assignment boundaries.

## Phase 5 — frontdesk board and contact dialog

5.1 Date/lifecycle queries using responsible studio local date.
    Implemented locally and accepted by the owner on 2026-11-21:
    [scoped board API, queue rules and review report](BOARD_DATA_PHASE_5_1.md).
5.2 My/Unassigned/authorized All views; desktop cards and mobile column tabs.
    Implemented locally and accepted by the owner on 2026-11-21 after successful manual testing:
    [board interface, request behavior and owner review](BOARD_UI_PHASE_5_2.md).
5.3 Situation/contact/history dialog, actual-contact recording and contact shortcuts.
    Implemented locally and accepted by the owner on 2026-11-21 after successful manual testing:
    [contact workspace, save rules and review](CONTACT_WORKSPACE_PHASE_5_3.md).
5.4 Require a deliberate next step: next activity, awaiting confirmation or closure.
    Implemented locally and accepted by the owner on 2026-11-21 after successful manual testing:
    [next-step selection, manual closure and owner review](NEXT_STEPS_PHASE_5_4.md).
Acceptance: frontdesk workflow walkthroughs including no answer and unscheduled calls.

## Phase 6 — current situation and evidence-supported closure

6.1 Opening vs latest classification, attendance, membership validity and purchases.
    Implemented locally and accepted by the owner after successful manual testing:
    [immutable opening/current comparison, scope and review](SITUATION_COMPARISON_PHASE_6_1.md).
6.2 Suggested manual closure with evidence; distinguish individual payment from renewal.
    Implemented locally and accepted by the owner after successful manual testing:
    [resolution evidence, conservative review and validation](RESOLUTION_SUGGESTIONS_PHASE_6_2.md).
6.3 Reported Mindbody purchases pause contact until reviewed against imported evidence.
    Implemented locally and accepted by the owner with the simplified interface:
    [reported-purchase review, explicit next steps and validation](PURCHASE_REVIEW_PHASE_6_3.md).
Before 6.4: owner requested a simpler everyday interface. Implemented locally and
accepted: [UI simplification checkpoint](FOLLOWUP_UI_SIMPLIFICATION.md).
6.4 Post-commit import/correction/rollback refresh, retryability and data freshness.
    Implemented locally and accepted by the owner on 2026-11-22:
    [transactional source freshness, draft preservation and closure evidence](DATA_FRESHNESS_PHASE_6_4.md).
Acceptance: repeat/out-of-order/incomplete imports, cross-studio purchase rules and rollback.

## Phase 7 — manager oversight and completed cases

7.1 Counts and studio/employee filters for permitted managerial scope.
    Implemented locally and accepted by the owner after successful manual testing:
    [operational summary, employee scope and verification](OPERATIONAL_OVERVIEW_PHASE_7_1.md).
7.2 Completed-case history, outcomes and authorized reopening.
    Implemented locally and accepted by the owner after successful manual testing:
    [completed cases, scoped history and reopening](COMPLETED_CASES_PHASE_7_2.md).
7.3 Optional outcome-based grouping after owner confirms its usefulness.
    Implemented locally and accepted by the owner after successful manual testing:
    [outcome counts and filtering](OUTCOME_SUMMARY_PHASE_7_3.md).
Acceptance: coverage, reassignment, history and role-specific visibility.

## Correction checkpoint before Phase 8 — accepted

Owner accepted the complete correction step on 2026-11-22 after successful manual
testing, including the final response scheduling option. The accepted scope covers
Clients filters/categories/scrolling and current profiles, client case/interaction
history, trial conversion display, reversible per-studio Shared mode, automatic
board card loading, and awaiting-reply messages with optional next-contact scheduling.

- [Clients corrections, interaction extensions and validation](CLIENTS_PAGE_CORRECTION.md)
- [Shared workflow, settings and verification](SHARED_WORKFLOW.md)

The backend foundation was committed as `501a0ca`; the remaining accepted correction
work is being recorded in matching feature-branch milestone commits. Unrelated
finance changes, private QA data and exports are excluded. No push, main merge,
production migration or deployment is authorized by this acceptance.
Phase 8 subsequently started; see the acceptance checkpoint below.

## Phase 8 — pilot and release

8.1 Integrated access/action matrix and existing analytics/finance regressions.
    Technical validation completed locally and accepted by the owner:
    [validation results and real-client pilot checklist](VALIDATION_PHASE_8_1.md).
8.2 One-studio local/pilot walkthrough; deliberate case selection, no historic flood.
    Accepted after the owner tested real cases, interactions and a weekly import.
8.3 Backups, migrations, release sequence, feature enablement and recovery runbook.
8.4 Frontdesk/manager guides; explicit approval before main merge/push/deployment.

Each numbered subphase has its own owner acceptance/start gate, not only each phase.

### Phase 8.1 — authorized and validated locally

Review the integrated access/action matrix against the accepted feature branches,
using isolated local databases and a clean checkout when needed to exclude unrelated
uncommitted finance work. Cover single/multiple-studio users; shared and assignment
modes; client profiles, histories and money visibility; creation/contact/response/
scheduling/closure/reopening; and attempts to access unauthorized studios or actions.
Run existing analytics and finance regressions against the release candidate.
Produce a concise Spanish acceptance checklist with concrete expected results.
Report any remaining issues before proceeding. The owner explicitly authorized these tests.
The validation report records results, the retired planner-suite skip and full-project
lint warnings. Await acceptance before advancing. The owner requested real clients
and their usual account for the next pilot; no additional demo accounts or clients
are to be created in the working application. Temporary automated test fixtures are
isolated and discarded. The proposed next scenario is case/interactions creation
followed by a new weekly report import in the local working copy.

### Additional corrections following the real-client pilot

The owner reported the real-case/interactions/new-week import scenario worked and
requested attendance evidence for missed/cancelled bookings, quieter shared cards,
case-reason filters, and independent column scrolling with visible headings.
Implemented and validated locally; await acceptance of this correction batch before
advancing. See the final section of `CLIENTS_PAGE_CORRECTION.md`. No additional demo
accounts or clients were introduced into the working app.

Active-case Status changed filter and card badges were explicitly approved for
implementation. The read-only, bulk responsible-studio comparison is implemented;
original reasons and manual closure are preserved. Validation and owner review
steps are appended to `CLIENTS_PAGE_CORRECTION.md`. Await acceptance of the current
correction batch before committing or advancing the release steps.

The owner additionally authorized an audited Update follow-up reason action for
non-purchase status changes. Implemented and validated locally with migration
`crm.0006`: separate working reason, immutable opening reference, reviewed badge
baseline, existing management rights and source/revision safeguards. Await owner
acceptance of the correction batch. Real-data write verification used a separate
private copy; working cases remain for the owner's review.

Correction awaiting review: reason updates now require the dedicated user/group `can_update_followup_reason` capability, independent of contact and scheduling privileges. Existing studio visibility, original reason history and colleague explanation rules remain enforced. Local migration 0025 applied after backup.

Phase 8 final corrections awaiting user acceptance: independent Schedule/Data/Manual visibility, group-based permission editing in user forms, preservation of historical individual grants via assigned groups, and corrected users-table pagination. Local migrations 0026–0027 applied after backup. Verification: 34 focused backend tests (4 PostgreSQL-only skips), migration preservation test and 124 frontend tests passed; lint has only existing MainPage hook warnings. Phase 8 closure awaits review.


## Phase 8 local acceptance checkpoint

The owner accepted the final edit-user fix and requested closure of phase 8's local
implementation and testing work. All pilot corrections listed above are accepted,
including missed/cancelled attendance evidence, shared-mode card cleanup, reason
filters, column scrolling, status-change badges, audited reason updates and their
dedicated permission, section visibility, group membership-based permission editing,
and corrected user pagination. The final user-loading regression is fixed; 125
frontend tests and targeted lint pass. Backend validation results above retain their
stated scope and skips; the full regression suite preceded the final UI/access
migration refinements, which have focused tests and migration-preservation checks.

This checkpoint closes local development/pilot review. It does not certify release
steps 8.3 and 8.4 as completed. Remaining work, to be discussed and authorized:

1. Prepare a production release/recovery runbook: database backup and restore,
   migration order and PostgreSQL rehearsal, environment configuration, deployment
   sequence, smoke checks and recovery after new interactions have been recorded.
2. Review real group memberships, migrated individual-grant groups, studio scope,
   new section grants and shared-mode settings before enabling ordinary staff.
3. Update concise Spanish frontdesk/manager guidance for the final interface.
4. Review the final feature-branch candidate, exclude unrelated finance changes,
   rerun release checks on the final candidate, then obtain explicit authorization
   for main merge, push and deployment. Production remains untouched.

Accepted changes are recorded as local feature-branch milestone commits. No new
feature phase has been authorized by this acceptance.
