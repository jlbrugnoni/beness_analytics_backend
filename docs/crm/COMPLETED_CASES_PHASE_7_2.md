# Phase 7.2 — completed cases and deliberate reopening

Implemented locally on feature/client-follow-up and accepted by the owner after
successful manual testing. Recorded in local feature-branch commits.
No schema migration, production writes or push in this delivery.

## Everyday interface

Follow-ups now has Active cases / Completed cases tabs. The latter uses a paginated
simple table with client/Mindbody ID, responsible studio, assigned employee, closure
outcome, closing date and closing actor. Existing My cases / Unassigned / authorized
All cases tabs remain. Studio, employee, client search, outcome and inclusive closing
date filters apply before pagination. Closing dates are interpreted/displayed in each
responsible studio timezone. Employee choices describe visible completed work,
including inactive former owners; they never grant assignment eligibility.

Opening a row reuses the existing two-tab dialog. It shows the closure outcome,
actor/time and explanation, current situation, scoped closure evidence review and
permitted purchase/attendance/contact/administrative histories. Closure explanations
require can_view_client_interactions, independently of case-read permission. The
list does not expose free-form notes, evidence JSON or financial amounts. Existing
money, interaction and studio boundaries remain authoritative.

## Reopening

The independent can_reopen_followup_cases capability exposes a short form with
required explanation/contact date, optional time and an optional assignment choice
for authorized assigners. Keeping an existing eligible owner needs no assignment
permission. An ineligible former owner cannot be silently kept: an authorized actor
must explicitly choose an eligible recipient or unassigned. Existing service rules
also permit independently authorized self-claim; the UI uses the simpler assignment
choices already agreed for this phase.

The existing transactional service locks/revises the case, checks site-wide contact
restrictions and other active cases for the client/site, creates exactly one new
contact plan, and appends the reopening reason/actor/time. Prior interactions and
closure audit history remain. A different follow-up episode uses a new case.
No import or evidence correction reopens cases automatically.

The scoped POST and receipt GET endpoints use actor-specific UUID receipts and
original-payload fingerprints. Identical retries acknowledge one action; changed
payload/stale revision fails safely. Acknowledgements can recover an authorized
assignment away without exposing a now-hidden case. Current scope and reopening
permission remain required. The form stores the original uncertain intent in session
storage, freezes its input and retries/reconciles that intent after reopening the
dialog, including if the case is already active. Definitive validation/revision
failures require a refresh; uncertain or storage-busy responses retain the request.
Drafts remain available when refreshing source evidence; pending actions block
source refresh. Source freshness and ordinary focus refresh update the list.

## Local validation and owner review

Validation passed: 461 backend tests (10 PostgreSQL-only skips on SQLite), all
269 CRM tests on isolated PostgreSQL, all 95 frontend Node tests, changed-file lint
and both repository whitespace checks. Local HTTP reads verified two Phase 7.2
profiles; the baseline comparison confirmed ten original source/account tables
unchanged. No schema changes were required.

Dedicated coverage includes ownership/location isolation, date boundaries in studio
time, strict filter validation, pagination, inactive owners, note visibility, required
reopening fields, revision conflicts, repeated requests, denied assignment changes,
assignment-away acknowledgements, permission revocation, duplicate active cases,
do-not-contact restrictions and read-only history access.

Browser testing completed the reopen/reclose cycle on a synthetic case and verified
retained contact/administrative history, blocked cases, inactive-owner choices,
outcome filtering, frontdesk read-only closure access and mobile page width at 390px.
The synthetic demo was deliberately closed again so the owner can repeat reopening.

Private .local-crm/PHASE72_REVIEW_ES.txt provides accounts, links, exact fixture
counts and acceptance steps. Fixtures are separate from production; the immutable
production copy and its original source/account rows remain unchanged. Finance
worktree changes are unrelated and excluded from this phase.
