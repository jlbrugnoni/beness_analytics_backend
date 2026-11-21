# Clients dashboard case summaries — Phase 4.1

Status: accepted by the owner on 2026-11-21 after reviewing the local dashboard and read-only case summaries. Local checkpoint commits authorized; no push, deployment or production write.

## Delivered

The monthly Clients dashboard now has a Current follow-up column immediately after the client identity, and the same information on mobile cards and the client Details dialog. It shows permitted case status, owner/unassigned label, next contact or internal review date, and Open case. Case state is current and independent of the selected analysis month.

Open case displays a read-only dialog with status, responsible studio, owner, next contact/review date and authorized opening reason/reference month. It contains no editing/contact/assignment controls. Opening it from client Details temporarily replaces that dialog; closing returns to Details. Every opening fetches current server data rather than flashing a cached summary. Filter/user/scope/capability changes invalidate pending data and dialogs; requests are abortable. Mobile uses a full-screen summary with no horizontal overflow.

Users without case-read permission have no case column or Open case controls. Create follow-up appears disabled only for permitted creators when no active case/restriction blocks creation. Its tooltip explains that creation is not available yet; the functional dialog/write endpoint belongs to Phase 4.2. No public mutation endpoints are introduced here.

Do-not-contact existence remains visible to legitimate client readers, independently of case access, on dashboard indicators, Details and the full profile. It does not reveal private opt-out notes or their originating studio.

## Server read contract

- `GET /api/data/analytics/clients/monthly-overview/` adds `follow_up` to each current-page row, after classification/filtering/pagination. The pure monthly builder and its use by creation/profile classification remain unchanged.
- `follow_up.availability`: `visible`, `restricted`, `none`, or `not_permitted`. `case` is an explicit DTO only when visible. The site-wide `restriction_active` boolean is independent. `creation_allowed` expresses permission/no-active-case/no-restriction eligibility; `creation_enabled` remains false in this read-only subphase. Phase 4.2 must also apply reference-month/studio checks when presenting/performing actual creation, as the existing service already does.
- `restricted` reveals only that an active case exists for this already-authorized client/site, so a duplicate cannot be offered. It never reveals the hidden case ID, studio, status, owner, dates, reason or notes. Users without case-read access receive `not_permitted` without an active-case existence indicator.
- Visible cases intersect current studio grants, selected site/studio filters and own/unassigned/colleague visibility. Selecting Studio A does not expose a case at Studio B, even if the viewer can otherwise access both. All-studio selection exposes only the permitted union.
- `GET /api/crm/cases/<id>/` requires active authentication and effective case-read permission (independent of dashboard/contact grants), validates requested scope and returns 404 for an inaccessible case. Only GET/OPTIONS are supported. Closed cases can be read through an existing permitted identity and return their lifecycle outcome, without exposing free-form closure notes.
- Opening context is displayed only if its original studio is both authorized and within the selected scope. After transfer, origin context can remain hidden while current responsible-studio work remains visible. Missing/malformed origin attribution fails closed. Raw snapshots, opening/contact/report/closure notes, audit history, purchase references, amounts and user contact details are never serialized in the case DTO.
- Planned contacts must match current case studio/owner before their dates are serialized. Awaiting/restricted states show internal review dates, never cancelled outbound dates.
- Case detail and monthly overview use `Cache-Control: private, no-store`. Summaries are bulk/page-bounded; query counts do not grow per client. Read endpoints never invoke workflow mutations.
- The profile adds only `contact_restriction_active`, checked after existing legitimate client scope. It grants no new access to cases or private interaction history.

## Validation

