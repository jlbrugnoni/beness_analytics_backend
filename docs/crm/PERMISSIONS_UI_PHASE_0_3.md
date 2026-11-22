# Phase 0.3 — capabilities, scope and interface

Status: accepted by owner on 2026-11-19, including the consolidated remainder.
This specification is the accepted Phase0.3 deliverable. No implementation,
permission grants, user/group changes or data changes are included.

## Decision 1 — capabilities and contact eligibility (accepted)

Do not hardcode behavior for Frontdesk/Manager names. Define independent capabilities,
then allow editable groups/roles to bundle them and users to receive direct grants.
Future role names/structures must not require CRM code changes. Existing role labels
in earlier planning describe example responsibilities, not closed role logic.

The owner proposed can_contact_clients and can_view_client_interactions. Interaction
visibility is intersected with allowed site/studio scope. A user lacking effective
client-contact permission cannot be assigned a case, even if they can view its history.
Assignment selectors list eligible contact users for that studio, not every employee
with studio access. Separate self-assignment/assign-others permissions still apply
and do not themselves make a person eligible to receive a case.

Owner accepted the prerequisite: effective contact access and assignment eligibility
also require the reading permissions for the case and its interaction history within
the user's permitted scope. This prevents outreach without reviewing earlier contacts.
Read-only users are not assignable merely because they can inspect interactions.

Assignment selectors show only active users with the case's studio scope, effective
can_contact_clients and the necessary case/interaction read capabilities. The backend
must recheck these conditions on assignment/claim. Assign-to-self and assign-to-others
remain independent actions, not substitutes for recipient eligibility. Exact capability
names/prerequisite validation will be completed in the permission matrix.
No new grants or default bundles are applied by this discussion.

## Existing-code observations

core_data.GroupAccessProfile currently stores capability flags. UserAccessProfile
stores capability flags AND allowed_sites/allowed_studios. Capability grants combine
from groups and direct user grants. Location selection currently resides on the
USER profile, not GroupAccessProfile, even if surfaced alongside group settings in
the interface. Whether to add group-level location inheritance is a separate scope
decision, not an implicit part of the contact-permission proposal.

The existing Admin group has operational/global shortcuts. New CRM/dashboard
capabilities need an explicit compatibility/security design in Phase1; do not infer
new unrestricted CRM authority from a role name. Django technical superuser handling
will be specified separately from ordinary editable group bundles.

## Decision 2 — site/studio scope combination (accepted)

Owner accepted these rules on 2026-11-19:

- Selected-studio grants authorize only those studios.
- An explicit entire-site grant authorizes all studios belonging to that site,
  including studios added to it later.
- Explicit site-wide and individual studio grants combine by union, including
  grants across different sites. Entire Spain plus Piantini authorizes all Spanish
  studios and Piantini, not every Dominican studio.
- A parent site shown for navigation because a studio belongs to it is NOT an
  implicit entire-site grant. Estepona access can expose Spain as a selector
  container without authorizing another Spanish studio.
- Location scope never grants action, dashboard, contact, assignment or money
  capabilities. Those remain independent and are intersected with location scope.
- Location grants stay on individual user profiles initially. Capabilities may be
  inherited from editable groups or directly granted to users; group-level location
  inheritance is not included in this decision.

Implementation must preserve the distinction between explicitly granted sites and
parent sites inferred for display. Existing helper fallback behavior is not the
new CRM contract. No existing user grants have changed during this discussion.

## Decision 3 — own, unassigned and other-assignee case visibility (accepted)

Owner agrees with separating board visibility, interaction history and actions,
and requested configurable access to other employees' cases for calls/walk-ins.

Owner accepted the refined permission and requested moving on to coverage actions.
Use one capability labelled View colleagues' cases (`can_view_other_cases`, final
identifier subject to implementation matrix).
It is the same studio-wide read extension previously called View all studio cases,
not a second redundant permission. It reveals other assignees' cases only within
the viewer's existing location scope. Employee filtering is a UI convenience, not
an implicit per-colleague access grant. Default My cases remains available; users
with this capability may search/browse All studio cases when covering a colleague.

