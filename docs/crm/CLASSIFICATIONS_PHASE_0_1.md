# Phase 0.1 — monthly client classifications

Status: accepted by owner on 2026-11-18, including the clarified D-03 rule.
This document distinguishes existing behavior from accepted new-dashboard definitions.
Acceptance authorizes recording this specification, not starting implementation. No application logic, migrations, case records,
permissions or existing dashboard results change in this phase.

## 1. Evidence and vocabulary

Reviewed sources:

- [analytics/views.py](../../analytics/views.py): `membership_data_for_month`,
  `historical_member_ids`, `rebuild_membership_month`, `infer_membership_studio`,
  `not_renewed_activity_for_statuses`, `new_non_member_purchase_rows`,
  `trial_conversion_payload`, and their filters/serializers.
- [analytics/client_metrics.py](../../analytics/client_metrics.py):
  `is_positive_service_purchase` and monthly metric population.
- [core_data/models.py](../../core_data/models.py): PricingOption, ServicePurchase,
  AttendanceVisit and Client; [analytics/models.py](../../analytics/models.py):
  rebuildable MembershipMonthStatus rows.
- Existing retention/conversion/metric tests were inspected as supporting context.
  No application tests were added or modified for this documentation-only phase.

Data: the immutable local production snapshot from 2026-11-18 21:38:04 UTC,
84 verified tables. Audit connections used SQLite `mode=ro` and `PRAGMA query_only=ON`.
No production connection, snapshot rebuild, import, user/account creation or DB write
was performed. Private evidence/mappings remain in `.local-crm/phase01-*`, outside Git.

The latest recorded attendance and service-purchase sale dates are both 2026-11-14.
A maximum recorded date is NOT proof that all reports/studios/dates are complete.
November is a partial observation, not a completed-month acceptance result.

All definitions below refer to a calendar month M and its immediately preceding
calendar month P, within one site/client identity. “First”, “new” and historical
absence mean first/absent IN THE IMPORTED HISTORY, not independently verified
lifetime facts in Mindbody. Client identity is the existing Client record, not name
matching; similarly named clients at different sites are not automatically linked.

## 2. Existing monthly membership rules — preserve unless separately approved

### 2.1 Which purchases create membership coverage

A ServicePurchase must have `pricing_option.track_retention=True`. Product names,
prices, the fact that a person attended, and finance invoice/payment rows do not by
themselves establish membership status.

The exact current positive-purchase predicate is:

`quantity > 0 OR (quantity = 0 AND total_amount > 0)`.

A positive quantity with zero amount can therefore create coverage; this is not
proof of a cash payment. Negative quantities are excluded. The code does NOT add a
separate `total_amount >= 0` condition when quantity is positive. Older prose that
says every negative amount is ignored is broader than the implementation. There
are zero tracked negative-amount/positive-quantity rows in this snapshot. Do not
silently change this predicate during service extraction.

Coverage begins on activation_date, falling back to sale_date. It ends on
expiration_date, falling back to the END OF THE ACTIVATION/SALE MONTH. Missing
expiration does not mean indefinite membership. The query also requires sale_date
on/before the selected month's end. Days at both interval ends count. Overlapping
purchases are unioned, so the same day counts once.

A client is a monthly member only with **at least 15 covered calendar days in M**.
This is not 15 visits and not necessarily an active membership today. Known validity
can project beyond the snapshot date within M; monthly status is not an elapsed-day
or real-time renewal check. Short memberships or late-month activation can be real
memberships without reaching this analytical threshold.

### 2.2 The four membership statuses

| Current member in M | Member in P | Membership in a month before P | Existing status |
| --- | --- | --- | --- |
| Yes | Yes | Any | Retained |
| Yes | No | Yes | Reactivated |
| Yes | No | No | New member |
| No | Yes | Any | Not renewed |
| No | No | Any | No monthly membership-status row |

Historical membership uses the same 15-day coverage threshold. Earlier purchases
alone do not prove an earlier qualifying membership month.