- 302 backend regression checks completed: 294 passed; the eight already-tested PostgreSQL-only concurrency checks are explicitly skipped on SQLite. This step changes read DTOs/UI, not workflow locking; no additional PostgreSQL claim is made.
- 40 frontend checks pass, including case-read visibility, explicit hidden-state handling, scope-only case queries, local date/time display and English/Spanish key coverage.
- Changed UI files pass Next lint. Final isolated production build passes (47 pages) without replacing the running dev output. Django system checks, Python compilation and whitespace checks pass. No migration/dependency installation required.
- New backend read tests cover own/unassigned/colleague visibility, hidden case existence without detail leakage, selected-studio boundaries, transferred opening-context masking, independent dashboard/profile/case/contact permissions, opt-out-only visibility, current state across analysis months, read-only methods, revoked scope, closed episodes, internal review dates, whitelisting and bounded/read-only queries.
- Live local browser: manager sees five permitted Open case actions; frontdesk sees four. Colleague/other-studio rows show the same generic notice with no owner/date. Case dialog shows the date-only/10:30 plan correctly, Details → case → Details navigation works, restriction/review warnings are visible, and a dashboard/profile-only account has no case column/Open case button but sees the do-not-contact warning in Details/profile. No browser console errors observed.
- 390px check: mobile cards rather than table, page/dialog scroll width exactly 390px; viewport reset afterwards. Private screenshot: `.local-crm/phase41-case-summary.jpg`.

## Persistent local review fixtures

Unlike the prior rollback-only backend walkthroughs, this UI step needs records to remain visible for owner review. Explicitly synthetic local fixtures were installed in `.local-crm/working.sqlite3`:

- Seven clients named `CRM QA 4.1 — ...`, using nonproduction `CRM-QA41-*` identifiers and no customer contact details.
- Six active cases: Own, Unassigned, Colleague, Other studio, Awaiting confirmation and Do not contact. A seventh client has No case.
- Eight synthetic attendance rows (the other-studio scenario has evidence in A and B), one trial option and four synthetic users. No service purchases/general sales are added.
- Two login accounts: `crm-qa-followup@local.invalid` (own + unassigned) and `crm-qa-followup-manager@local.invalid` (all permitted Estepona cases). Both are Estepona-only. Setup/colleague accounts have unusable passwords. Credentials are private at `.local-crm/PHASE41_TEST_ACCOUNTS.txt`; fixture IDs at `.local-crm/phase41-demo.json`. No passwords/data/manifests/screenshots are committed.
- Fixture cases were created deliberately through the tested services, never generated from imported clients. Original eight snapshot users/identities/capabilities/location grants compare unchanged; imported clients, attendance, pricing options, purchases and general sales compare unchanged when the explicitly labelled fixture rows are excluded. Private evidence: `.local-crm/phase41-local-verification.json`.

Fixtures remain available for review and will affect local aggregate counts while installed. Do not clean them by deleting real CRM history or restoring the entire working database over unrelated local work; any fixture cleanup must target only the verified manifest's synthetic identities. They are not a production seed feature. The normal source branch still contains no automatic case generator.

## Owner review

Open the local app with the new private QA accounts, select October 2026 / Estepona and search `CRM QA 4.1`.

1. Manager account: open Own, Unassigned, Colleague, Awaiting confirmation and Do not contact; the Other studio case must remain generic.
2. Frontdesk account: own/unassigned cases open; colleague/other-studio cases stay generic. No creation grant is implied.
3. Open client Details, then Open case and close it to return. Check next-contact time, review dates, opening reason/month and mobile layout.
4. The existing dashboard/profile-only QA account must show no case controls while retaining the do-not-contact warning.
5. The manager's No case row shows disabled Create follow-up. Creation is intentionally reserved for Phase 4.2.

Wait for owner acceptance before committing Phase 4.1. Phase 4.2's guarded creation dialog/endpoints require separate explicit start approval. Later transfer integration must preserve historical-studio privacy and handle a destination studio with no imported client evidence; this step does not broaden profile/import scope implicitly.

## Acceptance checkpoint

Owner confirmed: “perfect, it worked. let's finish phase 4.1 and discuss what we will do in phase 4.2.” Record the accepted backend read contract and frontend checkpoint locally. Validation: 302 backend checks (294 passed, eight PostgreSQL-only tests skipped), 40 frontend checks, lint and isolated production build passed. Labelled local QA fixtures remain available for the next review step; they are not committed. Phase 4.2 remains discussion only until explicit start approval. Unrelated finance changes remain excluded.
