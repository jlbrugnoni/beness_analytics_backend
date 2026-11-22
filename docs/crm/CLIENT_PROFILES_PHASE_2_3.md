# Client profiles and full histories — Phase 2.3

Status: accepted by the owner on 2026-11-21 after the profile and history-tab review. Local checkpoint commit authorized; no push, deploy, migration or production change.

## Delivered

The full profile opened from the monthly dashboard is now arranged around contact information, authorized studio/month controls, selected-month situation, latest recorded membership and full history. Attendance/membership statistics remain available behind an expandable button. Existing health indicators are retained with their rule explanations in the statistics sections. No statistics are presented as zero when monthly metrics have not been built; imported monthly facts and histories are still available.

- Profile-only permission remains independent of the Clients dashboard permission.
- Site/studio selectors use the effective authorized location set, automatically select a sole studio and normalize stale saved scope. Multiple authorized studios can be selected individually or viewed together. An incompatible site/studio returns an explanatory unavailable state, never an unauthorized client.
- Category and source membership for the selected month reuse the same scoped classification as the dashboard. Latest recorded membership is separately labelled and does not overwrite the monthly category. The current classification, including membership priority, is unchanged.
- Purchases, Attendance, Membership and Timeline histories retain existing paginated endpoints. Purchases retain canonical reconciliation of service and general sale records. Attendance displays date, imported time, price option, staff, studio and outcome (including no-show/late-cancel records in this full history).
- Histories cover all recorded dates in the selected studios, independently of the selected analytics period. They use desktop tables or mobile cards. Scope/client changes reset history pagination.
- Financial cards, columns and amounts are omitted entirely without current `can_view_money`; backend masking remains in force. Financial data does not persist visually across scope, user or permission changes.
- URL filters drive profile state. Return links accept only the known local lists and preserve exact dashboard filters. Abortable keyed requests hide stale responses and expose retry/empty/unavailable states.
- English and Spanish strings included. Existing metrics/continuity facts are retained; the screen remains read-only with no follow-up case/contact actions.

## Backend additions

`GET /api/data/analytics/clients/<id>/` adds `monthly_detail` (the approved monthly row for this client/month) and `metrics_available`. The monthly builder can be restricted internally to one already-scoped client and an explicit month; this does not add public query capabilities. Profile callers do not require dashboard permission. Existing profile/history guards and server-side selection validation remain authoritative.

The profile no longer returns 404 merely because rebuilt metric rows are absent. It still verifies scoped client access; the response can provide actual imported activity and history with an explicit missing-metrics notice. Existing summary/current-membership response fields remain compatible.

## Verification

- 87 backend tests passed: monthly overview, analytics access and client metrics suites. New regression verifies an authorized profile-only reader without built metrics gets the same monthly category as the dashboard, with masked purchase amounts and no sibling-studio purchase; forbidden studio/profile grants remain denied.
- 34 frontend checks passed: profile filter validation/single-studio normalization, safe exact-list return links, and existing dashboard/access/location checks.
- Profile lint and isolated production build checked. Builds do not replace the running local development output.
- Live local browser checks: Estepona-only no-money QA account, October 2026 client 9327, category/membership information, Purchases tab, expandable statistics, and exact return to Not renewed dashboard filter. Financial headers/Restricted/spending text absent; money-enabled QA account shows Amount column. No console errors observed.
- 390px responsive check: card history, no table and document width 390px with no horizontal overflow. Temporary viewport override reset; QA tabs closed.
- Private screenshot: `.local-crm/phase23-profile.jpg`; never committed.

Existing optional sharp/Browserslist build advisories are unchanged. Real multi-studio selection is covered by backend access tests; the live browser checks used the restricted single-studio accounts. The production snapshot is not proof of complete imports. The earlier Returning / other non-member split remains a separate unapproved classification change.

## Owner review

1. Open Clients for October 2026, select a client and use Details → Open profile. Confirm selected-month category and membership facts agree.
2. Change month/analysis period. Latest membership stays explicitly separate; period statistics change independently of full history.
3. Try Attendance/Purchases/Membership/Timeline and pagination, including attendance times, price options and outcomes. Toggle detailed statistics.
4. Compare the existing no-money and money-enabled QA accounts. A multi-studio user should see only assigned options and scoped records; single-studio QA should have a fixed selector.
5. Return to the overview and confirm filters are retained. Check a narrow phone-sized window and a client without built metrics if available.

Wait for owner acceptance before committing this subphase, discussing the next approved scope and starting Phase 3.

## Owner review corrections

- History tab switches reserve the current section height before clearing old results, preventing the document collapse that moved the user's reading position while loading shorter/different histories. No old-tab rows are presented as new-tab data. Scope/client remounts reset the reserved space. Live local verification switching Attendance → Purchases → Membership kept the tab list at exactly 366.109375px from the viewport top, with section height 751.3125px across the latter switches.
- Production builds without an explicit local-environment marker hide the repeated Clients scope banners, missing-metrics development alert and the two calculation diagnostics (missing monthly snapshot fallback and below-15-day coverage threshold). Development and explicitly labelled local QA builds retain them. Client-data inconsistencies, unknown pricing/expiry, incomplete/current/future month notices, access failures and request errors remain visible. Data freshness dates/help remain available. Backend evidence and permission enforcement are unchanged.
- 36 frontend checks passed, including production/development/local notice visibility and preservation of actionable warnings. Changed profile/dialog files lint clean; lint of the shared layout reports its two pre-existing hook-dependency warnings. Screenshot `.local-crm/phase23-history-stable.jpg` records the live history check. Phase remains awaiting owner acceptance, uncommitted.

## Acceptance checkpoint

Owner confirmed: “perfect, it worked. let's finish phase 2.3 and discuss what we will do in phase 3.” This accepts the completed profile scope and the tab-position/production-notice corrections. Final checks: 87 backend tests, 36 frontend checks and isolated production build passed; profile/dialog lint clean, shared layout retains two pre-existing hook dependency warnings. Record the local checkpoint commits. Phase 3 remains discussion only until an explicit start approval.