Without it, case-board access is own + unassigned. With it, other assigned cases
become readable, with their owner clearly shown. Case read access does not itself
grant reassignment, contact recording, rescheduling, closure or other mutations.
Interaction-history read permission remains separate and studio-scoped.

Whether and how a permitted covering employee records an interaction on a colleague's
case is a separate action-permission decision still to discuss. No ownership or
scheduled activity is automatically changed simply by opening another person's case.

## Decision 4 — interaction recording while covering a colleague (accepted)

Owner accepted a separate Record interactions on colleagues' cases capability.
It requires effective contact permission, case/interaction-history read access,
View colleagues' cases and access to the case's studio.

- Case ownership does not change. Record the actual employee/time on the interaction.
- Unexpected calls and walk-ins create completed, unscheduled activities.
- Existing planned contact or internal review stays unchanged unless the covering
  employee independently has permission to change it. Preserving the existing next
  action is a deliberate allowed save path for these unscheduled coverage records;
  it does not violate the one-planned-activity invariant or silently drop next work.
- Recording alone grants no assignment, rescheduling, closure or reopening rights.
- The dialog identifies both the case owner and the actual recording employee.
- Incoming communication can be recorded under a do-not-contact restriction;
  outbound follow-up remains blocked. The interaction must distinguish direction.

## Decision 5 — case creation, claiming, assignment and transfer (accepted)

Owner accepted four independent capabilities:

- Create follow-up cases: create a case with its opening reason and first contact date.
- Claim unassigned cases: assign an unassigned case to oneself, only if eligible.
- Assign/reassign cases: assign accessible cases to eligible employees or return
  them to unassigned. This does not grant contact eligibility to the assigning actor.
- Transfer cases between studios: change the responsible studio within the same site.

Creation grants no implicit assignment rights. A creator lacking assignment rights
creates an unassigned case. Claiming cannot take an already-assigned colleague's case.
Separate action permissions determine assignment at creation, including self-claim.

Assignment requires case access and an active recipient with effective contact,
case/history reading and studio access. Transfer requires access to both source and
destination studios. The owner must remain eligible in the destination, be replaced
by an eligible employee, or become unassigned. No scope is granted by assignment.

Reassignment updates the employee responsible for the pending activity as part of
the same audited operation, preserving its scheduled date and completed history.
Assignment rights do not independently grant rescheduling. Transfers must not
silently change contact timing; timezone/date handling will be specified with the
scheduling/interface contract before implementation.

Capabilities are independent of role/group names. A person may create/assign work
without contact permission and without being eligible to receive a case.

## Decision 6 — changing colleagues' planned work (accepted)

Owner accepted a separate Manage colleagues' scheduled activities capability.

- Owners with effective contact permission may manage their own next-contact and
  internal review dates.
- With the additional capability, users can schedule/reschedule this work on
  colleagues' accessible cases within their authorized studios.
- The coordinating actor needs case access and the other-case visibility required
  by Decision3, but does not need contact permission solely to coordinate work.
- Every change records its actor. Changing a colleague's schedule requires a short
  explanation. Ownership and completed-contact history remain unchanged.
- Scheduling rights grant no contact recording, reassignment, closure or reopening.
- Cancelling planned contact cannot leave an ordinary open case with no next action.
  The existing lifecycle invariants still apply; restricted/awaiting-confirmation
  cases cannot gain outbound contact through scheduling permission.

## Decision 7 — own/colleague closure and reopening (accepted)

Owner accepted the previous proposal and requested the remaining items together.

- Close own cases: close cases assigned to the actor.
- Close colleagues' or unassigned cases: close other accessible cases in authorized studios.
- Reopen closed cases: reopen accessible cases with a reason and new contact date,
  subject to the no-other-active-case/client/site constraint.

These are independent of contact, assignment and scheduling. Closing others' work
requires its case visibility. A reviewing user can close without being eligible for
client contact. All agreed outcome/evidence/explanation and actor/time requirements
remain. Do-not-contact restrictions are not overridden by these capabilities.

## Consolidated permissions, interface and acceptance proposal (accepted)

The owner accepted the following consolidated proposal with “agree, we can continue”.
It supplements accepted Decisions1–7. Role/group names remain editable bundles,
not hardcoded behavior. Capability names and dependencies will be formalized in
Phase1.2 without changing this agreed behavior.

