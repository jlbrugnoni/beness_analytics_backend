# Phase 6.2 — evidence-supported manual closure review

Implemented locally and accepted by the owner after successful manual testing.
Recorded in feature-branch commits. No push, deployment or production writes.
No schema migration. Unrelated finance work remains untouched.

## Behavior

Client situation contains a bilingual purchase-evidence panel before the opening
comparison. Supported evidence offers Review closure only to a user who currently
has closure authority. Clicking it expands the existing closure form and selects
Purchased / renewed and the visible imported purchase. It performs no write.
Only the existing explicit Close case submit changes the lifecycle; it rechecks
permissions, revision and purchase qualification using the existing service.
Readers can see scoped evidence without acquiring contact or closure authority.
Pending uncertain contact/closure saves block the new review action. Revision and
candidate changes invalidate a prefill. Closing alone records no contact attempt.

The panel uses the immutable original reason, not a monthly-category change:

- Trial: a positive paid non-trial purchase on/after the captured attended-trial date.
- Membership: a different tracked membership extending the captured expiry, with
  at least 15 coverage days. Extra classes do not establish renewal.
- Non-member: qualifying purchase after the opening-month boundary and, when an
  opening purchase exists, strictly after its date. Original/same-date records do
  not establish later evidence from a date-only reference.
- Other objectives and incomplete legacy references require manual review.

Expired or future-starting coverage, invalid dates and conflicting negative
records require review rather than a confident suggestion. Restrictions suppress
purchase-resolution suggestions and remain subject to the existing restricted
closure permission. No restriction is automatically removed. Ordinary manual
closure policy and outcomes remain unchanged; an expired purchase can still be
reviewed deliberately under that policy. Invalid saved dates now produce a
validation error rather than a server error.

## Scope and limits

Purchase reads require selected authorized studios plus consistent client, option,
studio and case site. Original-studio visibility is required to make a suggestion.
Cross-studio confirmation authority does not broaden this read preview. Amounts
are omitted unless money permission is present. No raw snapshots/audit data leak.
A single bounded query fetches 101 records; the newest 100 are examined. If none
qualify and history was truncated, the panel asks for older-history review.
Conflicting-record detection is conservative, based on a negative record for the
same price option at or after the candidate date; it is not an accounting refund
reconciliation. Imported evidence can be incomplete; Mindbody review remains part
of the business workflow. Imports never auto-close cases in this subphase.

## Validation

- SQLite: 405 tests, 397 passed, eight PostgreSQL-only concurrency tests skipped.
- Private PostgreSQL: 213 CRM tests passed, including concurrency tests.
- Frontend: 83 tests passed; changed-component lint clean.
- CRM migration dry-run: no changes. Both repository diff checks clean.
- Real localhost API: eight scenarios, closure-capable owner and reader; no read
  workflow writes, amounts masked, maximum observed response 0.101 seconds.
- Original imported rows and original users/grants in ten baseline tables unchanged.
- Browser: explicit closure only after prefill; extra-class and expired-renewal
  guidance; reader without action; mobile dialog width 390 with no overflow.
- Browser case 67 closed as Purchased / renewed with no completed interactions;
  seven other labelled Phase 6.2 cases left open for owner review.

Private fixtures, credentials, screenshots, logs and detailed owner instructions
remain outside both repos under `.local-crm/`. Owner checklist: PHASE62_REVIEW.txt.
Phase 6.3 and 6.4 remain separate acceptance/start gates.
