# Phase 2.1 — read-only monthly Clients dataset

Status: accepted by the owner on 2026-11-21 after reviewing the dataset results.
Accepted work is being committed on `feature/client-follow-up`; this subphase changes
only the backend and its docs. No push, merge, deployment, production access/write,
schema migration, rebuild, user/group grant change or automatic case operation is included.

Owner explicitly approved Phase2.1 after Phase1.4 acceptance/commits (backend
`ca69555`, frontend `09da46f`). The new interface remains Phase2.2.

## Endpoint and access contract

`GET /api/data/analytics/clients/monthly-overview/?month=2026-10`

Requires effective `can_view_client_dashboard`, authentication and the existing
requested-location validation. Money additionally requires `can_view_money`.
GET only; POST is405. Missing view permission is403; invalid filters are400;
inaccessible requested locations are404. Response is private/no-store and contains
the Phase1.4 scope contract. No new permission grants are applied to existing users.

The service reads raw scoped attendance, service purchases, sales and permitted
membership snapshots in bulk. It does not require a client-metric rebuild. A
studio-only reader needs actual in-scope client evidence; an inferred parent site
never authorizes all that site's clients. Entire-site grants and selected studios
combine as accepted. Foreign-site client/studio mismatches are excluded from the
new dataset. Null-studio source records still require whole-site authority.

Population is one row per authorized site/client, including historical/no-monthly-
activity clients so they remain searchable. The same client at multiple permitted
studios is deduplicated. Unlike the legacy directory's selected-month population,
this new dataset includes the complete authorized collection; a larger total does
not mean additional studio access. `studio_ids`, current/previous studio IDs and
names describe permitted monthly evidence; navigation options list authorized
containers/studios without expanding record access.

## Classification and independent indicators

Primary categories partition the unique client population:

1. Member categories: Retained member / New member / Reactivated member / Not renewed.
2. Retained / New / Abandoned / Returning-or-other non-member.
3. Trial, if an attended trial has no higher primary category.
4. Other: historical/no monthly activity or insufficient evidence.

All four membership categories take display precedence, including Not renewed.
Independent non-member and trial facts remain filterable; a lapsed member can be
Not renewed AND have retained non-member activity without duplicate rows. This
presentation order is not automatic case creation or an immutable case reason.

Existing permitted monthly snapshot labels remain identifiable as `monthly_snapshot`.
When no snapshot exists but authorized purchases establish current/previous covered
membership, use the accepted 15-day rule and existing transition classifier, visibly
marked `scoped_purchase_coverage`, with a missing-snapshot/provisional warning.
This fallback describes imported evidence within the selected authorized scope; it
is not a claim that the person was never a member elsewhere. Entire-site/multi-studio
views preserve site-level continuity. A studio move is not automatically a new
site-level client. Snapshot disagreements are exposed with both recorded and scoped
coverage values and a refresh/review warning; this read endpoint never rewrites them.

Overlapping intervals are unioned, not added. An absent expiry caps tracked coverage
at activation month's end, preserving the old membership rule. Short tracked
coverage is visible without calling the person a monthly member or never-member.
Upcoming tracked purchases are visible even when they cover zero days of M.
Conflicting trial/retention flags and inconsistent snapshot sources are flagged;
invalid snapshot evidence does not silently establish a membership classification.

New non-member purchase evidence uses the first known positive non-trial service
purchase date in scope. Positive means quantity>0 OR (quantity=0 AND amount>0).
Corrections/nonpositive rows do not establish first purchase. A tracked purchase on
the same first date blocks this new-non-member indicator. The indicator remains
visible when a member category wins or consecutive activity gives a retained label.
It is a first imported qualifying-sale fact, not proof of a first-ever relationship.

Non-member activity in X is an eligible non-trial/non-tracking purchase OR an active,
actually attended visit with a known non-trial/non-tracking pricing option. No-shows,
late cancellations, removed visits and unknown pricing do not establish this activity.
Attendance revenue may be zero/null; that does not prove nonpayment.

| Previous P | Selected M | Non-member continuity |
| --- | --- | --- |
| Yes | Yes | Retained non-member |
| Yes | No | Abandoned non-member, provisional recorded absence |
| No | Yes | New if first qualifying-sale indicator applies; otherwise Returning/Other |
| No | No | No new transition; remains searchable as Other or another primary category |

The preceding-month rule prevents repeated abandonment episodes in every later month.
Product validity remains visible. A pack can remain valid while its owner has no
qualifying monthly activity; abandonment is not expiry, debt, confirmed departure or
proof that credits were exhausted. Remaining credits are null rather than inferred
from pack quantity or attendance counts.

Not-renewed activity retains paid-over-unpaid precedence and the existing window:
source expiry+1 through M end, potentially including visits before M starts. Only
permitted attendance is used. Missing or inaccessible expiry is `unknown`, never a
silent confirmed `inactive`. Source purchases outside scope disclose no product,
date, studio or amount; their absence is represented as an evidence warning.

## Trials, historical vs latest, and data freshness

Trials count active actually attended trial visits, using the first attended date
within M. Booking/no-show/cancel counts remain separate. Historical conversion is a
non-trial service purchase with amount>0 on trial date through trial date+30 inclusive,
matching the existing conversion report. Preserve its quantity-independent predicate;
it is intentionally different from positive-item/new-non-member evidence.