“Not renewed” consequently means **member in P but not a monthly member in M**.
It does not mean “no purchase of any kind”, “definitely owes money”, or “all former
members who remain inactive forever”. Someone who lapsed in September can have no
October row at all. A historical follow-up must not disappear or close for that reason.

Statuses are computed site-wide, then assigned one studio. They are not independently
calculated membership states for every room or studio visited. MembershipMonthStatus
is unique per site/client/month; rebuilding deletes/recreates its rows. Future CRM
history must not depend on a snapshot row PK remaining stable.

### 2.3 Existing studio attribution

The source purchase is the latest relevant sale_date contributing coverage, with
higher purchase ID winning a same-date tie. Its purchase studio is preferred. When
missing, infer from the most attended studio in M, then the most recent earlier
attended visit. Missing evidence remains unknown. The current attendance inference
has no explicit business tie-breaker when counts/dates tie.

Retained status uses the current studio if known, otherwise the previous month's;
not renewed uses the previous month's assigned studio. Movement between studios is
not automatically a new/reactivated client at the site level.

All service purchases in this snapshot have a studio assigned, so missing-studio
fallbacks were verified in code, not demonstrated by an observed unassigned purchase.

## 3. Existing not-renewed activity labels

A visit counts when active, actually attended (not no-show/late-cancel), and AFTER
the source purchase expiration, through the selected month's end.

Important: the current lower boundary is expiration + 1 day, NOT necessarily M's
first day. An August31 visit after August30 expiry can affect September's label.
Visits are grouped by site/client across studios, not restricted to the attributed
studio. Preserve this behavior for old dashboards; adapting it for scoped frontdesk
visibility requires explicit design/acceptance in Phase 1.

| Evidence in that post-expiration window | Existing label |
| --- | --- |
| At least one visit with imported attendance revenue > 0 | Attending paid |
| No positive-revenue visits, but at least one with revenue <= 0 or null | Attending unpaid |
| No eligible visits | Inactive |

Paid takes precedence when both types occur. The dialog should retain BOTH counts;
“attending paid” does not imply every visit has revenue. These are attendance-revenue
labels, not bank reconciliation or verified debt/collection statuses.

If source purchase/expiration is missing, the existing fallback is “inactive” with
zero visits. The proposed Clients dashboard must distinguish this uncertainty with
an evidence warning instead of presenting missing expiry as verified inactivity.
There are 54 tracked purchases without expiration in the full snapshot; that count
does not establish that any of the sampled not-renewed rows use this fallback.

## 4. Existing new non-member rule

The current helper finds the client's earliest imported NON-TRIAL ServicePurchase
sale date, regardless of retention flag or amount/quantity. It gathers all non-trial
purchases on that first date and returns a new non-member row in that date's month
only if no purchase on the first date has track_retention=True. The endpoint also
excludes client/months labeled New member.

The source row is the first purchase by date/ID, with that purchase's studio. A
studio filter is applied AFTER that choice. Buying at two studios on the first day
does not automatically create a new-client row at both studios.

This is not “everyone buying a non-membership product this month”. It does not cover
repeat non-members, people returning after a gap, or attendance without a first sale
in the selected month. It also has no positive-purchase filter: a correction/free
row can influence the earliest date. Twenty non-trial/untracked rows in the full
snapshot fail the usual positive predicate, but NONE of the selected new non-member
example rows in the six audited site/months did so.

The helper does not guarantee exclusion of every monthly Retained/Reactivated member
who bought an untracked product on their first imported date, then became a member
later. No such overlap occurred in the six sampled periods. Treat this as a boundary
case for future tests, not an observed defect count.

## 5. Existing trial attendance and conversion

Trials use `pricing_option.is_trial_class=True`, independently of track_retention.
Only active, actually attended visits count toward attended/unique trial clients.
Booked no-shows and late cancellations remain separate measures. A client is counted
once per selected period, using their FIRST attended trial IN THAT PERIOD, not
necessarily their first-ever trial. Repeated visits should remain visit evidence.

Conversion requires an imported non-trial ServicePurchase with total_amount > 0 and
sale_date from the trial date through trial date + 30 days, inclusive. The current
conversion rule does not additionally check positive quantity. Same-day purchases
count because the source supplies sale dates, not a reliable intraday sequence.

