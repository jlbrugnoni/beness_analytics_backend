# Phase 1.3 — location scope and contact eligibility

Status: accepted by the owner after the local studio-scope preview worked.
Accepted work is being committed on `feature/client-follow-up` in both repositories. No push, deployment, production
write, database migration or automatic user/group grant changes in this subphase.

## Approved boundary

Owner explicitly approved the proposed scope after Phase1.2 acceptance/commits
(backend `5c8a1a0`, frontend `35ddf2e`): shared location rules, navigation vs record
scope, assignment eligibility and tests. Dashboard endpoint guards and complete
client response integration remain Phase1.4 work. This is narrower than the older
Phase1.1 audit's suggested allocation of all route guards to Phase1.3; those audit
items remain required and are not being dropped.

## Implemented behavior

- Explicit entire-site grants authorize all current/future studios of that site.
  Selected-studio grants authorize only those studios. Both grant sets combine by
  union, including grants in different sites. Redundant selections never narrow
  an explicit entire-site grant.
- Caller query filters remain in place. Requested site/studio filters intersect
  scope. The studio API now validates those optional filter IDs and applies them.
- A studio's parent site may appear in site navigation without becoming a whole-site
  grant. `scoped_site_navigation_for_user` is display-only; record queries use the
  strict `scoped_queryset_for_user` helper.
- A site-only or null-studio record requires explicit whole-site access. A selected
  studio's inferred parent never authorizes those records. The existing helper's
  `include_null_studio` argument remains compatible, but cannot broaden authority.
  Canonical studio/site pairs also constrain selected-studio record branches.
- Empty, anonymous and inactive users have no scope. Legacy global Admin and active
  technical superuser scope remain intact. New CRM contact authority still needs
  its explicit grants; ordinary Admin group membership does not confer it.
- Site read navigation can include parent containers. Site update/delete lookup
  requires actual whole-site authority; reading a parent is not permission to edit it.
- The permissions response now exposes `location_scope` (explicit site IDs, selected
  studio IDs, effective studio IDs, global status), `explicit_allowed_sites` and
  `effective_allowed_studios`. The old `allowed_sites` array remains a display-only
  compatibility field and must not be treated as whole-site authority.
- User editing clearly labels entire sites and individually selected studios, and
  previews their union without saving. EN/ES labels and explanations are included.
  Global Admin/superuser accounts show why selections do not narrow legacy scope.
  User information includes effective authorized studios.

## Shared contact eligibility

`core_data.contact_access` provides `is_eligible_contact_user`,
`require_eligible_contact_user` and `eligible_contact_users` for future CRM services.
A recipient must be an active persisted user, have effective contact permission
(including profile/case/interaction reading prerequisites), and access the studio.
Recipient state is re-read so a stale selector/user object cannot hide deactivation
or revoked grants. Whole-site grants naturally include future studios.

`GET /api/data/followup-assignees/?studio=<id>` is the initial protected lookup:

- Actor needs effective `can_assign_followup_cases` and access to that studio.
  The actor does not need contact permission.
- Missing/invalid studio is 400; inaccessible/nonexistent studio is 404; missing
  assignment permission is 403; anonymous request is 401.
- Returns only eligible users' IDs and first/last names. No email, profile data,
  notes, monetary amounts or unrelated studio users. Response is private/no-store.
- Lookup success grants no assignment rights by itself. Future case actions must
  separately check object/ownership/action permissions and revalidate recipient
  eligibility within their mutation transaction. There are no case mutations yet.

## Compatibility and remaining integration

The helper changes affect existing callers, not only future CRM views. Studio-level
records now use the accepted union. Site-only datasets fail closed for studio-only
users; some legacy client/aggregate views may therefore be empty until Phase1.4
adds studio-attributed response queries. Do not compensate by granting an entire
site merely to populate these views.

Finance company/bank-account authorization retains its separate existing rules.
No finance source files were modified by this subphase. Finance access regressions
passed. These tests are not a new authorization contract for financial accounts.

This is not a frontdesk rollout checkpoint. Full dashboard/API/alias guards,
client/search/history studio evidence, scoped aggregates, money masking, export
contracts and frontend navigation guards remain Phase1.4. The earlier SQLite
date-grouping limitation is also still outstanding. CRM case and lifecycle work
remain Phase3 onward.

## Verification

- 148 tests passed across current `core_data.test_*` modules, all analytics tests,
  and finance closure/workspace access regressions. Includes scope union, future
  studios, sibling isolation, null/site-only records, existing query intersections,
  direct API lookups, invalid/forged IDs, empty/inactive scope, legacy global access,
  recipient prerequisites, cross-group grants, revocation and stale deactivation.
- Full default test discovery also encounters the pre-existing `core_data/tests.py`
  import failure: it references removed models including `Center`. That obsolete
  file was not modified. The explicit current-module test run above passes.
- 11 frontend permission/scope preview tests passed. Changed-file lint passed with
  the existing user-info hook dependency warning. Isolated production build passed
  (46 pages), keeping the running local dev build intact.
- Read-only checks against all 8 users in `.local-crm/working.sqlite3` confirmed
  current studio unions and studio API results, with SQLite `query_only=ON`.
- Local backend restarted on port8041, frontend retained on3041. Login HTTP200;
  anonymous assignee lookup HTTP401. No production connection used.

## Owner acceptance — easy UI test, no account changes required

Open http://127.0.0.1:3041/datos/usuarios/add with the existing local admin login.
Use the Add user form as a preview; do not submit it. Leave groups empty so the
legacy Admin global override does not apply to the proposed account.

1. Under Entire sites, select Spain. Under Individually selected studios, select
   Piantini. The Studio scope preview should list all Spanish studios plus Piantini,
   without adding other Dominican studios.
2. Clear the Entire sites selection. Select only Estepona under individually selected
   studios, removing Piantini. The preview should show only Estepona, not its siblings.
3. Clear both location selections. The preview should say No studios authorized.
4. Optionally select the Admin group. The preview should explain its existing global
   scope rather than suggest that location selections restrict it. Remove that group
   afterwards or leave the form without saving.

The contact assignee lookup is API-tested; its case assignment interface comes later.
Owner acceptance: “it worked. lets continue”. Commit the accepted work, present
Phase1.4's concrete scope (including the outstanding guard inventory), and await
explicit start approval.
