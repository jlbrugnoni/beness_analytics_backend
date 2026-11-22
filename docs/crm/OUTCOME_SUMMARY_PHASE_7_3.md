# Phase 7.3 — completed-case outcome summary

Implemented locally on feature/client-follow-up and accepted by the owner after
successful manual testing. Recorded in local feature-branch commits.
No migration, new permission, workflow change, production write or push.

The Completed cases view replaces its outcome dropdown with a compact wrapping
summary bar above the table. All outcomes and the six existing closure outcomes
show their counts; selecting one filters the table and marks the selected button.
Zero-count categories remain visible/selectable, with an empty result and an
available All outcomes action. Existing URL outcome filtering and pagination reset
behavior are reused. All outcomes clears only the outcome selection.

Counts cover visible closed cases after ownership, studios, employee, client search
and inclusive studio-local closing dates. They deliberately ignore the selected
outcome and pagination, so selecting a category does not hide the others. The total
is the sum of the mutually exclusive closure outcomes. Employee choices come from
visible completed work under the other filters, independently of outcome selection.
Counts contain no notes, money, identities or hidden-studio information beyond the
already authorized listing. Active/reopened cases are excluded. No new fixtures or
case mutations were needed; the owner's prior reopening remains untouched.

Validation: all 13 completed-case tests pass on SQLite and isolated PostgreSQL;
all 95 frontend tests and changed-file lint pass. Dedicated regression tests verify
scope, dates/search/employee filters, zero categories, pagination independence,
selected-outcome independence and exclusion after reopening. Local HTTP tests
verified manager/frontdesk/multistudio counts without workflow writes; ten original
source/account tables retained their baseline rows. Browser checks confirmed
category selection, zero-result recovery, All outcomes and mobile width at 390px.

Private .local-crm/PHASE73_REVIEW_ES.txt contains the owner's short acceptance guide.