- Converted to client: any qualifying non-trial service purchase in the window.
- Converted to member: a qualifying purchase whose pricing option tracks retention.
- A membership conversion does not require 15 covered days in the trial's month.
- A later qualifying purchase outside 30 days does not change this historical KPI.
- An existing customer/member who attends a trial is not automatically excluded by
  the existing analytical cohort.

Trial studio comes from the first attended trial visit; qualifying purchases are
filtered by the request's purchase-studio scope. Selecting one studio can therefore
produce different conversion evidence from an all-studio request. Cross-studio
resolution and redaction belong in Phases 0.2/1, not an unreviewed change here.

The monthly overview should show “Attended trial” as an additional indicator and
show historical 30-day conversion separately from “Latest known qualifying purchase”.
It must not suggest that every historical non-conversion still needs contact today.
There are zero pricing options with BOTH trial and retention flags in the snapshot;
future conflicting configuration requires explicit handling, not guessed precedence.

## 6. Accepted new-dashboard taxonomy

### 6.1 Recommended presentation

Use one visible row per site/client for the selected view, with a primary monthly
membership category, non-member activity/purchase facts, and trial indicators.
Filtering by a studio must use authorized evidence; filtering across several studios
must deduplicate clients. Category/filter counts can overlap and must not be added
together as a unique-client total. The precise studio ownership/visibility contract
is a Phase0.2/1 deliverable.

Preserve existing membership labels and the 15-day threshold. For the new dashboard,
make unknown evidence and membership coverage below the threshold visible. Do not
call an owner of a known 14-day membership “never a member”.

Use separate display fields for selected-month facts and latest imported facts.
Do not substitute November purchases into October's historical classification.

### 6.2 Accepted new non-members

Keep the existing first-imported-non-trial-purchase concept, but recommend explicitly
excluding nonpositive correction rows for the NEW dashboard and giving current
monthly membership labels precedence in the primary category. Continue to show
first purchase as an indicator even if the client became a member later in M.
An eligible service purchase uses the same positive predicate as membership; it does
not automatically mean money was collected. Trials are excluded.

The original retention dashboard must not silently change. Any normalization and
its count differences must be implemented/tested as an explicitly approved change
in the future dataset subphase, not under a supposedly behavior-preserving refactor.

### 6.3 Retained and abandoned non-members — owner-defined activity rule

Owner decision: use BOTH attendance and purchases. For a month X, a client has
qualifying non-member activity if either (or both) of the following is recorded:

- An eligible purchase of a pricing option with track_retention=False and
  is_trial_class=False. The positive-purchase predicate remains as described in6.2.
- An active, actually attended visit using a known pricing option with
  track_retention=False and is_trial_class=False. No-shows and late cancellations
  do not count. A purchase in that same month is NOT required for the visit to count.

One qualifying occurrence is enough; many purchases/visits do not create multiple
clients. A purchase in P plus attendance in M qualifies, as does attendance in P
plus a purchase in M. Attendance with zero/null revenue remains activity, not proof
of payment. Missing pricing-option evidence is unknown, not inferred non-member use.

| Activity in previous month P | Activity in selected month M | Non-member continuity classification |
| --- | --- | --- |
| Yes | Yes | Retained non-member |
| Yes | No | Abandoned non-member |
| No | Yes | New or returning non-member, according to imported purchase/history evidence; not consecutively retained |
| No | No | Historical/no recorded monthly activity; not a new abandonment transition in M |

The owner's example: a client buys a12-class pack in October, valid for90 days.
That purchase establishes October activity. One November visit consuming that
non-tracking option establishes November activity, so November is Retained
non-member without another purchase. If there is no qualifying November attendance
OR purchase, November is Abandoned non-member, even if unused credits remain valid.
Credit validity must remain visible: “abandoned” here describes lack of recorded
activity, NOT an expired pack, lost credits, confirmed departure, or confirmed debt.
This example was supplied by the owner; it is not an additional audited client.

