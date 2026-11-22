# Phase 1.1 — access-control audit

Status: accepted by owner on 2026-11-19. Audit date: 2026-11-19.
Branch: feature/client-follow-up. No implementation or permission/data changes.
Requirements: [accepted permissions/UI](PERMISSIONS_UI_PHASE_0_3.md),
[case lifecycle](CASE_RULES_PHASE_0_2.md), [classifications](CLASSIFICATIONS_PHASE_0_1.md).

## 1. Method, evidence and limits

- Read backend/frontend code, permission helpers, serializers, existing tests and
  access-administration paths. Inventory: [27 analytics routes](ACCESS_SURFACE_PHASE_1_1.md),
  including24 GET routes. References are current source behavior, not future grants.
- Ran19 local in-process probes using in-memory identities/permission profiles,
  patched only inside the audit process. No test employee, group, token or profile
  was created/saved. No real person's access was changed.
- Used immutable production-20261118T213804Z.sqlite3, opened with mode=ro and
  PRAGMA query_only=ON. No live production request or write was performed.
- Checked GET paths and read-only helper behavior. Mutation endpoints were inspected
  statically; no POST/PATCH/DELETE/reset/import/repair was executed by this audit.
- Private scripts/results are `.local-crm/phase11-*`, outside both repositories.
  Committed evidence contains counts/booleans, never client names, contacts, IDs,
  passwords, tokens or source rows.
- An attendance payload raised a SQLite date-grouping error. That probe proves
  execution reached payload code, not successful data disclosure. See F-11.
- This is a targeted CRM/dashboard access audit, not a complete penetration test,
  full finance audit, production reproduction or PostgreSQL concurrency validation.
  Separate uncommitted finance changes in this workspace were left untouched.

## 2. Current access map

### Backend authentication and capabilities

[core_data/access.py](../../core_data/access.py) resolves group/direct capabilities
by OR. [capabilities.py](../../core_data/capabilities.py) currently has operational
and finance arrays only: there are no CRM, client-profile, individual analytical
section or client-export flags. Unknown capability names currently return false.

Authenticated analytics GET handlers mostly use IsAuthenticated only. Monetary
fields often call money_value/money_rows helpers, which is distinct from permission
to enter a section. Login and health are intentionally public; they are not CRM data
APIs. DRF's project default is AllowAny, so every new protected view must explicitly
set authentication/permission requirements rather than rely on defaults.

The ordinary Admin GROUP has hardcoded global location/operational shortcuts.
Django superusers also bypass grants. Do not append CRM flags to the operational
array or reuse the Admin global-scope shortcut for new CRM behavior by accident.
An editable group name must not itself authorize new CRM actions.

### Location helper

scoped_queryset_for_user:
1. Global-access users bypass filtering.
2. Explicit allowed_sites and parent sites of allowed_studios are combined internally.
3. If a studio_field and any selected studios exist, filter to those studios;
   the explicit-site grants are not unioned in that branch.
4. Without a studio_field, fall back to the combined site IDs.
5. include_null_studio can include unassigned rows anywhere in those parent sites.

This differs from the agreed strict union of explicit site-wide grants and selected
studios. Parent site IDs useful for navigation must not become authorization.

resolve_access_payload returns allowed_sites after adding inferred parents, without
separate explicit-site IDs. UserAccessProfileSerializer still exposes the stored
explicit allowed_sites. New clients must receive an unambiguous scope contract.

### Frontend

[routePermissions.js](../../../beness-analytics-frontend/src/constants/routePermissions.js)
has finance/settings/upload/schedule-edit routes, but no dashboard-section,
Clients or Retention view grants. [mainPage.js](../../../beness-analytics-frontend/src/pages/mainPage.js)
shows these navigation items to signed-in users and treats unmatched routes as
allowed. Header client search also has no dedicated profile/search capability gate.

useAccess reads cached sessionStorage. MainPage fetches effective permissions when
mounted; browser events refresh cached UI state. This is useful presentation state,
not a security boundary. Backend requests must recompute effective access after
revocation; a cached/tampered client payload must never authorize an operation.

### Main surfaces and existing checks