Any qualifying tracked purchase within that window establishes the conversion-to-
member indicator, independently of the 15-day monthly-member threshold. Repeated
trials do not duplicate clients. Later purchases outside30 days are separate latest
facts and do not rewrite the historical KPI.

Selected-month fields, recorded monthly membership and `latest_imported_facts` are
separate. Later purchases cannot enter an earlier month's purchase/coverage category.
The historical 30-day conversion window may extend beyond M, as before, and is
explicitly labelled. Pending windows and recorded non-conversion remain provisional.
The endpoint never uses latest facts to create/close cases.

Freshness exposes last scoped source record dates, not a false claim of latest import
or complete coverage. `coverage_confirmed` and trial coverage confirmation are false
because no verified import-completeness contract exists. Current/future months,
absence-based labels, pending/unconverted trials and evidence warnings are marked
provisional. This is recorded imported activity, not a confirmed studio departure.

Money is masked recursively in monthly totals, source/product validity facts and
latest/trial purchases. Service purchase amounts, general sales spending and visit
revenue are separate measures and are not added together. Currency is site-labelled;
there is no cross-currency financial total. Hidden spending cannot be used for sorting.

## Filters, counts and pagination

- `month`: strict YYYY-MM,1900–2100; default last completed month.
- `site`, `studio`: existing authorized requested intersection.
- `search`: name, Mindbody ID, email or phone, case-insensitive; maximum200 characters.
- `segment`: all / members / non_members / trials / other. Segments can overlap;
  Members also includes short/upcoming tracked-membership evidence.
- `category`: one of the10 primary category identifiers, or all.
- `membership_status`: retained / new / reactivated / not_renewed / none / all.
- `non_member_status`: retained_non_member / new_non_member / abandoned_non_member /
  returning_other_non_member / all.
- `activity`: attending_paid / attending_unpaid / inactive / unknown / all.
- `trial`: attended / not_converted / converted_member / converted_non_member /
  booked_not_attended / late_purchase / all.
- `ordering`: client, category, last_attendance_date, latest_purchase_date,
  monthly_visits, monthly_service_purchases, selected_month_spending, membership_days;
  optional leading minus. Spending requires money permission. Nulls remain last;
  ties use stable client/site/ID ordering.
- `page`≥1, `page_size`1–100 (default25). Out-of-range pages return empty results.

`total_clients`/`counts` reflect authorized scope plus search before category/domain
filters. `count`/`filtered_counts` reflect all requested filters. Primary categories
sum exactly to the unique total. Segments, trial and other indicators may overlap and
must not be added as unique-client totals. Count metadata explicitly records this.
Navigation/filter options expose valid category values and authorized sites/studios.

Schema version1 contains period/as-of/provisional state, freshness, scope, faceted
counts, pagination, options and results. Rows include identity, primary category,
segments, recorded/derived membership evidence, non-member continuity/validity,
trial history/conversion, selected-month measures, latest imported facts and warnings.

## Verification

- 34 focused new tests passed: pack90-day scenarios and both attendance/purchase
  directions, absence with validity, gaps, unknown/no-show/inactive visits, positive
  item predicates, first-day tracking/member precedence,14/15 days/overlap/no-expiry,
  reactivation, paid/unpaid/unknown expiry,30-day boundaries, historical/latest separation,
  pending trials, cross-studio deduplication, malformed site pairs, hidden source data,
  currency/money masking, filters/counts/paging, revocation and query growth/read-only.
- The complete current-module backend suite passed (200 tests), including existing
  analytics, core-data and finance closure/workspace regressions. The previously
  documented obsolete `core_data/tests.py` import of removed models remains excluded.
- Six read-only local site/month checks (both sites, Sep/Oct/Nov2026) passed independent
  SQL set comparisons for non-member retention/abandonment and first positive sales,
  membership reconciliation with snapshots/labelled fallback, and existing trial
  conversion counts. The real counts and private evidence are outside Git.
- Existing local QA Clients and Export accounts receive200, with identical scoped
  populations; the occupancy-only account receives403. No-money QA nested amounts
  are all null and studio IDs remain within its allowed scope. No new accounts/grants.
- Captured query checks show no writes and no per-client query growth. No migration
  or rebuild is required. No frontend source changed, so no frontend rebuild is needed.

## Owner acceptance

Read the private, count-only report at
`.local-crm/PHASE21_DATASET_REVIEW.md`. It contains no actual client names/contact data.

1. Review the6 site/month primary-category totals. The larger collection includes
   historical clients rather than only clients active in the selected month.
2. Review the independent indicator table: total attended trials can exceed the
   Trial primary category because some trial attendees are also members/buyers.
3. Confirm the examples: pack purchase+next-month attendance is retained; no next-
   month activity is abandoned while validity stays visible; a late purchase stays
   separate from historical conversion; missing expiry is Unknown.

There is no new screen to test in Phase2.1. Existing pages remain unchanged. The
endpoint can be consumed by the approved existing local token-based test accounts;
its permission/scope/money behavior was checked automatically. UI work is Phase2.2.

Owner acceptance on 2026-11-21: “it looks good. lets continue”. Commit this backend
subphase. Present the exact Phase2.2 UI scope and wait for explicit start approval.
Do not push/deploy or advance automatically.