If November activity exists and December has none, the transition is in December.
Someone returning after a month with no qualifying activity is a returning client,
not consecutively retained. People with neither current nor previous activity remain
searchable; they must not disappear or generate repeated new abandonment episodes.

Current-month absence and incomplete source coverage are provisional (“no activity
recorded yet”), not proof of a completed-month abandonment. Imports can change the
classification. No cases are automatically opened or closed by these labels in V1.

Retain membership and non-member facts independently. Under the proposed primary
category precedence in D-02, a client who became a current monthly member is shown
as a member, not misleadingly as an abandoned non-member. A lapsed member who now
uses untracked options can have both Not renewed and non-member continuity evidence
without duplicate client rows. Short tracked membership coverage needs its own
visible evidence; it must not be silently reclassified as no service relationship.

The earlier purchase-only option A is not the chosen definition. The evidence table
below retains the A/B comparison to explain the decision; B corresponds to the
chosen activity rule before final primary-category precedence/studio scoping. The
Returning/Other non-members filter remains a recommendation for full-population
visibility; its final name and membership precedence still require draft acceptance.

### 6.4 Decision status

D-01 — accepted: Preserve the existing monthly member categories and 15-day rule, visibly
separate historical and latest situations, and warn on insufficient evidence.

D-02 — accepted: For the NEW dashboard, use positive purchase evidence for New non-members,
with member-primary precedence; retain the old dashboard's behavior until a separate
approved compatibility change. Show trials as additional facts, including later
purchases outside the 30-day KPI window.

D-03 — owner defined/accepted: qualifying non-tracking attendance AND/OR purchases
in both months means Retained non-member; activity in P but none in M means
Abandoned non-member. See6.3 for the pack example and transition table. This accepts
the classification rule. The owner subsequently accepted the overall Phase0.1
specification, including D-01/D-02 and the Returning/Other grouping. No application
implementation or Phase0.2 start is authorized by this acceptance alone.

Unresolved assignment, case boundaries, cross-studio purchase resolution, lifecycle,
contact dates and permissions remain Phase0.2/0.3 items. This document does not
approve automatic case creation/closure or expanded frontdesk visibility.

## 7. Local snapshot reconciliation

Recomputed member-status labels match ALL 2,125 saved client/month status labels
in the following six site/month combinations (zero label drift). This validates
labels in this sample, not all fields/months/studios or production completeness.
All rows below are SITE-WIDE, not individual studio acceptance results.

| Site | Month | Retained | New member | Reactivated | Not renewed | Legacy new non-member | Trial clients / converted within 30 days |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Dominican Republic | Sep 2026 | 390 | 71 | 71 | 119 | 20 | 162 / 73 |
| Dominican Republic | Oct 2026 | 420 | 70 | 64 | 112 | 20 | 153 / 67 |
| Dominican Republic | Nov 2026* | 390 | 45 | 31 | 164 | 6 | 58 / 18 |
| Spain | Sep 2026 | 26 | 9 | 10 | 14 | 15 | 37 / 23 |
| Spain | Oct 2026 | 39 | 9 | 5 | 6 | 13 | 25 / 13 |
| Spain | Nov 2026* | 40 | 5 | 2 | 13 | 7 | 13 / 6 |

*November is partial. These trial counts include current data available beyond the
selected month, up to the 30-day conversion boundary; later data can change them.

| Site/month | Not renewed inactive | Attending paid | Attending unpaid |
| --- | ---: | ---: | ---: |
| Dominican Republic Sep | 97 | 19 | 3 |
| Dominican Republic Oct | 89 | 22 | 1 |
| Dominican Republic Nov* | 99 | 15 | 50 |
| Spain Sep | 10 | 4 | 0 |
| Spain Oct | 4 | 2 | 0 |
| Spain Nov* | 11 | 1 | 1 |

### Non-member definition comparison (exploratory, not approved new dashboard counts)

The following are candidate sets before final primary-category/new-client precedence
and studio restrictions; they may overlap Not renewed. A/B exclude current monthly
members but do not exclude all other category/indicator overlaps.