| Surface | Existing protection | Missing/new requirement |
| --- | --- | --- |
| Monthly/weekly summaries, trends, weekly report | Login; helper scope; many money fields masked | Per-section grants; avoid embedded unauthorized sections |
| Attendance, retention, conversion, revenue, occupancy | Login; varying scope helpers; money masks where relevant | Explicit section grants plus uniform authorized/requested scope |
| Client directory / top clients | Login; studio-scoped metrics constrain population | Distinct view/rank grants; selected-scope aggregates and bulk export guard |
| Header client search / core Client API | Login; site-based client scope | Client visibility based on permitted studio association, minimal fields and read grants |
| Analytics client profile | Login; allowed-studio metric existence gate | Profile permission; selected-scope contract, unknown-studio exclusion |
| Client history | Login; site-based client existence, then scoped child rows | Profile/history grant; authorize client first; no outside-client metadata shell |
| Retention activity/purchase dialogs | Login; snapshot/child studio scope; amounts masked | Retention/client permissions; linked evidence and list/detail consistency |
| Research CSV | Login; studio-scoped dataset and money mask | Separate authorized bulk export/read permissions |
| Raw attendance/sales/service reports | can_upload_data; studio scopes; money-aware serializers | Do not give CRM readers upload/reset/edit rights just to read clients |
| User administration / all_users | can_manage_users | Dedicated minimal eligible-assignee lookup, not all-user admin reuse |
| Finance | Finance-enabled/money/finance/action/account/sensitive gates | Preserve independently; no broadening via CRM scope/capability changes |

## 3. Findings and required changes

### F-01 — analytical/client section capabilities are absent (blocking)

Retention, conversion and the monthly bundle returned HTTP200 for an authenticated,
non-global in-memory user with every existing action capability false. This is
consistent with login-only view decorators. A direct URL/API is not blocked just
because a future menu item is hidden.

Add independently configurable read/section capabilities and server guards. Wire
all related trend/dialog/legacy routes, not only the primary page URL. Preserve
existing authorized workflows through an explicit reviewed compatibility plan.

### F-02 — scope combination and payload conflate distinct concepts (blocking)

With an explicit site grant plus one studio elsewhere, the helper returned1 studio
where the accepted union would authorize3. Conversely, a studio-only profile with
zero explicit sites received one allowed_site in the UI payload (its parent).

Implement an explicit scope resolver: authorized studios = studios under explicit
site grants UNION explicit studios. Intersect requested filters; never trust query
parameters to grant access. Separate explicit_site_ids from displayed parent sites.
Define safe handling of unknown/unassigned rows; do not grant all site-wide unassigned
records to a studio-only user. Site-wide grants intentionally include future studios.

### F-03 — retention listing permits another studio parameter (blocking)

A user restricted to studioA requested studioB in the same site: the not-renewed
list returned37 studioB rows, including client contact fields in its response shape.

membership_status_queryset first uses filtered_by_site (no studio authorization),
then filters by the supplied studio parameter. New-non-member listing uses a similar
site-first approach. Fix object/query authorization BEFORE applying display filters,
including missing filters, forged filters and additional source-purchase joins.

### F-04 — search/core client metadata scope is broader than metric scope (blocking)

The search API returned an outside-studio client who had no metrics in allowed studioA.
Core ClientViewSet retrieve returned HTTP200 with email/phone keys for that client.
Its client scope is site-based, so knowing a client ID or name bypasses the directory's
stricter population filter. No names/contact values are stored in this audit.

Protect header search, generic client CRUD/read surfaces and profile/history identity
lookups consistently. Client identity has no direct studio FK; authorization needs
permitted association/evidence rather than site membership alone. Unknown-studio
clients require an explicit review policy, not a fallback to all site clients.

### F-05 — selected studio does not consistently scope totals/profiles (blocking)

For a user legitimately allowed the whole site, selecting one studio produced a
client-directory attendance total9 versus1 in that selected studio. This is within
the user's broader grant but violates a selected-studio interpretation of the table.
The code uses the studio selector for population association, then aggregates across
the broader authorized metrics. Existing profile code similarly ignores the studio
parameter for its summaries; an existing test explicitly expects all-studio results.

Do not mistake this for a proven outside-grant monetary leak. It is a selected-scope
semantic mismatch that matters for frontdesk context and scoped total spending.
Introduce explicit authorized scope vs selected scope, label summaries accordingly,
and update old behavior/tests only through approved scope/profile changes.

### F-06 — secondary aggregates and relationship evidence can escape scope (blocking)

occupation_payload's unresolved-attendance count starts from an unscoped queryset
and applies only optional site/studio parameters. A studioB-restricted probe without
those parameters returned253 unresolved visits while its allowed studio had0.
The main scheduled-capacity rows use a different scoped path; summaries can therefore
leak counts even when chart rows are constrained.

Membership history and not-renewed activity helper queries also use site/client
history across studios. Their list labels/counters can differ from studio-filtered
detail dialogs. Audit inferred studios, source_purchase, joins, primary-studio labels,
rankings, continuity and latest-activity anchors, not just the top-level queryset.
Any deliberately site-wide purchase-resolution evaluator needs a separate restricted
DTO respecting the accepted confirmation permission, not raw cross-studio details.

### F-07 — exports need explicit capability and consistent schema (blocking)

