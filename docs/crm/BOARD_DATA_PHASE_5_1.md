# Phase 5.1 — scoped operational board data

Implemented locally and accepted by the owner on 2026-11-21 after reviewing the
queue results. Recorded in a feature-branch commit. Backend only: the visual board
is Phase 5.2. No push, production write or schema migration.

## Read contract

GET `/api/crm/board/` requires effective `can_view_followup_cases`, independently
of dashboard, money and contact permissions. Current studio grants and own/colleague
case visibility apply before results, counts, pagination and metadata are computed.
There is no implied entire-site access from a studio grant.

Filters:

- `ownership=mine` (default), `unassigned`, or `all`. All requires effective
  `can_view_other_cases`; requesting it without permission returns 403.
- `column=today` (default), `overdue`, `upcoming`, `awaiting_confirmation`, or
  `needs_review`.
- Optional `site`, `studio` and trimmed `search` (client name or Mindbody ID,
  at most 200 characters).
- `page` (1–1,000,000), `page_size` (1–100, default 25).

Unknown and repeated filters are rejected. In particular, analytics `month` is not
a board filter: current operational work does not disappear with an analysis period.
Inaccessible locations return 404; invalid filters return 400. No studio grants
produce an empty board, never a global fallback. Responses are private/no-store.

The response includes current computed_at, normalized filters, permitted ownership
options, authorized selected studio local dates/timezones, active_total, four column
counts, review counts, selected column count, pagination and whitelisted card DTOs.
Each request pages one column independently; counts reflect the same ownership,
location and search filters. Counts and cards are ordinary bounded database reads,
not a long locking transaction; a concurrent edit can require the UI to refresh.

## Date and lifecycle rules

Use one captured instant and each responsible studio's IANA timezone. The existing
explicit ES/DO mapping is shared with scheduling via studio_timezone; local_date
retains its previous behavior. Unsupported site timezones require configuration,
rather than silently using the server timezone.

- Earlier planned local dates are Overdue; equal dates are Today; later dates are
  Upcoming. Passing an optional scheduled time does not move a card out of Today.
- Planned activities must match the case's responsible studio/site and owner. A
  missing or mismatched plan goes to Needs review, not a false Upcoming queue.
- Awaiting confirmation stays in that column regardless of its review date. Reviews
  dated today or earlier also appear in Needs review, as internal review work.
- Restricted-review cases and cases with a live site-wide do-not-contact flag appear
  only in Needs review. Restrictions win even if lifecycle data is inconsistent.
- Removing the flag alone does not resume a restricted-review case.
- Closed cases are excluded from all active queues, without deleting history.

Four Kanban columns remain unchanged. Needs review is a separate filter/entry;
it is not a fifth contact column. Its count combines paused work, missing plans and
confirmation reviews due today or earlier. Due confirmations overlap the confirmation
column, so review counts must not be added to the four-column counts as a distinct
total. active_total is the authoritative distinct active-case count for the filters.

Cards add queue metadata: column, contact_paused, needs_review, review_reason,
next_action_date and timing (overdue/today/upcoming/unscheduled). For confirmation
and paused review states the next action is an internal review, not outbound contact.
Ordering is oldest next-action date, optional planned time (null last), client name,
then case ID for deterministic pagination. No write, reschedule, closure or automatic
repair is performed by board reads.

## Privacy and performance

Reuse the explicit case summary DTO: no raw snapshots, opening notes, interaction
notes, restriction explanations, purchase evidence, phone/email or money. Opening
reason/month remain masked when their origin studio is outside selected authorized
scope, including transferred cases. Review details reveal only operational flags.
The board does not offer mutation permissions or fabricate eligibility from a role.

Date classification, restrictions, counts and ownership filtering happen in SQL.
Only the requested page (maximum 100 cards) is materialized. Planned activities are
loaded in bulk; tests assert query count does not grow with the number of returned
cards. Reads do not perform analytics source scans for each client.

## Verification

- 21 new board scenarios passed: timezone boundaries and Spain DST, optional times,
  ownership/defaults, whole-site/studio union, scoped counts/search/pagination,
  independent read permission, revoked access, review/restriction precedence,
  missing/mismatched plans, closed cases, transferred context and no-write reads.
- SQLite regression: 351 tests; 343 passed and eight PostgreSQL-only skips.
- Private PostgreSQL CRM suite: 159 passed, including workflow races. Private cluster
  stopped after verification.
- Live authenticated HTTP reads on the isolated SQLite working copy: expected five
  views/counts, no-store responses, no case/activity/audit/receipt/restriction writes.
  Maximum response time across those five checks was 0.046 seconds. This is a local
  smoke measurement on the current case volume, not a production load benchmark.
- No CRM migration changes; diff whitespace checks passed. No frontend code changed.

## Owner review

The readable local result is `.local-crm/PHASE51_REVIEW.txt`, generated by live API
reads. It describes ten labelled synthetic cases searched as `CRM QA 5.1`, created
only in the private working SQLite copy. Manifest: `phase51-demo.json`; installer:
`phase51_demo.py`; verifier: `verify_phase51_live.py`, all outside both repositories.
Original clients, imports, users and grants are not changed by the fixtures.

At the verification instant, Estepona / All / CRM QA 5.1 has nine active cases:
Overdue 1, Today 4, Upcoming 1, Awaiting confirmation 2, Needs review 2 (one paused,
one overdue confirmation, with the overlap described above). One additional case
belongs to studio 21 and is excluded by the Estepona filter. Time will naturally
move the date-based categories on later local days.

Review the report's relative-date rules, especially date-only Today, the paused case
outside contact columns, and due confirmation remaining an internal review. Existing
Clients monthly details and case summaries can also open these labelled fixtures.
The visual board and ownership controls will be introduced in Phase 5.2 after this
step is accepted; no new navigation entry is expected yet.