| Site/month | A: purchases in M and P | B: activity in M and P | B candidates with no purchase in M | Purchasers returning after a gap (part of C, outside A) |
| --- | ---: | ---: | ---: | ---: |
| Dominican Republic Sep | 38 | 61 | 18 | 35 |
| Dominican Republic Oct | 33 | 51 | 15 | 37 |
| Dominican Republic Nov* | 14 | 55 | 32 | 22 |
| Spain Sep | 6 | 18 | 10 | 13 |
| Spain Oct | 12 | 26 | 14 | 8 |
| Spain Nov* | 3 | 20 | 13 | 6 |

B minus A is not always equal to the no-current-purchase column: a client can buy
this month, attend last month, and not buy last month. This is another genuine
activity-continuity case omitted by A.

In Dominican Republic September, 6 trial attendees already had a prior positive
non-trial purchase; 45 trial attendees qualify as current monthly members, while
62 bought a retention-tracked product in the conversion window. These measures
answer different questions and must not become duplicate clients or conflicting
primary categories. Same-day trial conversions exist in every audited period.

## 8. Anonymized actual examples for review

The aliases below identify private local evidence only. No names, contact details,
Mindbody IDs, client PKs or monetary amounts are included. Examples are not additional
population counts and may describe the same client from different perspectives.

| Example | Observed evidence | Meaning for the new dashboard |
| --- | --- | --- |
| E01 | September current coverage30 days; previous0; no earlier qualifying month | New member |
| E02 | September current coverage30; previous31 | Retained member |
| E03 | September current coverage30; previous0; older membership history | Reactivated member |
| E04 | September current coverage0; previous31; no post-expiry visits | Not renewed / Inactive |
| E05 | September not-renewed client has one positive-revenue post-expiry visit | Attending paid; renewal not implied |
| E06 | September not-renewed client has one zero-revenue post-expiry visit | Attending unpaid; debt not established |
| E07 | Four positive-revenue and one zero-revenue post-expiry visits | Current label is Attending paid; unpaid count must remain visible |
| E08 | August31 visit after August30 expiry contributes to September activity | Existing activity window can precede the selected month |
| E09 | Trial followed by a positive non-trial purchase36 days later | Historical 30-day KPI remains unconverted; latest purchase must be visible |
| E10 | Real tracked purchase covers14 days in April; total coverage does not reach15 | Not a monthly member; still has known membership evidence |
| E11 | Non-trial first imported purchase falls in October and meets existing non-member rule | Existing New non-member example |
| E12 | Client buys non-member services in consecutive months with no current membership | Candidate retained non-member |
| E13 | A not-renewed client also buys non-member services in consecutive months | One client; retain both facts and a clear primary category |
| E14 | September Not renewed, with no October or November membership-status row | Absence in a later table must not delete history or close follow-up |

Private traceability: `.local-crm/phase01-evidence.json` and
`.local-crm/phase01-options.json`; read-only audit scripts/logs are adjacent. These
contain local reference IDs and must not be committed or used as public fixtures.

## 9. Acceptance review

1. Compare September/October site-level totals above to existing dashboards in the
   LOCAL app. In Conversion, compare the unique attended-trial cohort and 30-day
   conversion measure, not raw bookings or same-month membership totals.
2. Review the 15-day rule, post-expiry activity precedence/window, first-imported
   purchase semantics, and the 30-day historical conversion distinction.
3. Review the recorded owner-defined D-03 rule and its retained/abandoned transition
   table. Approve D-01/D-02 or request changes, including primary-category precedence
   and the Returning/Other grouping.
4. Confirm whether the Phase0.1 draft is accepted. No commit until acceptance.
5. After acceptance, record the accepted document in its step commit; propose the
   detailed Phase0.2 scope and wait for explicit start approval.

## 10. Acceptance record

Owner accepted Phase0.1 with “yes” after the retained/abandoned non-member rule was
incorporated. D-01/D-02/D-03 and the documented grouping are accepted for subsequent
implementation planning. Source-code observations remain observations, not approval
to silently change existing dashboards. This step is documentation only. Commit it
on feature/client-follow-up; no push, merge, deployment or production writes.

Next: present Phase0.2 scope and decision questions; await explicit start approval.
