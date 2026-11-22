# Phase 6.4 — committed source changes and evidence freshness

Implemented locally and accepted by the owner after successful manual testing
on 2026-11-22. Recorded in feature-branch commits. No push or production write. One CRM migration was applied only to the private working SQLite copy,
after taking working-before-phase64.sqlite3. Finance work remains untouched.

## Simple interface

A quiet Data checked timestamp records when the displayed data was read; it does
not claim all Mindbody reports are complete or up to date. A small scoped check
runs every 30 seconds while visible, and on focus/visibility return. Dashboard
lists refresh automatically when no client workflow is open. Open cases show
New data available / Update data, rather than replacing a user's form silently.
Source-dependent new submissions pause until update; an already submitted
uncertain intent can still be acknowledged/retried using its original UUID.

Interaction notes, assignment choices/notes, closure outcome/explanation and review date/explanation survive
an explicit data refresh. The server rechecks authority, case revision and current
purchase qualification at submission. Purchase suggestions are recomputed from
current selected authorized records. Imported data never changes case ownership,
creates interactions, closes a case or reopens one automatically. Studio-day
rollover also changes the freshness token, so validity/attendance comparisons do
not remain frozen overnight.

Read-only monthly details pick up the fresh table row after refresh, or close if
that row no longer matches the filter; stale cached category details are not kept
as though they were the refreshed result. Money and historical-studio scope rules
are unchanged. The source endpoint exposes no filenames, client counts, raw
revisions, snapshots, financial fields or unauthorized studio IDs.

## Transactional source marker

SourceState has one row per studio (revision and changed_at). ORM source saves
and deletes identify affected studios; moves invalidate both old and new scopes.
Client edits invalidate studios where that client has facts. Shared price-option
edits invalidate studios where those options are used. Creating an option only
for a hidden studio does not publish a change to an unrelated selected studio. Uploads, report rollback,
membership rebuilding and attendance reconstruction/restoration batch markers
inside the same atomic transaction. Known bulk updates explicitly notify the
marker. Custom SQL/bulk mutation paths must call note_studios as well.

There is no lossy in-memory/on-commit queue: failed source changes roll back the
counter, and a marker failure aborts its enclosing upload so the same upload can
be retried. Other PostgreSQL connections see the revision only after commit.
Freshness tokens are HMACs of selected authorized studio IDs/revisions/local dates.
Reads are private/no-store and read-only. Case, board and monthly-view responses
include the token from the start of their read and flag a concurrent source change
instead of claiming a raced response is current.

Membership snapshots that disagree with visible qualifying coverage no longer
force an obsolete category in the CRM dataset. Current scoped purchase coverage
is used, with the existing evidence warnings retained; the historical snapshot is
not silently rewritten. Hidden-source-only uncertainty remains scoped and unknown.

## Closure evidence survives source removal

Purchase-backed closure now saves a nonmonetary historical proof (purchase/studio
IDs, service/dates, qualification signature and import-reference availability),
and copies it into the append-only closure audit. Reopening manually preserves
the prior proof in the reopening audit. No raw proof/signature is serialized to
client-facing DTOs. The closing purchase FK uses SET_NULL rather than PROTECT,
so a legitimate report rollback can remove a purchase without deleting CRM history.
SQL/model constraints permit an evidence-backed historical closure to remain closed
after that source row is removed. Older closures receive explicitly marked legacy
references; current source values are not represented as facts captured at closure.

Closed cases expose only available / changed / removed / legacy / outside_scope
states. Changes/removal require review but never reopen the case. Historical
purchase scope is checked before returning a review flag that could reveal hidden
activity. Current-case access alone does not disclose another studio's purchase.
The completed-case archive/manager listing remains Phase 7; the warning is already
available in an open closed-case dialog and its scoped API.

The existing rollback engine removes records introduced by a report but does not
restore every prior version of an updated record. This phase does not replace that
engine. If rollback leaves an updated purchase row but clears its latest import
reference, CRM treats it as requiring review, removes the purchase suggestion and
rejects using that unverified row for a new purchase-backed closure. An existing
closure is flagged while its outcome/history are retained. Reimported evidence can
be reviewed deliberately. Repeated/older partial uploads do not themselves erase
CRM work or create duplicate contacts.

Schema downgrade after source removals needs a backup/evidence-preservation review:
the old FK/explanation rules cannot represent all newly retained historical closures.
A production release/recovery sequence is reserved for Phase 8; no deployment is
part of this checkpoint.

## Validation

- Final SQLite regression: 445 tests, 435 pass and 10 PostgreSQL-only skips.
- Private PostgreSQL: 253 CRM tests pass, including commit/rollback visibility and
  existing case concurrency tests.
- Frontend: 90 tests pass; changed-file lint and both repository diff checks clean.
- Actual XLSX import/repeat/correction, older partial uploads, failed-marker retry,
  source movement, pricing changes, attendance restoration, true report rollback
  (both deleted and retained source rows), closed evidence retention and privacy.
- Browser: interaction/review/closure drafts retained across actual local source
  changes; explicit closure followed by a correction and source removal remains
  closed with a review warning. No contact interaction is invented.
- Private fixtures use nine labelled clients. Their rollback installer suppresses
  unrelated site-wide derived-metric rebuilding only; disposable automated test
  databases exercise full rollback automation.
- Private logs/screenshots/fixtures and Spanish review guide remain outside both
  repos in .local-crm. Original source records and original users/grants in ten
  baseline tables remain unchanged. See phase64-verification.json for live timings.
