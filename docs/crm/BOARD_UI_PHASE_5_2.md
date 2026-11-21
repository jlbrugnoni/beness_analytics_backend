# Phase 5.2 — daily Follow-ups workspace

Implemented locally and accepted by the owner on 2026-11-21 after successful
manual testing. Recorded in feature-branch commits. No push, production write,
schema migration or backend API change in this step.

## Interface

A Follow-ups navigation entry and `/follow-ups` route require effective
`can_view_followup_cases`, independently of Clients dashboard, contact and money
permissions. No role names imply access. The existing application shell still
validates current permissions when opening the page; API authorization remains
responsible for every read and mutation.

Ownership tabs sit above the filter bar: My cases by default, Unassigned, and All
cases only with colleague-case visibility. The bar contains authorized site/studio
choices, client name/Mindbody search, Refresh and Clear filters. A single assigned
studio is selected automatically and locked. There is no monthly selector.

Desktop shows four columns: Overdue, Today, Upcoming, Awaiting confirmation.
Cards display client, permitted opening reason, owner, studio and next contact or
internal review date. Optional contact times are displayed without changing column
placement. No phone/email, money, notes or contact-recording controls are added.

Needs review is a separate visible entry/count with explanatory text. Its cards
show the operational warning (do not contact, outreach paused, missing plan or
confirmation review due). Restricted work remains outside contact columns; due
confirmation review overlaps its confirmation column as specified in Phase 5.1.

Below 1200px, one column appears at a time with scrollable column tabs and counts.
This also covers tablets where four columns would become unreadable. The existing
mobile shell remains unchanged. There is no drag-and-drop.

Opening a card uses the existing case summary and permitted claim/reassignment
controls. Successful changes refresh the board/counts; assignment away closes the
summary if current case-read permission no longer allows it. The owning studio,
analysis filters and opening reason are not changed by browsing the board.

## Read behavior

Each visible column requests its own page of 12 cards. Page numbers are independent
and retained in the URL. Changing ownership, locations or search resets all pages.
If a case moves out of the last page after assignment, its queue returns to a valid
page instead of remaining empty. The active mobile column and Needs review selection
are also URL state; unrecognized or unauthorized query values are normalized.

Requests are abortable and responses are keyed to current actor/token, grants,
permissions, filters, column page and refresh generation. Old response data is hidden
when that context changes. Error/retry and empty states are explicit; one failed
column does not erase unrelated successfully loaded columns. Main-query counts
show unavailable on failure, rather than a permanent loading message or fabricated
zero. Counts across separate column reads may naturally change during concurrent work.

Refresh is explicit and also occurs when returning to a visible tab/window. A
minute-based local-day check refreshes at a studio date boundary while the page is
visible, using server-provided IANA zones rather than the browser's own calendar.
No recurring writes or background outreach is introduced. Normal refresh preserves
an open summary; changing filters/access invalidates its previous selection.

## Verification

- Frontend: 58 tests passed, including seven new scenarios for route independence,
  query normalization, studio revocation, per-column pagination/reset, strict API
  filter construction, multilingual coverage and timezone/date-boundary refresh.
- New page, board components and queue hook: lint clean. The shell's two existing
  effect dependency warnings predate this step; the shell edit only adds the gated
  navigation item/icon. Whitespace checks passed.
- Browser, manager QA: All view showed the scoped Phase 5.1 counts (1/4/1/2),
  Needs review showed its two expected cases, and a card opened its summary with
  permitted reassignment controls.
- Browser, self-claim QA: All was absent, one-studio selector locked, unassigned
  pagination showed Queue 13 on page 2. Claiming it updated the summary and moved
  the board back to page 1 (12 remaining unassigned). My cases then showed Queue 13.
- Mobile at 390x844: column switching and card display worked. Fixed a root-width
  issue caught by the screenshot check; main clientWidth and scrollWidth both 390.
  Temporary viewport override was reset. Private screenshots are in `.local-crm/`.
- Backend contract is unchanged from accepted Phase 5.1 (343 SQLite tests passed,
  eight PostgreSQL-only skips; 159 PostgreSQL tests passed). Those suites were not
  repeated for frontend-only changes.

## Local fixtures and owner review

Use the Phase 5.1 synthetic clients to review all queue types. URL:
`http://127.0.0.1:3041/follow-ups?site=2&studio=20&ownership=all&search=CRM+QA+5.1`.
The existing manager QA account can use All; self-claim QA defaults to My cases and
cannot select All. Existing multi-studio QA can test authorized location changes.
Private account details remain `.local-crm/PHASE42_TEST_ACCOUNTS.txt`.

Additional Phase 5.2 fixtures: 13 new labelled local clients/cases, 13 trial visits
and one trial option, installed only in the private working SQLite copy. Manifest
`phase52-demo.json` and installer `phase52_demo.py` remain outside both repositories.
The browser claimed only Queue 13; Queue 01–12 remain unassigned for owner review.
Search `CRM QA 5.2` to test claiming and paging. Imported clients, original accounts
and grants are not edited by the installer or browser checks.

Owner checks:

1. Manager: review All / CRM QA 5.1, column placement, counts and Needs review.
2. Self-claim: review My vs Unassigned, open a CRM QA 5.2 case, assign it to yourself,
   close the summary and confirm it appears under My cases.
3. Multi-studio account: select only permitted studios and check the card scope.
4. Narrow window/phone: switch column tabs, search and open/close a case summary.

Contact/history expansion and actual interaction recording remain Phase 5.3;
requiring the next action is Phase 5.4. This step adds no contact attempts.
