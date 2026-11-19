# Phase 1.2 — permission foundation

Status: accepted by the owner after the local contact-prerequisite test worked.
Both repositories remain on
`feature/client-follow-up`. Accepted work is being committed locally. No push, merge, deployment or production
writes are included in this delivery.

## Behavior

Add 28 explicit, default-false client, dashboard and follow-up capability flags to
both user and group access profiles. Groups remain editable permission bundles.
Grants combine by OR, then prerequisites determine effective access. An unchecked
direct switch cannot deny a group grant. Incomplete grants may be saved, but remain
ineffective and are explained in the editor; prerequisites are never auto-granted.

The legacy Admin shortcut retains only its six existing operational capabilities
and existing global scope behavior. It receives no new CRM or dashboard flags by
name. Active technical superusers retain full access; inactive users have no
effective capabilities. Legacy finance flags and gates remain intact.

The permissions API and profile serializers expose effective capabilities, raw
combined grants, sources, blocked requirements, requirement definitions and active
state. The user editor previews direct grants plus selected groups immediately.
The group editor previews that group's grants and explains that user/other-group
grants may satisfy missing prerequisites. English and Spanish labels are included.
Permission categories are explicit; finance fields no longer depend on array position.
The login form no longer prints submitted credentials to the browser console.

## Capability matrix

“All” requirements must all be effective. If “Any” has entries, at least one must
be effective too. These are grant prerequisites, not substitutes for later object,
location, ownership, restriction, evidence and lifecycle checks.

| Capability | All requirements | Any requirement |
| --- | --- | --- |
| `can_view_client_dashboard` | — | — |
| `can_view_client_profiles` | — | — |
| `can_export_client_data` | `can_view_client_dashboard` | — |
| `can_view_monthly_dashboard` | — | — |
| `can_view_weekly_dashboard` | — | — |
| `can_view_attendance_dashboard` | — | — |
| `can_view_occupancy_dashboard` | — | — |
| `can_view_retention_dashboard` | — | — |
| `can_view_conversion_dashboard` | — | — |
| `can_view_revenue_dashboard` | `can_view_money` | — |
| `can_view_client_rankings` | — | — |
| `can_view_weekly_report` | — | — |
| `can_view_followup_cases` | `can_view_client_profiles` | — |
| `can_view_client_interactions` | `can_view_client_profiles` | — |
| `can_contact_clients` | `can_view_followup_cases`, `can_view_client_interactions` | — |
| `can_view_other_cases` | `can_view_followup_cases` | — |
| `can_record_other_case_interactions` | `can_contact_clients`, `can_view_other_cases` | — |
| `can_manage_other_case_activities` | `can_view_other_cases` | — |
| `can_create_followup_cases` | `can_view_client_dashboard`, `can_view_followup_cases` | — |
| `can_claim_followup_cases` | `can_contact_clients` | — |
| `can_assign_followup_cases` | `can_view_followup_cases` | — |
| `can_transfer_followup_cases` | `can_view_followup_cases` | — |
| `can_close_own_followup_cases` | `can_view_followup_cases` | — |
| `can_close_other_followup_cases` | `can_view_followup_cases` | — |
| `can_reopen_followup_cases` | `can_view_followup_cases` | — |
| `can_close_do_not_contact_cases` | `can_view_followup_cases` | `can_close_own_followup_cases`, `can_close_other_followup_cases` |
| `can_remove_do_not_contact` | `can_view_client_profiles` | — |
| `can_view_cross_studio_confirmation` | `can_view_followup_cases` | — |

Case reading and interaction reading each require profile reading. Interaction
history remains independent of the case-board permission. Contact requires both.
Assignment, transfer, coordination, closure and reopening do not imply contact
eligibility. Closing a restricted case additionally needs the applicable ordinary
own/other closure permission; the per-case distinction will be enforced later.
Cross-studio confirmation does not imply transaction detail or money access.
Exports will require the relevant readable data and identical scope/masking when
implemented; the initial export prerequisite is Clients dashboard access.

## Migration and compatibility

`core_data.0023_crm_permission_foundation` is additive, changes only the two access
profile schemas, and defaults every new field to false. It contains no grant data
migration. It was applied only to `.local-crm/working.sqlite3`, after a private
SQLite backup. The immutable production snapshot remains untouched. Unrelated
finance working-tree changes were preserved.

`manage.py preview_crm_access_compatibility` is a read-only review command. It lists
user IDs, location-grant counts, existing configured feature grants and proposed
legacy dashboard/profile continuity grants. It omits emails/names, proposes no
contact grants, and has no apply option. Its dashboard proposals reflect formerly
reachable authenticated endpoints, not evidence of a business need. Review each
person and allowed studio before the future guard rollout; no automatic grants.
The eight-user local preview is stored privately outside Git. It applied zero
changes; all 8 user and 8 group profiles have zero configured new grants.

## Deliberately deferred

Studio/entire-site union and inferred-parent handling, scope-filtered assignment
eligibility, dashboard/API/export guards, frontend navigation guards, client/case
screens and CRM lifecycle are later subphases. Existing analytical dashboard
behavior remains available as before. Toggling these new view flags is not yet a
security acceptance test of those routes. Do not onboard frontdesk users yet.

## Verification

- 29 Django tests passed: new capability/API/serializer/revocation/audit-revision
  tests plus existing finance closure and workspace access regressions.
- 7 frontend permission-preview tests passed, including selected-group changes,
  inherited grants, blocked contact, inactive superuser and restricted closure.
- Backend/frontend catalogs matched; 150 deterministic grant combinations produced
  matching effective permissions and missing-prerequisite messages.
- Core migration drift check passed. Changed-file lint passed with only existing
  generic-form hook/image warnings. Isolated production build passed (46 pages).
- The read-only compatibility command was checked for absence of write queries.
- Existing local profile values, legacy grants and revisions match the private
  pre-migration backup. Local login returned HTTP 200; anonymous permissions
  returned HTTP 401 after the backend restart.

## Owner test steps — local only

Use http://127.0.0.1:3041/loginPage and the existing local login. Keep normal admin
access intact; create a temporary test group/user or use a disposable local account.

1. Settings → group permissions: check the five categories (operations, finance,
   clients, dashboards, follow-up) and EN/ES labels.
2. Enable Contact clients alone. Its preview must say it is granted but unavailable,
   with missing case and interaction reading permissions. Save/reload to verify.
3. Enable View client profiles, View follow-up cases and View client interactions.
   Contact should become effective. Removing any prerequisite blocks it again.
4. Give a test user that group. In the user editor, leave the direct contact switch
   off: the preview should still identify the inherited contact grant. Remove the
   group selection temporarily: the preview should update before saving.
5. Split prerequisites across two groups or direct user grants. Combined grants
   should satisfy contact. Save/reload and inspect the user information page.
6. Grant Assign/reassign cases without Contact clients, with profile/case reading.
   Assignment should be effective while contact stays off. This validates the
   permission editor only; case assignment UI does not exist yet.
7. Test Close do-not-contact cases with neither ordinary closure permission: blocked.
   Add Close own cases or Close colleagues’ or unassigned cases: effective.
8. Confirm the existing Admin group has no new flags automatically enabled and
   existing dashboards/finance still load normally. A technical superuser continues
   to have effective permissions even with direct switches off.

Owner acceptance: “it worked. continue”. Record the accepted subphase in both
feature branches. Present Phase 1.3's exact scope and wait for its start approval.
