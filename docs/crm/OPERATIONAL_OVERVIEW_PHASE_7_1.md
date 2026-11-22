# Phase 7.1 — compact operational overview

Implemented locally on feature/client-follow-up and accepted by the owner after
successful manual testing. Recorded in local feature-branch commits.
No migration, production change, push or new permissions in this step.

## Interface and scope

The existing Follow-ups page now shows four compact counts: overdue contacts,
contacts today, needs review and unassigned. Counts follow current ownership,
studio, client search and employee filters, independently of queue pagination.
They are overlapping indicators, not categories to add together. In My cases,
unassigned is consequently zero. Existing responsible-studio local-day rules apply.
Desktop retains the existing board; mobile uses a two-by-two summary and existing
column tabs. No additional dashboard or operational status has been introduced.

Responsible employee appears only in All cases, which requires existing
can_view_other_cases. Choices come from owners of visible active cases within the
selected studios and client search. Inactive former owners remain filterable and
are labeled inactive; filtering never makes them eligible for assignment. Unused
accounts and hidden-studio owners are not listed. Unknown positive employee IDs
return an empty scoped result, without disclosing account existence. Invalid IDs
return 400; unauthorized All cases requests return 403.

Changing location, ownership or client search clears the employee filter. Changing
employee resets queue pagination and selected-case state. Existing assignment,
contact and history permissions remain authoritative. This is a read-only summary:
viewing or filtering creates no activity or audit entries. Completed cases remain
excluded; their dedicated history belongs to Phase 7.2.

## Verification

- Backend regression suite: 450 tests, including 10 PostgreSQL-only skips on SQLite.
- Isolated PostgreSQL CRM suite: all 258 tests passed.
- Frontend Node suite: all 91 tests passed; changed page lint passed.
- Board query-budget test retained and passing.
- Local HTTP verification with manager, own-case and multistudio accounts confirmed
  counts, scope and no workflow writes. Ten original source/account tables retained
  their baseline rows unchanged.
- Browser checks confirmed employee counts/cards, inactive-owner filtering, scoped
  frontdesk controls, and mobile layout at 390px without horizontal page overflow.

Private fixtures and the Spanish acceptance checklist live outside both repositories
in .local-crm. Synthetic fixture dates are based on the responsible studio day of
2026-11-22; overdue/today counts naturally change as the studio day advances.