A user with no existing action capability obtained an HTTP200 research CSV attachment.
Clients CSV paginates the ordinary directory API in the browser; retention CSV builds
from table rows. Neither screen checks a separate client-export permission today.

Add an authorized export path with the same studio scope, filters, field/money masks
and client visibility. Gate research bulk output too; JSON bulk data is not exempt.
Hiding a CSV button does not secure a bulk endpoint. Export permission controls the
provided bulk feature; it cannot prevent copying data a user may legitimately read.

### F-08 — shared endpoints can bypass section separation (blocking)

Monthly summary bundles include revenue, retention and conversion payloads. Weekly
summary/trends/weekly report combine attendance, occupancy and conversion. Rankings
share the directory endpoint. Adding one broad guard without checking embedded
outputs can expose a section that has no corresponding grant.

Use explicit scoped services with caller-appropriate response schemas and
capabilities, or split read endpoints. Never trust a frontend-supplied page/context
name as proof of the permission that authorized data. Metrics already authorized
in a permitted client view need a clearly documented contract; a hidden screen is
not an anti-computation or anti-copy boundary.

### F-09 — capability plumbing assumes only operational vs finance (blocking)

Backend group/user models and serializer fields contain operational flags plus the
finance list. Frontend accessCapabilities uses capabilityNames.slice(6) to decide
which are finance flags. Appending CRM/dashboard flags naïvely could misclassify
and apply wrong editing/validation behavior. Admin role-name shortcuts can also
silently grant newly appended operational flags and global scope.

Introduce explicit named capability sets/catalogue, raw vs effective grants,
prerequisites, provenance and scope. Group/direct grants remain OR; revoking a
prerequisite must immediately remove effective contact/assignment eligibility even
if the raw grant remains inherited. Do not silently expand ordinary Admin/other
groups. Retain deliberate technical-superuser behavior and reviewed compatibility.

### F-10 — workflow APIs and action predicates do not exist yet (planned work)

There is no crm app, contact history, assignment eligibility endpoint or case/action
permission service yet. Existing all_users/UserViewSet are administration APIs,
not the eligible-contact-user selector required for CRM. Granting can_manage_users,
can_edit_data or can_upload_data to work around this would broaden access.

Implement case/action predicates and minimal assignee selectors in their later
approved CRM subphases. Keep own, unassigned, colleague-read, colleague-record,
colleague-schedule, assign/transfer, close/reopen and restricted-case controls
independent. History must retain studio attribution when case responsibility moves.

### F-11 — SQLite date-grouping compatibility issue (separate follow-up)

The attendance GET probe raised OperationalError from date_count_rows using
TruncDate on a DateField. A minimal local function check raised TypeError for a
date-only value while a timestamp value succeeded. This is not evidence of corrupt
snapshot rows or a production PostgreSQL failure; no production reproduction occurred.

Document and resolve in an explicitly approved compatibility/query step before
relying on daily attendance charts for SQLite acceptance. Do not silently repair
application logic during this read-only audit. Other endpoints/probes succeeded;
this does not invalidate the already verified database-copy fidelity.

### F-12 — account configuration and frontend affordances need hardening (required)

Existing audited/revision-checked permission saves are useful. No new CRM rules have
been added to them. Future forms need capability prerequisites/provenance and separate
explicit-site/selected-studio selection. The current UI caches permission state;
backend checks must remain authoritative after changes/revocations.

Also remove the existing loginForm console log that prints the submitted email and
password before using the new employee workflow. This was a source observation;
no real credential was submitted, collected or logged during this audit.

## 4. Protections to retain

- The directory request for a disallowed studio returned zero rows, because its
  metric population scope intersects that studio filter with allowed studios.
- Analytics profile for a client lacking any allowed-studio metrics returned404.
  Do not generalize this to the separate core client/search/history metadata paths.
- Sample no-money revenue API returned null amounts and empty monetary series.
  Existing money-aware raw serializers/mask helpers are useful, though not an
  exhaustive proof that every amount/nested payload is masked.
- Group/direct capability resolution, capability-source explanations, audit records,
  expected_revision conflicts and authenticated token handling are existing foundations.
- Finance has distinct account/company/sensitive/action controls. No finance change
  is required merely to create a new CRM flag or label a local environment.

## 5. Local probe summary

Results represent in-memory simulated users, never edits to production/local accounts.