### A. Do-not-contact controls

Effective contact users may set the site-wide restriction with an explanation, as
already agreed. Add an independent Close do-not-contact cases authorization requiring
case visibility and the applicable ordinary close-own/close-others capability.
Removal has its own permission and required explanation. Closure preserves the
restriction; removal never resumes outreach/reopens work. Permitted inbound recording
remains available; outbound calls/messages/shortcuts and new cases stay blocked.

### B. Information-access capabilities

Define independent View Clients dashboard, View client profiles, View follow-up
cases and View client interactions capabilities, intersected with accepted location
scope and case-board visibility. Contact eligibility retains its read prerequisites.
Client timelines show permitted-studio history regardless of the recording employee;
they do not expose inaccessible-studio notes or amounts.

Reuse can_view_money for amounts, within authorized scope only. Purchase names,
dates and validity can remain visible without amounts. Scope-labelled spending
must not silently use site-wide/lifetime aggregates from inaccessible studios.

Grant analytical dashboard sections explicitly (monthly/weekly summaries, attendance,
occupancy, retention, trial conversion, revenue, rankings); a dashboard view grant
does not override money/data/location prerequisites. Preserve the already agreed
separate cross-studio resolution-confirmation capability without detailed transaction
exposure. Export client data requires a separate grant and identical filtering and
monetary masking. Exact names/dependencies and existing-user compatibility will be
specified/tested before implementation; no new grants are applied now.

### C. Interface proposal

- Clients dashboard: assigned-location/month filters, classifications, trial/activity
  indicators, search, scoped profiles and permission-controlled Create/Open case.
- Board: My/Unassigned and permitted All studio cases; Overdue/Today/Upcoming/
  Awaiting purchase confirmation. Default My cases; visible owner on cards.
- A visible Needs review entry/filter exposes restricted and due internal-review
  work to eligible viewers without inventing a fifth Kanban column or contact attempt.
- Dialog: original/current situation, permitted purchase/attendance evidence,
  interaction form, next action and timeline; administrative history expandable.
  Incoming-only recording remains possible when outbound outreach is restricted.
- Completed history: closure outcomes and authorized reopening. Capability checks,
  not Frontdesk/Manager role names, determine visible controls.
- Mobile: column tabs/counts instead of a wide board. English/Spanish labels match
  the existing app. No drag/drop in the first release; edits use explicit actions.

### D. Acceptance scenarios

Verify view-only supervisors cannot be assigned; eligible contact users can be
assigned only in authorized studios; colleagues' case read/record/schedule/close
rights remain independent; site-navigation parents grant no site-wide authority;
profile/history/export/money scopes are respected; restrictions block outbound but
permit incoming records; review work stays discoverable; one-active-case and
one-planned-contact constraints survive repeated/concurrent actions. Test hidden
controls AND direct API/deep-link/export requests. Use local SQLite for workflow
acceptance plus disposable PostgreSQL for production-specific concurrency checks.

## Subphase checkpoint — accepted

The owner accepted Decisions1–7 and the consolidated do-not-contact, information-
access, UI and acceptance-check proposals. Overall Phase0.3 is accepted. Record it
in a documentation-only commit on feature/client-follow-up. No user grants, models,
application logic or data have changed in this subphase; no push/deployment is included.

Next: propose Phase1.1's detailed access-audit scope and wait for explicit start
approval. The audit will map existing APIs, profiles, searches, exports, dashboard
aggregates, navigation and capability/location helper behavior to these requirements.
Implementation of permissions remains Phase1.2 and later approved subphases.

## Implementation details to resolve in their approved subphases

These are implementation tasks, not unresolved business decisions:

- Final capability identifiers, prerequisite validation and existing-user compatibility.
- Server-side explicit-site vs inferred-parent-site handling and permission revocation.
- Stable studio attribution for histories across case transfers and scoped queries.
- Export/direct-request safeguards and scope-labelled monetary aggregates.
- Concrete screen layouts, responsive behavior and discoverable Needs review work.
- Repeated-request/concurrency checks and PostgreSQL-specific release validation.