| Probe | Observed result | Interpretation |
| --- | --- | --- |
| Studio-only profile, explicit sites empty | Payload exposes1 allowed_site parent | Explicit grant and navigation parent are indistinguishable there |
| Retention/conversion/monthly bundle, no action flags | HTTP200 | No section-level gate yet |
| Retention query parameter selects disallowed studio | HTTP200,37 outside-studio rows | Scope bypass reproduced locally |
| Search for an outside-studio client | HTTP200, client returned | Metadata scope broader than permitted studio association |
| Core client retrieve for that client | HTTP200, contact field keys present | Generic read path also needs protection |
| Analytics profile for that client | HTTP404 | Allowed-metric guard protects this path |
| Directory filtered to disallowed studio | HTTP200,0 rows | Correct intersection for metric population |
| No-money revenue query | Null amount, empty monetary series | Existing masks work for sampled fields |
| Research CSV without export action flags | HTTP200 attachment | Explicit bulk export control missing |
| Occupancy unresolved count for restricted studio with0 such visits | Returned253 | Aggregate is not authorized by main chart scope |
| Explicit whole-site plus selected studio elsewhere | Actual1 vs expected3 studios | Accepted union semantics not implemented |
| Selected-studio directory total with broader legitimate grants |9 visits vs selected studio1 | Selected-scope aggregation mismatch |
| Admin GROUP with raw flags false | Money/global-studio shortcut active | Legacy compatibility must be deliberate |
| Attendance payload / date cast | SQLite OperationalError / date-only TypeError | Separate compatibility limitation |

The19 probes include variants/positive controls summarized together above. Some
findings are static code observations rather than fully exercised dynamic cases.
No mutation-path safety is claimed from a read-only GET audit.

## 6. Ordered implementation checklist

### Phase1.2 — capability catalogue, models/forms and effective grants

- Explicit CRM/dashboard/profile/export/confirmation capability sets and identifiers;
  user/group migrations and serializers; eliminate positional frontend categorization.
- Effective prerequisites/provenance and inactive-user handling; no implicit contact
  eligibility from visibility, assignment or an ordinary role/group name.
- Agree a compatibility preview for existing users/grants before applying it.
  Preserve authorized old workflows without automatically giving CRM contact rights.
- Extend audited/revision-safe configuration forms; remove credential console logging.
- Validation: direct/inherited grants, prerequisite removal, group changes, admin vs
  superuser, default-deny new grants and no financial-capability contamination.

### Phase1.3 — strict scopes, query/object gates and lookup affordances

- Explicit-site/studio union, derived navigation parents and requested intersection.
- Wire backend guards to every inventory route/alias/dialog and client metadata path.
- Handle unassigned records and out-of-scope objects without broad parent-site fallback.
- Ensure scoped lookups, revoked access, empty scope and forged parameters cannot
  expand access. No reliance on frontend state or merely on an object PK.
- Preserve finance/account scopes; any changed shared access function requires the
  appropriate finance/access regressions before acceptance.

### Phase1.4 — shared services, scoped response contracts and surface wiring

- Extract classification functions without silently changing legacy analytical rules.
- Make profile/history/aggregate DTOs respect selected authorized scope, with explicit
  labels and monetary masking. Separate privileged cross-studio resolution from data.
- Split or safely shape bundled/ranking endpoints and implement protected export paths.
- Wire frontend routes/navigation/search/buttons to capabilities and clear prerequisites;
  backend remains authoritative, including direct/deep-link/API/export access.
- Approve and test the SQLite date-grouping compatibility fix alongside this query
  work or as a separate environment checkpoint; never assume production equivalence.
- Validate classification reconciliation, selected-vs-all counts, missing evidence,
  historical/new client contracts and existing financial behavior where affected.

### Later CRM phases

- Phase3: case/activity/audit schema and action/recipient predicates; SQL constraints,
  revision checks and atomic next-action transitions.
- Phases4–7: scoped creation, eligible assignment, boards/dialog/history/review queues.
- Phase8: role-independent end-to-end matrix, disposable PostgreSQL concurrency,
  real-user local/pilot acceptance, backup/release/recovery sequence.

These are implementation proposals for the approved plan, not authorization to start
them. In particular, no frontdesk rollout or new account grants until backend scope
and read contracts are complete. Read flags alone are not a safe rollout checkpoint.

## 7. Owner review and next gate

1. Review F-01–F-12 and positive controls. The demonstrated gaps are in local tests;
   there was no production access or real-user grant change in this subphase.
2. Confirm the priority/order: capability plumbing, strict scope enforcement, then
   shared/read contracts and frontend guards before frontdesk acceptance.
3. Note the SQLite compatibility follow-up and the need for explicit existing-user
   compatibility review; neither is silently fixed here.
4. Accept Phase1.1 or request additions. Commit audit documents only after acceptance.
5. After acceptance, propose Phase1.2's concrete capability matrix/migration/form
   scope and wait for start approval before implementation.

## 8. Acceptance record

Owner accepted Phase1.1 with “yes”. Record the audit and route inventory in their
feature-branch step commit. No fixes, grants or production operations are included.
Next present Phase1.2 scope, including existing-access compatibility, and await
explicit start approval. Acceptance of this audit does not authorize implementation
or modification of the separate finance working-tree changes.
