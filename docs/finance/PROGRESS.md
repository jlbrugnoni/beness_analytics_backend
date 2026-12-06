# Finance delivery progress

Updated: 2026-11-03.

## Current checkpoint

Latest: D-099 small Alegra numbering patch on main, preserving legacy B01/B02 and
adding observed E31/E32 invoice identities consistently in invoice/payment readers
and the migration payment filter. Reparsed supplied reports: 249 valid invoices,
250 correctly identified income payments, DOP 1,545,306.00, no grouped amount
differences. Reupload original reports after deployment; no reset. See
[ALEGRA_ELECTRONIC_NUMBERING.md](ALEGRA_ELECTRONIC_NUMBERING.md).

Latest: D-098 catalog recovery and CSV export/import implemented on main at the
client's request. Migration permission gates the dedicated transfer page. Preview/
apply supports default restore, merge/update and optional archiving without deleting
category references. Finance pagination now preserves the configured HTTPS origin.
407 finance tests, 2 pagination tests and frontend build passed. Local browser CSV
round trip recognized all 56 entries unchanged; full category state/audit counts
were identical afterward. No production mutation. See
[CATEGORY_CATALOG_TRANSFER.md](CATEGORY_CATALOG_TRANSFER.md).

Latest: V1.2 now carries a configuration-only Beness Dominicana deployment preset
(87 settings across company/accounts/terminals/categories/mappings/policies).
Explicit dry-run/apply command resolves existing destination studios and rejects
conflicts without overwriting. No production install or local data reassignment.
See [BENESS_DOMINICANA_CONFIGURATION.md](BENESS_DOMINICANA_CONFIGURATION.md).

Latest: Finance V1.2 permission administration implemented on
`feature/finance-module-v1.2` in both repositories; client acceptance pending.
Superusers can save group membership and individual grants; user managers can create
empty permission groups and configure them using the existing capability editor.
See [V1_2_PERMISSION_ADMINISTRATION.md](V1_2_PERMISSION_ADMINISTRATION.md).
No production deployment or permission/data changes were performed.

Latest: D-094 missing-number payment acceptance/linking delivered; no reimport needed.
Owner restored invoices (4,995 active).14April23 payments can be resolved from payment
import12. Tested on a copy only; owner decisions pending. See PAYMENT_IDENTITY_REVIEW.md.
The D-093 missing-number reupload advice is superseded.

Latest: D-093 date-only invoice source approval and recovery preview delivered.
Current imported April23 dates valid;14 Alegra_adm payment numbers missing; owner
undo reversed46 unlinked invoices. No new reset. See INVOICE_DATE_RECOVERY.md.
D-092 empty-dataset statement below is superseded by the owner’s reimport.

Latest: D-092 rejected invoice diagnostics delivered and clean local reset completed.
24 transaction/import/check tables empty;55 other tables preserved by full-row hashes.
Corrected source workbook still needed; client replay acceptance pending. See CLEAN_REPLAY_2026.md.
The D-091 dataset counts below are historical backup evidence.

Latest: D-091 permanent invoice/payment comparison and explicit review delivered;
client acceptance pending. Current Jan–Aug workbook is imported (4,881 sales/4,984
receipts/2,351 movements). New source audit/review supersedes old empty/reset wording
and older phase checkpoint statements below. See INVOICE_PAYMENT_REVIEW.md.

- Format correction D-069: normal Alegra payment uploads support original XLSX directly. See PAYMENT_XLSX_CORRECTION.md; client retest pending.

- Latest: Phase 3.3.3.1 payment preview accepted (D-066); Phase 3.3.3.2 shared receipt/routine import processing implemented and validated, client acceptance pending. Historical financial migration is not complete. See PHASE_3_3_3_2_DELIVERY.md.

- Phase 1 foundation/access accepted on 2026-10-24; Phase 2.1 accepted (D-031); Phase 2.2 accepted (D-036); Phase 2.3 accepted (D-039); Phase 2.4 accepted (D-042); Phase 3.1 accepted (D-048); Phase 3.2 accepted (D-051); Phase 3.3.1 Alegra previews accepted (D-056); Phase 3.3.2 sales posting/review/undo accepted (D-059); Phase 3.4.1 migration source previews implemented; client acceptance pending.
- Phase 0: accepted on 2026-10-24 with "perfect, we can continue" (D-026).
- Subphase 0.2: main business discovery batch resolved; all 12 consolidated
  answers and three focused clarifications recorded. DR-first editable account
  setup is sufficient; no complete inventory is required before foundation work.
- Q-005 administration formula accepted: gross sales before processing fees,
  expense-month weights, pending/manual split when no income. Detailed allocation
  edge cases remain phase-specific. Signed extraordinary result and tax-category
  boundary are confirmed; exact category mapping belongs to setup.
- Q-006: configurable sales tax accepted with client-provided defaults of
  inclusive 21% IVA for Spain and no sales tax for Dominican activity. V1 uses
  tax-inclusive sales/expense totals and allocation income; net-of-tax results
  and expense-tax capture are deferred. Spain uses Mindbody Sales in v1, with
  detailed adapter validation in Phase 5; future Alegra cutover is deferred.
- Subphase 0.3: field dictionary and textual screen/workflow drafts prepared.
- Subphase 0.4: 30 acceptance scenarios and reference calculations prepared;
  financial-processing scenarios remain planned, separate from Phase 1 tests.
- Phase 1.1: finance app, feature flag, routes and migrations implemented.
- Phase 1.2: company/account foundations and integrity/scope checks implemented;
  no real initial data seeded; configuration UI belongs to Phase 2.
- Phase 1.3: nine group/user finance flags, effective-source explanation, audit,
  stale checks and atomic user/profile saves implemented. Sensitive detail grant
  exists; transaction/category redaction awaits their later models.
- Phase 1.4: group editor, user form switches and protected finance landing
  implemented in English/Spanish. Validation described in PHASE_1_DELIVERY.md.
- Phase 1 acceptance: client confirmed "great, it works properly" (D-027). Phase 2 discovery answered (Q-007/D-028–030); Phase 2.1 accepted. Phase 2.2 accepted. Phase 2.3 Q-009 answered, implemented and accepted; Phase 2.4 accepted. Phase 3.1 bank preview/history implemented; bank posting/review/undo now implemented; sales imports, historical migration and Phases 4–7 not implemented.

## Branches and working tree

Current backend/frontend branch: `feature/finance-phase-2`.
Phase 0 branch was `feature/finance-phase-0`. See Git log for local checkpoints.
Implementation checkpoints: backend `4c0bf21`, frontend `630739e`. Subsequent
documentation-only checkpoint records this handoff; implementation hashes remain
the references for the tested code.
No finance changes pushed, merged, or deployed.
Backend already had an unrelated untracked `exports/` directory; leave it intact.
The frontend working tree was clean before the documentation pointer was added.

## Completed work

- Inspected the existing Django apps, studio/user models, access resolution,
  permissions, imported sales model, frontend access hooks, and route protection.
- Created the finance documentation index, working agreement, business rules,
  proposed architecture, roadmap, decision log, discovery register, and this log.
- Included enriched historical migration as first-version scope and an explicit
  overlapping-raw-upload acceptance scenario.
- Recorded the confirmed Estepona terminal and DDMM extraction rule.
- Added a frontend pointer to the canonical backend specification.
- Recorded Bewellness Group SL as Spain's Caixa owner and the Dominican
  operating/savings workflow. Added an internal-movement design with unmatched
  counterpart handling, preserving source movements.
- Documented gross-to-net AZUL reconciliation and separately charged fees.
  Unidentified separate AZUL charges still need classification.
- Recorded accepted policies P-001/P-002, decisions D-007–D-011, and acceptance
  A-19 with an illustrative result and actual-fee adjustment example.
- Sent Q-004 covering initial finance roles, role assignment, studio editing,
  and payroll visibility; later consolidated answers resolved the v1 approach.
- Recorded the client's preference for current groups/user flags/site limits.
  Selected group capability defaults plus additive user grants, documented the
  existing backend group support and missing frontend editor, and updated the
  roadmap/acceptance cases. Separate per-studio role assignments are deferred.
- Sent Q-005's shared-expense allocation question. No permission code has changed.
- Recorded the weighted administration workflow and both follow-up answers in
  BR-032/D-013/D-014. Added allocation structure and acceptance A-21/A-22 for
  expense-month weights, no-income fallback, rounding, and access-independent
  calculation. This is specification work; no allocation engine exists yet.
- Sent Q-006's tax-presentation question for the monthly result. Initial account
  and source/access definitions were subsequently resolved for the v1 scope.
- Recorded D-015/BR-033 and tax-profile design. Added inclusive-tax acceptance
  A-23 and preserved the distinction between bank collection, sales base, and
  expense tax. No tax calculations or settings exist in runtime code yet.
- Recorded D-016/BR-034 selecting tax-inclusive results and updated A-23. Removed
  the proposed net-of-IVA result from v1 acceptance; expense-tax/net reporting is
  a future enhancement rather than a blocker for this version.
- At the client's request, consolidated remaining business questions into
  QUESTIONNAIRE.md with 12 numbered items and links to discovery/phase dependencies.
  Answers to that batch are now recorded; settled definitions are not reopened.
- Recorded all 12 answers and follow-up confirmations: provenance/manual entry,
  coverage, editable taxonomy, Caixa reimbursements, refunds, signed final result,
  operating employment taxes, sensitive categories, deferred closing, and chosen
  rounding-review default. See D-017–D-025/BR-035–040.
- Added FIELD_DICTIONARY.md and WORKFLOWS.md; reconciled architecture/roadmap with
  the latest source and scope decisions. These documents describe future behavior.

## Phase 1 validation

- PostgreSQL 16 isolated database: 120 tests passed (39 finance/access plus 81
  existing analytics/purchase/import regressions).
- SQLite isolated focused tests: 38 passed before final API-root addition.
- Django system/migration consistency checks passed; frontend lint/production
  build passed with existing warnings.
- Browser QA with synthetic local data verified group save, immediate revocation,
  finance redirect, restoration, and finance/company layout.
- Documentation links/references and whitespace verified. Planned transaction
  acceptance scenarios are not claimed as complete.
- Only isolated temporary QA/test databases were migrated. Existing local app DB
  and production data were not changed. No real grants were assigned.

## What the client should review

Phase 3.4.1 workbook previews ready for testing; see PHASE_3_4_1_DELIVERY.md.
Q-015 answered (D-060–063). September 2026 chosen; current full saved source
copy and September 14–30 bank-report paths remain requested.
Dedicated Posting QA account contains synthetic posting/correction/undo examples;
pre-existing user-uploaded QA previews are retained.

## Next work

Client preview acceptance, then Phase 3.4.2 assignment/provenance and migration
decisions. Obtain current saved full source and second bank report before claiming
a complete September comparison. Other business definitions remain settled.
Q-012 answered (D-049–050).
Q-011 answered (D-043–046); September 2026 pilot selected by Q-015 (D-060).
Exact Spain method aliases remain editable and unconfigured until supplied.
Exact Caixa fee amount/frequency and offer dates remain optional setup follow-up. Calculated balances and category-aware sensitive payment
redaction remain future processing work.

## Delivery history

| Date | Delivery | Verification | Client acceptance |
| --- | --- | --- | --- |
| 2026-10-24 | Phase 0 baseline documentation and first discovery batch | Documentation checks only | Pending |
| 2026-10-24 | First discovery answers, company ownership, internal movement and fee definitions; follow-up batch sent | Documentation checks only | Exact P-001/P-002 policies pending |
| 2026-10-24 | Internal-movement presentation and monthly fee basis confirmed; Q-004 role discovery sent | Documentation checks only | P-001/P-002 accepted; Phase 0 remains open |
| 2026-10-24 | Client selected current-style groups/user/site permissions; group editor and additive user grants documented; shared-expense discovery sent | Documentation checks only | D-012 recorded; Phase 0 remains open |
| 2026-10-24 | Administration allocation and both formula follow-ups accepted; architecture and worked acceptance cases updated | Documentation checks only | D-013/D-014 accepted; Phase 0 remains open |
| 2026-10-24 | Configurable tax defaults recorded; monthly IVA presentation follow-up sent | Documentation checks only | D-015 accepted; result/expense definitions remain open |
| 2026-10-24 | Tax-inclusive v1 result selected; expense-tax/net comparison deferred | Documentation checks only | D-016 accepted; Phase 0 remains open |
| 2026-10-24 | Consolidated remaining discovery into 12 numbered questions at client request | Documentation checks only | Answers pending |
| 2026-10-24 | All consolidated answers and clarifications recorded; field dictionary, workflows and 30 acceptance cases prepared | Documentation/reference checks only | Phase 0 draft ready for client review |
| 2026-10-24 | Client accepted Phase 0 and authorized continuation | D-026 recorded | Phase 0 accepted |
| 2026-10-24 | Phase 1 foundation, group/user permissions, protected finance APIs/UI and atomic audited access saves | 120 PostgreSQL tests; lint/build; Django checks; synthetic browser QA | Client acceptance pending |

| 2026-10-24 | Client confirmed "great, it works properly" after the Phase 1 test checklist; Phase 2 discovery prepared | Client feedback; documentation update only | Phase 1 accepted (D-027) |

| 2026-10-24 | Client supplied DR accounts/8 terminals/3.5% and 5% fees, zero savings baseline; Phase 2.1 accounts/terminal UI/API implemented | 133 PostgreSQL tests; lint/build; Django checks; synthetic browser QA | Phase 2.1 client review pending |

## Phase 2.1 validation

See PHASE_2_1_DELIVERY.md. 133 PostgreSQL tests passed (52 finance/access/config
and 81 existing regressions). Frontend lint/build and Django checks passed.
Only temporary QA/test databases changed. Expected balances and fee rules are
not implemented. No raw reports imported and no production deployment performed.

Phase 2.1 implementation checkpoints: backend `4969ab0`, frontend `eed0e6e`.

## Phase 2.2 discovery checkpoint

2026-10-24: client accepted Phase 2.1 with "perfect, we can continue" (D-031).
Extracted the existing 10-category/44-pair catalog read-only and compared used
category pairs. Recorded the additional Otros / Extraordinarios and invalid 1 / 1.
Sent Q-008 as one numbered batch; no category code or proposed defaults applied.

## Phase 2.2 implementation checkpoint

2026-10-24: all Q-008 answers received (D-032–035). Implemented editable two-level
company catalogs, shared baseline codes, one-time initialization, inherited
privacy/active/defaults, scoped/audited/revision-aware writes and EN/ES category UI.
153 PostgreSQL tests passed, plus 20 focused category tests on SQLite. Frontend
lint/build and Django/migration checks passed. Browser QA and exact boundaries
are recorded in PHASE_2_2_DELIVERY.md. Client acceptance pending; no production
changes. Phases 2.3–2.4 and financial processing remain unimplemented.

Phase 2.2 implementation checkpoints: backend `3670958`, frontend `0b36d89`.

## Phase 2.3 discovery checkpoint

2026-10-24: client accepted Phase 2.2 (D-036). Inspected Alegra mapping labels
read-only and existing operational PaymentMethod/SaleLine links. Recorded
source-field evidence and sent Q-009 as a numbered batch. No new application
code, migrations, reports or configuration defaults applied. Existing local QA
preview remains unchanged; production remains untouched.

## Phase 2.3 implementation checkpoint

2026-10-24: Q-009 answered (D-037–038). Implemented editable source aliases,
DR missing-only setup with explicit studio picks, interpretation helper and
read-only test area, scope/audit/stale protections and EN/ES UI. Exact Mindbody
aliases remain unguessed. 170 PostgreSQL tests passed, 17 focused SQLite tests,
Django/migration checks and frontend lint/build passed. Browser QA verified
setup, source ambiguity/manual recurring correction and mapping edit restoration.
No reports imported, financial corrections persisted or production changes made.
Client acceptance pending. See PHASE_2_3_DELIVERY.md for exact boundaries.

Phase 2.3 implementation checkpoints: backend `0511e8a`, frontend `040f394`.

## Phase 2.4 discovery checkpoint

2026-10-24: client accepted Phase 2.3 with "it looks good" (D-039).
Prepared Q-010 as one numbered batch, covering Caixa gross/net deposits, fee/offer
terms and DR settlement timing. Confirmed DR rates and tax-inclusive result
policy are retained. Answers pending; unknown fees must not become zero.
Documentation only; no new runtime configuration, migrations or app behavior.

## Phase 2.4 implementation checkpoint

2026-10-24: Q-010 answered (D-040–041). Implemented dated FeePolicy,
SettlementPolicy and TaxProfile, missing-only country setup, scope/audit/stale
checks, EN/ES editors and read-only calculations. Confirmed DO rates, typical
weekend-delayed 24–48 hours and Spain full deposits/21% included tax are available.
Approximate Caixa fee and offer end year remain notes, not invented exact terms.
184 PostgreSQL tests and frontend lint/build passed; Django/migration checks clean.
Browser verified setup, estimates, overlap rejection and timing edit/restoration.
Client acceptance pending. PHASE_2_4_DELIVERY.md records boundaries and legacy
core_data.tests discovery failure. No financial processing or production changes.

Phase 2.4 implementation checkpoints: backend `17e687a`, frontend `fe337a8`.

## Phase 3 discovery checkpoint

2026-10-24: client accepted Phase 2.4 with "we can continue" (D-042).
Reviewed the import roadmap, provenance/manual-preservation rules and existing
core_data import entry points. Existing operational imports are not the finance
write path. Prepared Q-011 as one numbered batch: bank download coverage,
Alegra item completeness, migration pilot period and proposed audited undo.
Answers pending; no proposed undo policy is treated as accepted.
First delivery target is bank previews/totals/history for Popular and Caixa,
followed by financial commit/overlap handling, Alegra and enriched migration in
separate reviewable steps. No new code/migration, reports or database changes.

## Phase 3.1 implementation checkpoint

2026-10-24: Q-011 answered (D-043–046). Added immutable bank preview batches/raw
rows, versioned Popular/Caixa CSV readers, scoped history/row/original endpoints
and EN/ES upload/inspection UI. Original bytes retained privately in the database;
full account and sensitive-detail grants protect unclassified sources (D-047).
Identical previews link to earlier files without collapsing occurrences. No
financial transactions, overlap matches or undo operations are implemented yet.
198 PostgreSQL tests, 14 focused SQLite tests, Django/migration checks and
frontend lint/build passed. Read-only original-file totals and synthetic browser
checks recorded in PHASE_3_1_DELIVERY.md. Client acceptance pending. Normal local/
production data and grants unchanged; only synthetic QA setup and batches changed.

Phase 3.1 implementation checkpoints: backend `472d66c`, frontend `d0b3250`.

## Phase 3.2 discovery checkpoint

2026-10-24: client accepted Phase 3.1 with "perfect. it worked well" (D-048).
Reviewed accepted overlap/manual-preservation/undo boundaries and prepared
PHASE_3_2_DISCOVERY.md. Q-012 asks only remaining undo authority and treatment
of proposed bank amount/date corrections. Both recommendations remain proposals,
not accepted business policy. Independent new rows must remain importable and
raw history must be retained under already accepted rules.
Documentation only; no financial posting, code, migrations or data changes.

## Phase 3.2 implementation checkpoint

2026-10-24: Q-012 yes/yes recorded (D-049–050). Implemented financial bank
postings/movements, source occurrence links and decisions, ledger revision plans,
audited explicit correction review, undo previews/reversals and ownership rules.
Partial undo protects edited/reconciled/corrected or independently supported
movements. Source batches/rows retained. No sales/results/classification claims.
217 PostgreSQL tests pass, including two real concurrent-import cases. Focused
SQLite tests, frontend lint/build and Django/migration checks documented in
PHASE_3_2_DELIVERY.md. Browser verified synthetic commit/retry/review/history/undo.
Client acceptance pending. No real financial movements were created by the agent;
normal/production DB and real grants unchanged. Dedicated synthetic QA setup only.

Phase 3.2 implementation checkpoints: backend `8de1698`, frontend `7a343fd`.

## Phase 3.3 discovery checkpoint

2026-10-25: recorded Phase 3.2 client acceptance (D-051). Prepared
PHASE_3_3_DISCOVERY.md and Q-013 on numbering reuse, approval of changed invoice
snapshots, split payments, and cancellation/credit-note export behavior. Settled
source, payment-date, studio, tax and Spain decisions remain unchanged.
Documentation only; no new runtime changes or application tests. Real uploaded
QA files and financial postings were not changed. No push, merge or deployment.

## Phase 3.3.1 implementation checkpoint

2026-10-25: Q-013 answers recorded (D-052–055). Added immutable finance-owned
Alegra item/invoice source previews and private API/UI; no financial sales posted.
Validated original report read-only (438 invoices/456 items/DOP 2,574,587.60).
18 sales tests, PostgreSQL regression suite 235 passed; SQLite 233 passed/2 skips;
frontend lint/build and Django consistency checks passed. Browser synthetic upload,
repeated-item detail and review filter verified. Existing QA data retained.
Client acceptance pending. Exact cancellation label is still requested; unknown
statuses remain for review. See PHASE_3_3_1_DELIVERY.md for limits and test steps.

Phase 3.3.1 implementation checkpoints: backend `2fff6e9`, frontend `bb988ee`.

## Phase 3.3.2 discovery checkpoint

2026-10-25: client accepted Phase 3.3.1 with "it worked well" (D-056).
Prepared PHASE_3_3_2_DISCOVERY.md and Q-014: carry forward exact cancellation
status, clarify whether cancelled/reissued invoices sometimes keep the payment
without refund. Existing original-period/no-double-deduction policy is unchanged.
Documented invoice identity, immutable fact anomalies, source overlap, assignment
preservation, stale checks and audited undo using already accepted authority.
Documentation only: no runtime/data changes or new application tests. Existing
QA data retained. Both repositories remain feature/finance-phase-2; no deployment.

## Phase 3.3.2 implementation checkpoint

2026-10-25: Q-014 answered (Anulada; cancellation/reissue may keep payment),
D-057–058/BR-062–063. Added sales ledger, separate postings, explicit cancellation
review, mapping snapshots/manual assignment preservation, replacement/no-refund
classification, before/after audit and protected undo. No bank refunds or monthly
results fabricated. Existing QA user files/bank records unchanged; only dedicated
synthetic Sales posting QA company used for browser postings.
PostgreSQL 253 tests passed including 2 new races; frontend lint/build and Django
checks passed. See PHASE_3_3_2_DELIVERY.md for limitations and client checklist.
Client acceptance pending. No finance push, merge or deployment.

Phase 3.3.2 implementation checkpoints: backend `13448a9`, frontend `d08de4a`.

## Phase 3.4 discovery checkpoint

2026-10-25: client accepted sales posting/review/undo with "you can cotinue"
(D-059). Prepared PHASE_3_4_DISCOVERY.md and Q-015 covering completed Dominican
pilot month, current source workbook, cash-entry provenance and split payment
representation. Settled legacy review-flag and manual-preservation rules retained.
Documented preview, assignment/provenance foundation and pilot comparison sequence;
no migration models/code implemented or private source re-read at this checkpoint.
Documentation checks only; existing QA/normal/production data unchanged. Both
repositories remain feature/finance-phase-2; no push, merge or deployment.

## Phase 3.4.1 implementation checkpoint

2026-10-25: Q-015 answered D-060–063. Added native DR enriched XLSX previews,
immutable source/formula evidence, month-basis summaries/filters and protected
history/raw/original API/UI. No financial migration or account guessing. The
saved original path remains a partial Aug 31–Sep 2 sample (41 financial entries
plus an incomplete category row); full master and Sep 14–30 source paths requested.
PostgreSQL 269 tests passed; SQLite 265 passed/4 skipped; focused migration tests,
frontend lint/build and Django checks passed. Synthetic-only browser QA verified
cross-month values, cache errors and invalid-row retention. Client acceptance
pending. No changes to existing bank/sales postings or grants; no deployment.

Phase 3.4.1 implementation checkpoints: backend `7a025d4`, frontend `01df158`.


## Phase 3.4.1 source display correction

2026-10-25: corrected Excel storage indexes/date serials in Source cells with
readable original column names, decoded text, dates, periods, amounts and Yes/No.
Existing uploaded evidence stays immutable; no re-upload required. Full workbook
BI2 and both September Popular reports found in app; observed workbook dates
Sep 1–Oct 22, September 313 movements. Alegra item/admin invoice counts differ
(611/615), and source-bank/workbook comparisons remain pending; source presence
does not certify reconciliation. See PHASE_3_4_1_DELIVERY.md for aggregate evidence.
190 finance tests discovered: 186 passed / four existing PG-only skips on SQLite;
frontend lint/build and synthetic browser QA passed. No financial changes or
push/merge/deployment. Client acceptance pending; next is existing-upload retest.


## September invoice comparison and source selection

2026-10-25: D-064 confirms original item-level Alegra as sales source of truth.
Read-only comparison explains 611 invoices versus 615 administration payment
entries: four split-payment pairs, plus one uncoded administration row against
one unmatched Alegra code. Date/amount/studio match on the candidate, but customer
names differ; no confirmed link. Two common invoices have amount differences,
one also payment/invoice-date and outstanding-status evidence. No workbook or
financial changes. See SEPTEMBER_ALEGRA_COMPARISON.md for exact codes and rows.
This corrects the earlier “615 invoice numbers” wording. Historical mixed methods
need review before reconciliation; current no-split assumption is not silently
changed. Source-display acceptance and financial pilot validation remain pending.


## Dual Alegra report workflow planning

2026-10-25: D-065 records client confirmation of complementary invoice and payment
reports, including historical mixed payments. Reviewed existing invoice posting:
one FinancialSale with a single source channel; no receipt/allocation importer.
Documented recommended invoice → payment → bank sequence with safe pending links
for other arrival orders, identity/retry rules, conflict review, dependent undo,
privacy and incomplete-evidence handling. Inserted Phase 3.3.3 dependency before
historical posting. Native unmodified payment export is needed to define identity
and layout safely; no report-menu name or stable ID is assumed. Source version
explanation recorded without mutating September evidence. Documentation checks
only; no implementation, workbook/financial mutation or deployment.


## Preview #3 payment-structure inspection

2026-10-25: found user upload #3; byte-identical duplicate of #2, not new source
versions. No reupload needed. Alegra_adm has 1,128 dated payments, 1,127 distinct
populated Numero values and one missing number. Every dated row carries exactly
one invoice code in original Asociaciones, including row 183 → B0200004842;
prior candidate-only conclusion based on derived NCF is superseded. No payment
link posted; missing receipt ID/customer-label discrepancy remain review evidence.
Recorded raw-versus-enriched method fields and source limitations in the dual
report import plan. Enough structure for workbook-preset preview design; standalone
native payment CSV support still unverified. Read-only analysis/documentation only.


## Phase 3.3.3.1 payment workbook preview delivery

2026-10-25: client said “perfect, continue” after source structure inspection.
Implemented derived read-only Alegra_adm previews on existing saved migration
workbooks: original invoice references, separate payment occurrences, preserved
manual methods/studio/review flags, invoice/review/month filters, grouping, totals,
pagination and readable source cells. Existing uploads need no source rewrite or
re-upload; payment posting/linking is not implemented. No financial/grant changes.
Real #3 read-only validation: 1,128 payments; September 615 /3,555,130.80 DOP;
one missing-number review entry with explicit invoice reference. These are source
checks only; invoice-vs-payment discrepancies and settlements remain unvalidated.
281 supported PostgreSQL tests passed; SQLite 277 passed/four skips; ten final
focused PG payment tests passed. Frontend lint/build, migration checks and
synthetic browser QA passed. See PHASE_3_3_3_1_DELIVERY.md for limits, evidence and
client checklist. No deployment/push/merge. Acceptance pending for this preview
and prior source display; next is receipt identity discovery and reviewed posting.


## Phase 3.3.3.2 shared payment/routine upload discovery

2026-10-25: client accepted payment preview (D-066), clarifying historical migration
is occasional setup, normally once; ordinary reports maintain the same history
thereafter (D-067). Recorded separate entry points feeding common financial records,
source identities, manual assignments and overlap/review/undo services. No recurring
enriched workbook requirement or separate migration ledger. Prepared
PHASE_3_3_3_2_DISCOVERY.md with concrete acceptance cases for migration→native and
native→migration overlap, pending links and manual preservation. Q-016 asks whether
payment Numero is permanent/company-wide unique and whether one receipt can cover
several invoices. Answers pending; no posting identity/cardinality assumption
implemented. Documentation checks only; runtime/data/grants unchanged. No push,
merge or deployment. Next: answer Q-016 and implement the shared payment structure.


## Phase 3.3.3.2 shared receipts / routine import delivery

2026-10-25: Q-016 answered (D-068). Implemented shared receipts and source/posting/
decision/event history, guarded company/provider/payment-number identity, one
invoice per receipt, several receipts per invoice, exact pending invoice links
in either arrival order and protected undo. Routine Payment imports screen and
strict observed-column CSV preset share the same services with existing-workbook
preparation; initial migration is now secondary setup navigation. Source conflicts
stay pending, independent valid rows proceed and manual channel corrections survive.
Migration 0011 applied only in isolated QA/tests. No real source posted, no grants
changed, no push/merge/deployment. Synthetic browser company #6/import #1 has two
linked receipts with one manual Recurring correction; repeated source plan #2
recognizes them. Real source #3 and its company financial receipts remain untouched.
PostgreSQL 299 supported tests passed; final focused PG18 and SQLite26/2 skips;
frontend lint/build and system/migration checks passed. See
PHASE_3_3_3_2_DELIVERY.md for exact scope, native-format limitation and client tests.
Client acceptance pending. Next: client receipt-processing test, then historical
assignment/provenance decisions and actual native payment export acceptance.

Phase 3.3.3.2 implementation checkpoints: backend `851418d`, frontend `7cfbebb`;
both on `feature/finance-phase-2`. These are local commits only.


## Routine payment XLSX correction

2026-10-25: D-069 corrects developer CSV-only assumption: Alegra_adm arrives as XLSX.
Routine Payment imports now accepts original XLSX directly, detecting one payment
table by observed columns across worksheet names/title rows. No enriched workbook,
Debitos/Ingresos sheets, CSV conversion or manual columns required. Shared receipt
identity/overlap/manual preservation remains intact; no financial source rewrites.
PostgreSQL 305 tests passed; SQLite299/6 skips; six new direct XLSX tests; frontend
lint/build and browser chooser/guidance check passed. Actual #3 read-only reader
check retains 1,128 payments without file errors. No real posting, schema/grant
change, push/merge/deployment. Client retest pending. See PAYMENT_XLSX_CORRECTION.md.

XLSX correction checkpoints: backend `382ce7f`, frontend `f05977e`; both on
`feature/finance-phase-2`, local commits only.


## Native transaction export #4: header detection and visible feedback

2026-10-25: Client's routine payment XLSX #4 was saved but unreadable because native
header labels differ from the prepared workbook. Verified the original read-only;
added explicit native aliases in routine parser v2. Actual source now yields 615
incoming payments totaling 3,555,130.80 DOP plus 67 unsupported outgoing rows retained
outside payment posting. Added prominent preview status, failed-history labels and
permission-guarded re-read of retained failed routine reports into a new immutable
preview. No real posting or source/grant/schema changes. PostgreSQL307 passed;
SQLite301 passed/6 skips; frontend lint/build and synthetic browser re-read passed.
Synthetic QA failed preview #5 / new preview #6 are unposted. Local servers restored
on 3037 / 8027. See PAYMENT_XLSX_CORRECTION.md for source observations, scope and
client test. Real #4 remains unchanged, ready for client re-read; acceptance pending.

Native-header correction checkpoints: backend `72ee773`, frontend `1de092f`,
both local on `feature/finance-phase-2`.


2026-10-25: D-070 records client clarification that native `Tipo de nota débito`
is transaction type: Ingreso = sales/collections, Egreso = organizational purchases.
Confirmed current reader excludes Egreso from incoming totals and posting guard
blocks it from creating receipts. Retained source evidence remains available.
Recorded future purchase-to-bank-debit matching and expense deduplication discovery
in ROADMAP; no new posting, matching, UI or data changes. Documentation-only update;
validated against reader/posting paths and existing native-kind regression test.


## Client daily workflow correction: D-071

2026-10-25: Client finds import-centered navigation and visible synthetic companies
confusing; requests one simple company/report upload page and separate Excel-like
all-record tables with filters, status indicators and edit dialogs. Reviewed current
Finance/Analytics screens and bank/sale/receipt API boundaries. Confirmed absence
of a complete operational bank-classification editor and cross-import workspace;
this requires bringing forward Phase 3.4.2/4 foundation, not cosmetic relabelling.
Added DAILY_WORKSPACE_PLAN.md with proposed UX-1–4 sequence, field editability,
manual-create/void permission recommendations and fixture-isolation safeguards.
Q-017 daily file inventory asked, pending. No UI, database, grant or real-record
changes. Documentation checked; no application tests warranted. Next: record file
inventory and implement workspace in bounded deliveries before September migration
certification, reusing existing import/identity/audit protections.


Q-017 answer: Dominican routine inventory is three uploads, combined bank debit/
credit + Alegra transactions + Alegra invoices/items. Updated workspace/roadmap;
four operational table tabs do not imply four files. Existing Spain source policy
remains unchanged. Next delivery can proceed with the Dominican selector contract.


2026-10-25: D-072 further simplifies the proposed workspace to three primary tabs
(Bank debits, Bank credits, Invoices). Both Alegra sources enrich one invoice table;
invoice dialog exposes items and individual linked payment method/studio corrections.
Q-018 explicitly confirms amounts/numbers/client facts are read-only; later reports
and source-change review supply changes. Updated DAILY_WORKSPACE_PLAN.md, decisions,
discovery and workflows; proposed studio inheritance/manual override and unlinked-
payment review safeguards are documented, not delivered. Documentation-only; no
application tests, source/data/grant changes, push or deployment. Implementation
of the simplified workspace remains next.


## Daily workspace UI delivery (D-071/D-072)

2026-10-25 client timezone: implemented Records as finance landing with three tabs,
company/filter/sort/pagination/full-query amounts and original evidence. Added one
Upload page for the three Dominican report types, source range/count/preview,
existing service confirmation and secondary history. Invoice dialogs show items
and individual payment method/studio edits; audited studio override/inheritance is
the only added assignment capability. Read-only source facts protected; old import
review/undo URLs remain usable via exact batch links. No company cards, schema/data
migration, real posting, source rewrite or grants changed. Test-company entities
remain in isolated QA without deleting/moving real uploaded reports.

PostgreSQL313 passed; final focusedPG50 passed; SQLite307/6 skips; frontend lint/
build and Django/migration checks passed. Browser synthetic invoice300/two payments,
studio-inheritance save preserving Recurring, source evidence, saved-source native
confirmation and unlinked-payment access verified. Synthetic company6 now has four
receipts after committing synthetic preview6 (101/102 unlinked + prior990001/990002).
Real report4 unchanged/unposted. See DAILY_WORKSPACE_DELIVERY.md for exact scope,
limits and client tests. Acceptance pending. Bank classification/manual cash/create-
void services, full pending queue/fixture isolation and historical certification
remain next bounded deliveries; reconciliation/results/release are not delivered.

Daily workspace checkpoints: backend `77cba6a`, frontend `356cdbc`, local on
`feature/finance-phase-2`. Local QA backend8027/frontend3037 restored after build.


## Bank debit/credit classification and simpler import label

2026-10-26: first workspace accepted by client (“perfect, it worked”). Client asked
for bank editing and clearer meaning of the advanced link, then authorized continue.
Implemented optional BankMovementClassification (migration0012) and audited scoped
bank edit/options/detail services. Records now edits description, categories, studio/
administration, method/terminal, movement kind, expense month or operation date and
recognition separately from reconciliation. Source facts/identity protected; existing
imports/review/undo reused and edited assignments survive overlap/source corrections.
Import details replaces the verbose label. PostgreSQL322 passed; SQLite316/6 skips;
lint/build/system/migration checks passed. Isolated QA0012 applied; synthetic company6
account5 /movements354credit,355debit tested with no real posting/source/grant changes.
Browser caught date/month-control persistence issue; replaced with validated explicit
text fields and verified saved date/month via read-back. See BANK_CLASSIFICATION_DELIVERY.md.
Client acceptance pending. Next remains manual/cash/provenance/migration and later
reconciliation/results; no production schema migration, release, push or merge.

Bank classification checkpoints: backend `11b81ab`, frontend `6566acd`; local
`feature/finance-phase-2`. QA frontend3037/backend8027 restored after final checks.

2026-10-26 follow-up: client found mandatory bank edit comments too burdensome.
Made routine bank classification comments optional while preserving audit/revisions,
permissions and source-correction/undo reason requirements. Added bilingual movement
kind examples. Focused tests28 passed/2 PostgreSQL-only skips; frontend lint/build
passed. See BANK_CLASSIFICATION_DELIVERY.md. Client acceptance pending.

2026-10-26: client corrected concept: categories/subcategories belong only to debit
expenses. Removed credit category UI/filter/options; reject credit assignments in API.
Added missing terminal recognition to new posting plus explicit audited catch-up for
existing credits, respecting account/studio scope, manual conflicts and review locks.
PostgreSQL44 passed; SQLite42/2 skips; lint/build passed. Synthetic browser verified
new automatic mapping and catch-up of1 older credit. No real financial records changed.
See BANK_CLASSIFICATION_DELIVERY.md. Client acceptance pending; branches remain local.

2026-10-26: client requested a compact bank dialog and a reliable processed flag.
Removed persistent source/missing-data alerts, moved source details to header info
icon, added live required-field markers. Reviewed now requires complete applicable
assignments in UI/API; partial work saves, removing required data clears review.
Legacy incomplete flags appear in Not reviewed queue. PostgreSQL46 passed; SQLite44/
2 skips; lint/build passed. Synthetic browser verified source icon, partial/complete
saves, automatic uncheck and queue exclusion. See BANK_CLASSIFICATION_DELIVERY.md.
Client acceptance pending; no production release or real-data changes.

2026-10-26: client simplified movement kinds to debit Expense/Internal/Refund and
credit Income/Internal/Refund-reimbursement/Extraordinary. Added unreviewed direction
defaults on posting, API/menu restrictions and legacy-compatible presentation/audit.
Migration0013 choices metadata applied only isolated QA/tests. PG50 passed; lint/build/
migration-drift checks passed; browser lists verified. Invoice studio comes from
invoice cost-center mappings; linked payments inherit it. Client asked about a reset:
recommended an isolated clean dataset, no reset performed. See BANK_CLASSIFICATION_DELIVERY.md.

2026-10-26: client accepted simplified types and requested grouped monetary displays
(e.g.2,680,750.98). Added one decimal-string display formatter throughout finance
records/dialogs/imports/source details/migration/config balances/fee previews, with
2 decimals and comma grouping independent of UI language. No API/storage/calculation/
identity changes; raw report evidence remains intact. Numeric setup inputs retain
raw values with formatted helper previews. Client agrees to keep developing/tests
before reset; ROADMAP.md now defines a clean-replay checkpoint after the first full
imports→classification→reconciliation→monthly-result workflow and before migration
certification/rollout. No reset performed. Validation details follow delivery checks.

Monetary display checks completed: 14 formatter checks, lint (existing unrelated
warnings) and production build passed; browser synthetic358 verified grouped amount/
balance/total/header/source fields. No backend behavior/schema changes. Details in
BANK_CLASSIFICATION_DELIVERY.md; reset checkpoint in ROADMAP.md. Local QA restored.

2026-10-26: client explicitly requested immediate reset for an August2026-only replay,
overriding D-078 timing. Completed all finance transactional/import data reset in
isolated local QA, after verified full DB/source-blob backup at .local-backups/
finance-reset-20261026T113558 (outside Git).358 bank movements/443 invoices/619 receipts
and all preview/history rows removed; all22 scoped tables empty.56 other/configuration
models verified unchanged by hashes, foreign keys valid,12 empty-workspace API checks
passed and browser confirmed. Companies/accounts/terminals/categories/mappings/policies/
users/permissions/non-finance data retained; sequences retained, ledger tokens advanced.
Backend8027 restored, frontend3037 running. No reset of production or analytics. Next:
client August workbook preview then routine report replay in same company. Historical
bank migration posting remains pending. See BANK_CLASSIFICATION_DELIVERY.md.

2026-10-26: client uploaded August–September1 workbook but could not import. Delivered
historical bank bridge and simpler all-date debit/credit screen with optional filters,
explicit bank-origin selection and existing posting/review/undo. Preserves source/manual
assignments, conservative overlap matching and cross-account/stale-plan safeguards;
explicit preview copy supports choosing the configured company without changing the
original. 271 finance PostgreSQL tests, frontend lint/build and migration-drift check
passed; synthetic browser two-row posting/classifications/reopen verified, fixture then
cleaned. Real preview6 remains unchanged/unposted (327 rows), bank ledger empty for
client replay. Migrations0014/15 applied only local QA/tests after verified full backup.
Local8027/3037 restored. Cash/manual ledger, reconciliation/results/certification remain
pending; client still selects correct company and confirms bank origin. See
HISTORICAL_BANK_POSTING_DELIVERY.md. No production release; client acceptance pending.

2026-10-26: client reports missing Alegra migration and confusing bank flags/fields.
Added named Alegra worksheet adapter, explicit all-date invoice/payment preparation
through existing posting services, workbook lineage migration0016 and numerical
representation normalization for XLSX/CSV invoice overlap. Historical screen now has
bank vs Alegra tabs; bank table prioritizes review, debit receipt fields hidden by
recommended default pending optional feedback. No review/reconciliation flags changed.
Client had posted322 bank rows; browser prepared only invoice9/payment9 from workbook8
(company1),744 invoices/746 payments, no real sales/receipt posting. Full source backup
preceded QA schema change.276 PostgreSQL finance tests, lint/build and drift checks
passed. Browser verified counts, invoice plan and expense-focused editor. See
HISTORICAL_ALEGRA_DELIVERY.md. No reset or production release; acceptance pending.

2026-10-26: client confirms "i think all is correct" after testing the historical
Alegra workflow and bank UI corrections. Mark this delivery accepted (D-082), including
the simpler debit fields and review-status presentation. No additional financial
posting, reset, production release or claim of fully certified history follows from
this message. Next acceptance exercise: routine September bank/Alegra reports in the
same company/account, checking overlapping September1 entries, duplicate prevention,
preserved manual assignments, split payments and pending source-change reviews.

2026-10-26: Mac restart removed the temporary working QA database/settings. Restored
the latest saved backup into a new persistent .local-finance working database, verified
integrity, applied0016 and restarted8027/3037. Login, finance API and frontend HTTP200
verified; same QA password verified/upgraded from legacy test hash without access
changes.322 bank movements and workbook previews restored; later Alegra test postings
were absent from that snapshot and must be repeated before September overlap tests.
Prepared Alegra previews only, no financial posting/reset. Added a persistent startup
launcher and LOCAL_TEST_RUNTIME.md; normal database/env and saved backup unchanged.

2026-10-27: read-only client September overlap audit completed against a consistent
private DB copy. Routine bank batch20 has175 rows:161 created,4 historical links,
10 pending. All14 September1 source occurrences remain represented by the14 existing
historical rows; no new overlap-day movement. Full period175 ledger occurrences and
credit/debit totals match report. All322 historical classifications and sources match
pre-import audit baselines exactly. Pending rows expose description-whitespace false
conflicts and weak reused-terminal candidates; equal6,800 credits need distinct balance
evidence. No decisions or data changed, no code fix/complete replay acceptance claimed.
No new routine Alegra reports are present yet; historical744 invoices/745 receipts only.
See SEPTEMBER_OVERLAP_AUDIT.md for evidence, limitations and recommended next changes.

2026-10-27: D-083 general money/cash foundation implemented locally. Records presents
Expenses/Income/Invoices; manual bank/cash creation, audited financial edits and
logical voids reuse account/studio/sensitive controls. General cash setup remains
explicit with unknown opening balance. Historical explicit Efectivo credits have
a separate idempotent cash preview/import, expenses default bank. Manual bank
statement overlaps require review. Fresh285 PostgreSQL tests and frontend lint/build
passed; schema0017 applied after verified backup, all legacy financial values intact.
Browser created only company1 cash account6 and inspected workbook8:4 new cash
receipts totaling26,860.00 DOP, unposted. Existing483 movements/744 invoices/745
payments and pending bank reviews unchanged. Client acceptance, closures, balances,
paired transfers, cash migration undo/corrections and monthly results remain pending.
See GENERAL_MONEY_LEDGER_DELIVERY.md. No reset, production release, push or merge.

2026-10-27: client reports document agreement and successful manual entries. D-083
general money/cash workflow accepted (D-084). Began daily closures discovery and
recorded staged comparison/allocation/exception plan in DAILY_CLOSURES_PLAN.md.
Two business confirmations remain: table presentation and multi-day deposit splitting.
Retain BR-040 rounding rule; initial redundant tolerance question withdrawn. Existing
models have no explicit financial reconciliation allocation ledger yet. No code/data
mutation, client entry cleanup, reset, release or independent certification performed.

2026-10-27: client clarifies monthly/all-days closure layout and declines deposit
splitting (D-085). Delivered read-only DR monthly per-method comparison and daily/
cumulative/evidence dialogs with optional studio scope, effective fee estimates,
review queues and explicit exclusions. Expected collections sum posted Alegra
payments once; invoice warnings remain visible without erasing valid payments.
No confirmation/reconciliation writes, deposit split, schema change, reset or
production release.293 PostgreSQL finance tests and frontend lint/build passed;
client acceptance pending. See MONTHLY_CLOSURES_DELIVERY.md. Spain Mindbody comparison,
explicit confirmations, verified balances and monthly results remain later work.
Browser follow-up: verified monthly/daily/source views and independent actual-source
filter. All33 finance table hashes unchanged across read-only verification, including
client manual entries;493 movements/744 invoices/745 payments remain. Shared flex
layout min-width corrected and route gate reuses existing financial-account access.

2026-10-27 D-086: client requests selectable month navigation and a quieter daily
table. Replaced native month input with localized month/year dropdowns and adjacent
month arrows. Removed running accumulated-difference column and duplicate total;
retained daily differences and one final monthly difference. UI-only, no backend
calculation/schema/data change. Validation and local commits recorded with delivery.

2026-10-27 D-087 operational release increment: V1 is DR operations only; Spain is
V2, with Financial Analytics after V2. Implemented comparison-only whitespace/strong
balance bank identity and ranked candidates; same-file replay in an isolated copy
linked173 existing rows, held2 debit identities and created0 movements, preserving
all493 sources/classifications. Actual batch20 still has10 saved pending decisions;
8 now have compatible unchanged candidates. No real import decisions were resolved.
Added audited company/day/method checks/reopen with existing reconcile permission,
nonzero-difference reasons, fresh-evidence/revision protection and dynamic Needs recheck
on changed support/fees. These are operational checks, not month locks, balancing
entries or mutations to individual reconciled flags. Added cash migration undo/restore
previews with source-ID retention, audit, ownership/scope/revision protection, checked/
edited/linked protections and restore overlap detection. Full304 PostgreSQL tests,
frontend lint/build, migration drift and whitespace checks passed.0018 applied to
local QA after private integrity-checked backup; all33 legacy finance table hashes
match after schema and browser verification. Browser verified exact-day optional
reason, nonzero-day disabled confirm without reason and cash recovery preview4eligible.
No real checks, cash recovery, source/assignment changes, reset, grants, push/merge or
production deployment. New check/event tables remain empty for client testing. Routine
September Alegra invoice/payment reports are still absent; September14–30 bank upload,
remaining identity reviews, client acceptance and real-cycle/production rehearsal
remain release gates. See DR_OPERATIONAL_RELEASE.md for scope, tests and cutover plan.

2026-10-27 closure history presentation: client confirms operational checks work.
Reopen history entries now show only action, actor and timestamp; the corresponding
check entry retains its comment. Stored audit events and financial data are unchanged.
Follow-up: display the returned history entries chronologically, with the first action
at the top and subsequent check/reopen actions below. API ordering and audit data remain
unchanged.

2026-10-27 operational access follow-up: added seven API regression tests for viewer
versus reconciler, each required visibility capability, live site/studio restrictions,
cross-company IDs, inherited group capability, inactive company/user and feature off.
Denied reads/writes preserve checks/events and hide review notes. All20 closure,
operational-check and new access tests passed in disposable PostgreSQL. No working
user/group permissions, financial records or schema changed. Documented the tested
matrix and real-partner acceptance in OPERATIONAL_ACCESS_VALIDATION.md. Real September
reports, remaining identity decisions, full-period comparison and cutover rehearsal
remain pending; asked client for available routine report upload names/numbers.

2026-10-27 second September bank overlap investigation: client uploaded bank21,
September14–30. Read-only audit confirms53 correct overlap links,32 new movements,
85 pending (50 credits/35 debits), all pending on16–30 with only different-day
candidates. Popular serial reuse causes all50 credit holds, including44 AZUL; generic
reference1 additionally causes26 debit holds. Existing v3 strong-match preference
does not prevent weak identifier-only candidates for genuinely new transactions.
Daily upload lacks direct review controls; older BankPostingPanel contains them.
Recorded source examples, counts and safe correction recommendation in
SEPTEMBER_SECOND_OVERLAP_AUDIT.md. No code/decision/data mutation in this investigation.

2026-10-27 D-088 delivery: implemented primary date/amount/description/balance matching,
Popular serial/generic reference guards, distinct balance handling, metadata/occurrence
review safeguards and v4 preview tokens. Added pending-only queue and audited atomic
apply-pending action using existing import/edit/account/sensitive gates. Daily upload
now exposes Review pending with ready-row confirmation and explicit side-by-side
link/create/source-correction decisions; no default candidate/action. Create/link use
standard audit notes; source correction/ignore retain required reasons.322 PostgreSQL
finance tests, changed-file frontend lint, production build and migration drift passed.
In a consistent disposable working-data copy, recovered85 report21 rows, preserving
all525 earlier movements/classifications,1214 invoices,1219 payments and6 checks/8
events. Repeat original CSV recognized170 rows and created0 new movements. Browser
verified preview and protected source-correction dialog without submitting real
decisions. Working report21 retains85 pending; report20 retains8 recognized/2 true
conflicts. Routine Alegra invoice/payment10 now available for full-period acceptance.
See BANK_MATCHING_V4_DELIVERY.md. No working financial writes/reset/grants/push/deploy.

2026-10-28 client reports D-088 recovery worked; audited real saved imports in a
consistent read-only snapshot. Report21 now has117 creations/53 links to170 unique
movements,0 pending;53 overlaps all reuse report20 records. Repeat report22 links the
same170 row-to-movement identities and creates0 movements. Reparsed originals/hash
and all four bank facts match; unique ledger income/expense totals equal the CSV.
No duplicate group includes report21 creations. Repeated-looking September expenses
have different balances. Broader historical scan found one old four-row payroll group
without enough identity metadata to distinguish from source alone; retained unchanged.
Recorded acceptance and limits in SEPTEMBER_BANK_DUPLICATE_ACCEPTANCE.md. Report20
still has10 pending decisions. This audit made no working financial or permission writes.

2026-10-28 record-editor close crash: reproduced expense Close causing TypeError
reading account_name from null. Parent clears the selected record before the MUI exit
transition/detail-reset effect finishes, leaving old detail content rendered briefly.
BankDialog now renders details/enables editing only when the selected record matches
the loaded movement; source/manual child dialogs use the same identity guard. Browser
verified imported expense/income Close returns to the table, nested manual expense/
income Close preserves the parent, and Escape dismisses the manual-expense parent.
No runtime error on these paths; changed-file lint passed. No financial writes or
backend/schema changes. The records screen remains open for client acceptance.

2026-10-28 client accepts editor-close fix; continued DR operational acceptance with
native sales10/payment10. Found138 false September1 invoice anomalies caused entirely
by legacy text encoding, plus6 September customer links with the same cause. Added
comparison-only, historical-provenance-gated encoding recognition with complete fact
equality; raw/current source text, amounts/items and manual assignments stay intact.
Added audited recognized-invoice recovery and daily-upload confirmation button;
legacy payment-link refresh is scoped to involved invoice codes. Working138 decisions
and6 links were not applied by the agent. In a consistent disposable copy, recovery
clears138 decisions and exactly6 September links; unrelated August links and all
bank/check records remain unchanged. Both native upload orders and repeats yield611
invoices/654 items/615 payments/4 split invoices,3,555,130.80DOP totals, identical
final links/assignments and0 duplicate creations on repeats.332 PostgreSQL finance
tests, frontend lint/build and migration drift passed. See ALEGRA_SEPTEMBER_ACCEPTANCE.md.
No schema change, financial writes to the working dataset, grants, reset or deployment.


2026-10-28 client accepts Alegra recovery; saved results verified read-only: sales10
470 creations/141 links/0 pending and615 September receipts with no link issue.
Continued DR operational V1 with actionable closure review: record-level issue chips
open filtered evidence, and row numbers open existing bank/cash, invoice or unlinked
payment editors. Linked payments navigate by sale ID with correct invoice provenance.
Save refreshes evidence and monthly/daily/check status without clearing selection;
closing preserves the current queue. Imported facts and existing authorization/audit
rules remain intact. No automatic classifications, new financial formulas or schema.
New PostgreSQL regression verifies filters/provenance, read-only GETs, access denial,
invalid issue rejection and authorized date correction clearing the queue and updating
totals while preserving bank date. Full333-test finance suite passed; frontend lint
(existing unrelated warnings), production build and migration drift passed. Browser
verified missing-date/invoice queues, correct existing editors and Close without
crash. Read-only browser checks made no financial writes to the working dataset.
See CLOSURE_REVIEW_WORKFLOW.md for business behavior and client acceptance steps.
Initial September missing-date queue151; legitimate assignments/full-month comparison,
old bank20 decisions, partner profiles and cutover remain release gates. No working
reset, permission changes, merge, push or deployment. Local backend8027/frontend3037
left running; disposable PostgreSQL stopped. Screenshot evidence saved privately at
/private/tmp/finance-closure-review-queue.png.


2026-10-28 client confirms the actionable closure review workflow worked. Record-level
issue filters and opening/editing/closing supporting records are accepted for this
increment. This confirms the UI workflow, not completion of all September assignments
or agreement of the full month against Excel. Next acceptance step is a representative
DR operating cycle: confirm known operation dates/methods, cash receipts and expenses,
internal movements/refunds, and compare resulting daily/monthly totals with the
client's complete source document. Partner-profile validation and cutover preparation
remain outstanding. No financial records, permissions or deployment state changed.


2026-10-28 client confirms a real daily closure for September21 worked. This accepts
that representative daily cycle; full-month comparison and remaining release gates
remain separate. Client requested Records > Income editor to close automatically
on successful save. Added opt-in closeOnSave to the existing movement editor and
enabled it only for Records income. Refresh still runs after saving; validation,
API failures and stale revisions leave the dialog open with the existing error.
Expense editors and closure evidence editors retain their current behavior. The
nested manual-facts editor already closes its parent on successful save. Changed-
file frontend lint and diff checks passed. Client test: edit a legitimate income
assignment in Records and Save; confirm return to refreshed table and persistence
on reopening. No working financial writes, schema change, reset or deployment.


2026-10-28 client accepts automatic close after saving Records income. Continued
DR V1 readiness with a consistent read-only SQLite snapshot and query_only audit.
September21 Cierre82,025.00 expected/actual is currently Checked; Link4,750.00 also
matches. Cash4,500.00 and transfer6,000.00 expected have no actual receipts assigned
to those method/day combinations. These are next evidence-based validation cases,
not assertions of lost money or instructions to create balancing entries. September
still has144 missing operation dates,127 debits needing classification and10 saved
bank20 decisions; sales/payment pending decisions remain0. Recorded current scope,
configuration, queue denominators and next cash/transfer/expense tests in
DR_V1_ACCEPTANCE_STATUS.md. Updated stale finance README handover to current delivery
and accepted tests, retaining historical document index. No application code or
working financial/profile data changed. No new regression run needed for docs/audit;
existing333-test/lint/build evidence remains linked. No merge/push/deployment/reset.


2026-10-28 client confirms completing cash/transfer/expense tests. Read-only snapshot
confirms all September21 method totals match (Cierre82,025.00,transfer6,000.00,
cash4,500.00,Link4,750.00); Cierre/cash Checked,other methods Open. Client requests
easier date entry. Replaced free-text income assignment date with native calendar
input; extracted shared localized MonthSelector from Closures and reused it for
expense assignment and manual expense create/edit. Preserved blank periods, required
markers/edit permission gates, ISO payloads and original bank dates. Browser checked
empty imported period, month selection/previous arrow, unsaved close and native
calendar popup without writing any client records. Changed-file lint passed; frontend
production build verification recorded below. No backend code/schema/data changes.
Updated DR_V1_ACCEPTANCE_STATUS.md with accepted tests, refreshed evidence and four
remaining release stages; first-step core operations implemented, full-month/edge-case/
profile acceptance and production cutover/release remain. No Spain/analytics scope,
reset, grant, merge, push or deployment.

Validation complete: changed-file frontend lint and optimized production build passed.
Browser also verified shared Closures selector changes September to August and rolls
January2026 back to December2025. No client assignment was saved during these checks.
Frontend restarted on3037; existing backend8027 retained. UI screenshots:
/private/tmp/finance-expense-month-selector.png and
/private/tmp/finance-income-date-picker.png. September closures left ready for client.


2026-10-28 continued release preparation after date-selector delivery. Requested owner
historical cutoff/routine start and intended launch group capability matrix (pending).
Performed consistent local SQLite backup/restore in a private directory; integrity/FK
checks,80 full-table row/schema digests and8 read-only API response hashes match.
Only restored copies received synthetic internal/refund/extraordinary credits and
cash expense: collections unchanged, retries reuse IDs, conflicting retries409,
expense period preserved and void audited without deletion. A separate restored
copy passed18 viewer/operator/group-reconciler/scope/revocation/disabled access
scenarios; denied requests left money/classification/check audit unchanged. Working
database, original backup and actual user grants untouched. Evidence/scripts retained
under .local-backups/dr-v1-restore-20261028T162036Z with private permissions.
Documented concrete staging/cutover/backup/recovery runbook, including verified
Procfile automatic migration, production engine/flag/frontend target concerns and
prohibition on copying QA IDs/database into production. Local rehearsal explicitly
not production PostgreSQL restore certification. Existing333-test regression remains;
no application code changed and no redundant suite rerun. Full-month review, real
partner acceptance, owner cutoff/access decisions and production rehearsal/release
remain open. No reset, merge, push or deployment.


2026-10-28 D-090: owner explicitly requests fresh local finance reset, supervised
Jan1–Aug31 historical baseline then September routine bank/Alegra/manual replay.
Added immutable MigrationImportBatch.supervised flag (0019,existing/API defaultfalse),
explicit historical-upload checkbox defaulttrue/badge and preserved flag on preview
copy. Complete historical bank/cash assignments now Reviewed despite missing/false
legacy checkbox. Supervised historical Alegra resolved assignment ambiguity accepted;
unknown fields/genuine studio conflicts, source/link/amount validation retained.
Routine imports unchanged. Selected company now carries into Initial setup.7 new
PostgreSQL tests cover bank/cash/supervised versus unsupervised Alegra and genuine
studio conflict;340-test full suite passed, frontend lint/build and drift passed.
Stopped servers, made consistent full private SQLite backup, rehearsed reset on a
copy, verified working table hashes still matched the backup, then applied0019/reset.
24 finance transaction/import/check tables empty; all55 other application/config/
access/analytics tables unchanged by full-row hash; integrity/FK checks passed.
Removed612 movements,1,214 invoices,1,219 receipts and9 checks plus associated source/
decision/event history; all original state retained in private backup. Evidence/script:
.local-backups/before-january-august-reset-20261028T165016Z/. No production/reset of
analytics/configuration/users/grants or external workbooks. Browser confirms company1
migration history empty and supervision selected; replacement workbook not yet supplied.
Updated handover/release/status/cutover docs so prior queues and checks are historical.
Local backend8027/frontend3037 restarted; test PostgreSQL stopped. Screenshot:
/private/tmp/finance-supervised-reset-ready.png. No merge, push or deployment.


2026-10-28 owner imported Jan–Aug supervised workbook (migration9/sales11/payments11)
and reports linkage warnings. Read-only exact-invoice comparison:4,881 posted sales,
4,984 receipts,4,849 linked,18 name conflicts,116 waiting and1 cancelled reference.
Waiting116 are114 source invoices with genuinely blank totals (Feb6–12,120 item rows;
all quantity/price/discount arithmetic agrees with552,680.00 of receipts) plus2
receipts against Por cobrar B0200001144,1,200.00 invoice versus6,800.00 received.
Name cases:12 generic-consumer expansions,1 abbreviated surname,4 actual different
names/equal totals,1 different names/amount (B0200002104). Further5 amount/status cases
and21 invalid payment source rows (16missing IDs/4duplicate-number rows/1MEDIAS)
are documented in SUPERVISED_BASELINE_LINK_AUDIT.md. Requested owner payer-name policy.
Prepared/verified five-sheet review workbook with exact source rows and independent
item arithmetic; no client workbook, financial record, link or app logic changed.
Private evidence .local-backups/supervised-baseline-link-audit-20261028/. No reset,
permissions change, source-fact rewriting, merge/push/deployment. Consolidation remains
a proposed scoped/audited workflow, not applied identity relaxation.


2026-10-28 D-091: permanent invoice-number/aggregate-payment identity rule, audited
name/difference confirmation and reopen; source-digest invalidation and reconcile
permission gate. Invoice detail includes unlinked candidates; payment review includes
linked warnings. Added0020 payment_link_review; local snapshot/rehearsal/refresh
preserved all source facts/assignments/counts, updated3 warnings, repeat0. No financial
exceptions accepted.350 finance PostgreSQL tests and16 final workspace/matching tests
passed; changed frontend lint/build passed. Browser name/amount comparison verified.
See INVOICE_PAYMENT_REVIEW.md for business logic, limitations and owner test cases.


2026-10-28 D-092: owner authorizes clearer rejected-source review, then backup/reset
for a complete replay. Added rejected invoice filter/search, explicit missing totals
and source rows to daily/historical invoice processing; payment waiting diagnostics
identify invalid posted invoice evidence. No source amount synthesis.352 PostgreSQL
finance tests, changed frontend lint/build passed; browser verified B0200000880 before
reset. Full private snapshot/rehearsal verified; local reset cleared24 financial
tables and retained55 other tables unchanged; integrity/FK passed. Removed2,351
movements,4,881 invoices,4,984 receipts plus imports/history. No corrected February
source supplied, so original totals remain for owner correction before replay.
See CLEAN_REPLAY_2026.md; backend8027/frontend3037 restarted. No merge/push/deploy.


2026-10-28 D-093: traced migrations10/11 April23:14 invoices/16items valid date46135
→2026-04-23. Alegra_adm2268–2281 lack Numero cells, not bad dates. Invoice imports
12/13 partial_undo/undone reversed46, including14April23. Added reviewed newer-source
date-only correction with exact other-fact/status agreement, reason, stale/reconcile/
access gates and before/after audit; preserves assignments and original preview/file.
Added reprepare invoice preview after undo, reusing payment batch and idempotent
unposted preview.357 finance PostgreSQL tests,5 final guards tests, frontend lint/build
passed. Copy recovery preserved all existing evidence, produced4,949unchanged+46new+
2invalid; no actual working recovery/source edits or reset. Missing real payment IDs
remain owner input. Browser verified recovery control. See INVOICE_DATE_RECOVERY.md.


2026-10-28 D-094: client rejects mandatory reupload solely for missing payment number.
Added audited explicit identity create/link for otherwise complete source rows, internal
manual identity with raw source number blank, duplicate occurrence confirmation,
future numbered alias/overlap review, stale/permission/invalid-field guards, filtering
and shared historical/routine UI. No schema/source rewrite or actual working acceptance.
365 finance PostgreSQL tests and17 final identity/closure tests passed; lint/build
passed. Disposable copy accepted/linked all14April23 rows,4,984→4,998 receipts, keeping
all existing facts/assignments/bank/invoices unchanged. Browser checked first identity
dialog without confirmation. Source-ID reupload demand superseded; see PAYMENT_IDENTITY_REVIEW.md.

2026-10-29 D-095: client requests supervised migration completion plus operational
review locks and separated routine/migration/edit/reopen/configuration permissions.
Implemented invoice/payment reviewed fields, essential-field completion, audited
invoice/payment-group and movement review/reopen, API edit/source-correction/undo
locks, independent migration import checks including derived batches, editor day
check and privileged day reopen, status filters, read-only dialogs and permission UI.
Legacy reconcile capability remains stored for compatibility and is removed from
operational permission controls. Optional comments remain optional for ordinary
classification; source exceptions retain required reasons.

375 finance PostgreSQL tests passed; frontend lint/production build passed. Final
workspace filtering also passed alongside45 loadable core/workspace checks. The full
core_data discovery has an existing import error in core_data/tests.py (`Center` no
longer exists); confirmed the same import is present in HEAD. This unrelated legacy
suite error is not treated as a successful whole-project test run.

Local QA database consistently backed up to private review-workflow-20261029 before
migration/application. Rehearsed first, then applied0021 migrations and explicit
supervised-review upgrade for company1/actor1.4,739 of4,995active invoices and4,747
of5,000payments reviewed;256invoices/253payments remain pending for essential
operational/payment/cancellation issues.1,773of2,351movements reviewed;578pending
lack essential assignments. All source records/IDs remain unchanged (including46
inactive historical invoices); original amounts/dates/customer names untouched.
No reset and no permission grants. Existing test user can manage access; new
migration/reopen grants startfalse. Browser verified historicalB0200004532 and its
payment openread-only and table showsReviewed. Local backend8027/frontend3037
running; changes remain uncommitted on feature/finance-phase-2 for client acceptance.
September comparison, real partner grants and production cutover remain release gates.

2026-10-29 — Records UI refinement requested by client: Expenses is now the initial
tab when selecting a company (invoice-only viewers retain their authorized fallback).
Expense/income tables show the requested operational columns, compact green-reviewed
and amber-pending status icons, and one action column for edit/open plus original
information. Long descriptions use two lines with the full text available on hover.
Account/origin filters and existing detail/source dialogs remain available. Income
terminal mapping moved into More actions (three dots); no automatic mapping action
was performed during UI verification. Shared workspace pagination now distinguishes
page count from item count: Page X of Y · N items, using the API default15rows/page.
No finance data, review rules, or permissions changed in this UI increment.
Verification for this UI increment: frontend lint and production build passed. Browser
confirmed Expenses initial selection, requested income/expense column order, reviewed
and pending accessible icon labels, reviewed record open behavior, original-information
icon dialog, terminal mapping in the three-dot menu (not executed), and income footer
"Page1of81 ·1,214items". Local frontend3037/backend8027 remain running. No commit/push.

2026-10-29 — Owner reports reversed expense description columns. Investigation found
the historical Debitos header mapping itself was inverted: Concepto is bank text;
Descripción Original is the business description. Corrected reader v2, interpretation
of retained v1 previews, and prepared an audited idempotent repair for derived bank
previews/ledger entries. UI labels changed to Bank concept / Description (English),
Concepto bancario / Descripción (Spanish), including dialogs. See
EXPENSE_DESCRIPTION_MAPPING.md. Original workbook bytes/raw cells stay retained.

Local application of the description correction: private consistent backup and
rehearsal in expense-description-fix-20261029;1,137preview rows and1,137expense
movements corrected with per-row/per-movement audit. Verified all other movement
source/classification fields, all income descriptions, all invoices and payments
unchanged. A second apply was a no-op. No reset or reupload required. Frontend lint
and production build passed. Local frontend3037/backend8027 running for acceptance.
Final verification:380finance PostgreSQL tests passed, including literal workbook
header meaning, audited/idempotent repair, dry-run rollback, preservation of later
manual edits and strong/missing-balance bank overlap rules. Browser verified corrected
expense row values. Changes remain uncommitted on feature/finance-phase-2.

2026-10-29 — Import details crash: reproduced Records → original report information
→ Import details. Bank import page referenced an undefined `batch` in its original
file download permission check; the selected import is named `selected`. Corrected
the reference while preserving routine-versus-migration download permission checks.
Explicit ESLint no-undef validation (ES6 environment) passed on bank/sales/payment
import pages. No backend or financial-data changes. Browser confirmed batch24 import
metadata, processing decisions and source rows render after the correction.
Browser verification completed from both Expenses and Income source dialogs: Import
details opens batch24 successfully, without the undefined-variable runtime error.
Changes remain uncommitted; local app stays running. No data changes.

2026-10-29 — Owner asks about MVP release after current September uploads. Read-only
snapshot audit confirms bank25/26 totals175creations then117creations/53overlaplinks,
no pending import decisions and no identical active September movement groups under
the configured date/amount/description/balance comparison. Sales15has611invoices;
payments14has615linkedreceipts, four split invoices, equal3,555,130.80DOP aggregate
and zero per-invoice differences.67excluded payment rows are Egreso, not sales.
Routine classification/review remains pending (162income dates,125expenses needing
classification;0Septemberdays checked). Recorded controlled DR-MVP recommendation,
representative-day acceptance and production backup/config/access/cutover gates in
DR_V1_RELEASE_READINESS_20261029.md. Updated stale document entry points. No data,
permissions, commits, merge, push or deployment changed by this readiness assessment.

2026-10-29 — Owner confirms testing several operating days successfully and explicitly
authorizes committing current code, merging and pushing the finance branch in both
repositories. Remote main checked before merge: no remote-only changes (backend84 /
frontend50 existing development commits ahead before this final increment). Release
publishes application code, schema migrations and handover documentation only. Local
QA transactions/configuration/database files, original reports, credentials, private
backups and user-owned exports/ are excluded. Production configuration-only transfer,
backup/restore verification and original-report initialization are separate remaining
cutover tasks. A Git push is not evidence of completed hosting deployment or live
production acceptance. Last full finance suite380passed; frontend build/lint passed,
with the later Import details fix additionally browser-verified from both entry points
and explicit no-undef lint on all three report pages.


2026-11-15 — Spain V2 Step 1 implemented on feature/finance-spain-v2 in both
repositories, uncommitted; owner testing pending. Added preserve-only initial
Mindbody aliases for Spain and audited Caixa ON/DDMM operation dates within seven
preceding calendar days, preserving manual/reviewed assignments. 427 PostgreSQL
finance tests passed, frontend changed-file lint and setup-dialog browser checks
passed, no migration drift. Actual-source disposable rehearsal: 94 new movements,
45 inferred dates, then 94 unchanged/zero creations on repeat. No working financial
data or permissions changed. See SPAIN_V2_IMPLEMENTATION.md for tests and limits.
Wait for explicit owner acceptance/commit/progression before Step 2.


2026-11-15 — Owner accepts Step 1 by directing continuation. Step 2 implemented,
uncommitted: Spain Records reads latest completed Mindbody report groups directly
from Analytics, with separate audited Finance overrides/review locks and stale tokens.
No duplicate routine upload or stored collections projection. Completed source
corrections and unchanged repeats preserve assignments while exposing pending source
changes/history.439 PostgreSQL finance tests passed, final12 targeted cases passed;
frontend changed-file lint and isolated production build passed. October sample
loaded through the existing importer into local QA ES only after backup/migration:
107 sales/116 items/EUR8,534.25. Disposable repeat-import/override rehearsal passed;
browser confirmed table/detail/history/close. See SPAIN_MINDBODY_BRIDGE.md for exact
limits, permissions, source-selection assumptions and owner tests. No production
changes or commits/pushes. Await owner testing and explicit commit/progression.


2026-11-15 — Owner accepts Step 2 by directing continuation. Step 3 implemented,
uncommitted: Spain/EUR monthly/daily closures use source-linked Mindbody payments,
Caixa operation dates and independently registered cash receipts. Reuses audited
check/reopen/stale-evidence workflow and existing access scopes; supporting source
sales open the Mindbody dialog.448 PostgreSQL finance tests passed; frontend lint
and isolated production build passed; no schema drift. Browser verified October
Card6692.60 expected/6732.09 actual/+39.49 and Cash1841.65 expected/0.00 actual,
daily rows and source drill-through. No working transactions/checks changed by this
increment. See SPAIN_CLOSURES.md for owner tests and provisional coverage limits.
Await owner feedback; no commits/pushes/deployment or Step 4 implementation.


2026-11-15 — Owner accepts Step 3 and requires Spain historical workbook migration
before release. Step 4 in progress. Found real split-method sale301 in existing April
export:165.00 single item/160.00Card/5.00Cash; loaded via existing Analytics importer
into backed-up local QA ES. Added native-import split revision/repeat and synthetic
refund-safety/fee-reimbursement/cash-deposit exception tests.23 targeted PostgreSQL
cases passed; no schema drift. No real refund rows in supplied April/October exports.
Historical workbook is not yet identified in uploads; parser/account-origin rules
must await actual structure. See SPAIN_EXCEPTION_VALIDATION.md. Step 4 is not complete;
Step 5 has not begun. No commits/pushes/production changes.


2026-11-15 — Received Spain historical workbook Ingresos_Egresos_ES.xlsx and inspected
it read-only.588 movement rows:359 expenses/229 incomes. Critical cash labels describe
actual bank deposits/transfers; do not route those automatically to cash accounts.
All94 supplied Caixa September–October rows match date/amount/concept, while workbook
income rows86–88 have suspected month/day errors. Missing studios/classifications/
expense months and lookup formula errors recorded in SPAIN_EXCEPTION_VALIDATION.md.
Asked owner origin/default/date questions before implementing financial posting.
No file edits, migration imports, financial writes, commits or production changes.


2026-11-16 — Owner confirms cash recorded only when banked, future individual cash
receipts, default Estepona for blank locations, unclassified expenses pending, and
three date corrections. Local services restarted and verified. Implemented Spain
EUR migration reader/default studio selection, bank-origin cash deposit treatment,
approved corrections with raw-cell retention, bank-only UI and safe Caixa historical
overlap reuse. Saved preview12 only; working financial ledger not posted. Disposable
rehearsal588rows ->494new/84linked/10pending without duplicates.459 PostgreSQL finance
regressions passed before final refinements; final22 migration/bank cases and frontend
lint/build passed. QA Spain category catalog is empty; configure it before preparing
import to preserve already-classified categories. See SPAIN_HISTORICAL_MIGRATION.md.
Owner testing/refund-source limitation remain; no commits/pushes/production changes.


2026-11-16 — Owner migrated Spain preview12; audited bank posting29/21 read-only.
359 expenses/EUR233,760.79 and229 incomes/EUR233,761.52 match all588 source facts and
occurrences exactly; no extra/missing bank entries.494created/84linked/10pending;
created/linked classifications preserved. Fixed three avoidable ambiguities by
filtering exact transaction facts before uniqueness: now3ready links,4genuine
ambiguities,3cash-deposit kind conflicts remain pending.42 targeted PostgreSQL tests
passed. Also fixed manual account-change editor clearing a compatible studio; saved
cash entry6062 remains unmodified and needs studio/date confirmation. See
SPAIN_MIGRATION_AUDIT_20261116.md. No working financial writes, commits or deployment.

2026-11-16: Owner authorized Spain V2 deployment. Final checks passed:462 finance
PostgreSQL tests,456 SQLite passes/six PG-only skips,18 Analytics import guard tests,
changed-file frontend ESLint, optimized build and no migration drift. Release and
configuration/recovery procedure documented in SPAIN_V2_RELEASE.md. Production
snapshot requested before publication. No local financial data/configuration or
user-owned exports included. Actual deployment outcome recorded separately.

2026-11-16 Spain V2 publication: backend b7b3152 and frontend79cc16b merged/pushed
to main and Railway SUCCESS verified for both exact commits. Finance0022 applied
OK; healthy Gunicorn startup, public login/records200 and protected APIs401 verified.
Production Finance flag/API target correct. Pre-release snapshot listed under
7f104cd9-c6b6-4656-ae1b-b508e4ad1c34; restore not rehearsed. Existing production
configuration/records/grants preserved. Owner production setup and business smoke
tests remain; known refund pending behavior documented. See SPAIN_V2_RELEASE.md.

2026-12-02: owner authorizes Financial Results development after agreeing net sales/
expenses, tax costs below the activity subtotal, manual mixed-rate tax amounts,
payment-month revenue and original-month management restatements. Step1 begins on
isolated feature/finance-results-analytics worktrees. See results/PLAN.md. Recovery
eligibility/opening credits remain explicit configuration questions, not assumptions.
No source mutations, reset, commit or deployment.

### 2026-12-02 — Results Step 2, local owner review pending

Step 1 layout accepted. Added tax-inclusive expense inputs and saved breakdown to imported/manual expense dialogs, using existing audit, scope and review-lock flows. No historical tax backfill. See [Step 2](results/STEP_2_EXPENSE_TAX.md). Results remain illustrative until Step 3. No commits or deployment.

### 2026-12-02 — Results Step 3, owner review pending

Connected monthly company results and aggregate charts to read-only finance APIs. Reuses Alegra payments, Mindbody sales, expense periods, tax inputs and dated fee policies; missing information stays explicit. Tax-credit balances remain Step 4. See [Step 3](results/STEP_3_COMPANY_RESULTS.md). No commit or deployment.

### 2026-12-02 — Results Step 4, owner review pending

Added management tax comparison, optional credit opening and dated purchase-credit assumptions, derived carry-forward, existing movement links and explicit audited adjustments. Opening/eligibility remain unconfirmed; new expense defaults 21% ES / 18% DO do not backfill existing data. See [Step 4](results/STEP_4_TAX_BALANCES.md). No commit or deployment.

## 2026-12-03 — financial results Step 5 (local owner gate)

Studio selector, company gross-sales administration allocation and scoped expense
details are implemented on `feature/finance-results-analytics`. Steps 1–4 accepted;
Step 5 awaits owner tests. No commit/deploy/reset. See
[Step 5 delivery](results/STEP_5_STUDIO_RESULTS.md) for calculation, privacy, synthetic
reference amounts and verification. Detailed tax balances remain hidden and Tax
analysis collapsed by default. Step 6 regression/export/release gates follow.

2026-12-03 owner refinement: studio results explicitly show before-administration
result, gross-sales-weighted administration deduction, then after-administration
result. Pending shared inputs do not hide a known before result. See Step 5 delivery
for reference figures; 45 focused tests passed. Still uncommitted, awaiting owner tests.

## 2026-12-03 — final results checks (no commit)

Owner accepted Step 5 and before/after administration. Final disposable PostgreSQL
finance run passed 528 tests with no skips, including concurrent-read consistency
and reviewed-ledger migration preservation. CSV export completed with existing
export permission and identical report scope; build/lint and browser download passed.
See [final check report](results/STEP_6_FINAL_CHECKS.md). Real-source comparison,
original-transaction refund/reimbursement linking, owner CSV review and explicit
commit/deploy authorization remain open. No production access or data reset.

## 2026-12-06 — one-time historical tax setup

Owner approved historical company tax assumptions: DR sales 0%, expenses 18% as
company tax cost; Spain sales/expenses 21% with offset treatment. A flag-gated,
migration-authorized preview/apply tool preserves imported source facts, explicit
tax inputs and operational reviews. Only schema migration 0026 was applied to the
existing local test DB; company data remains awaiting owner Apply. See
[setup contract and tests](results/HISTORICAL_TAX_SETUP.md). No commit/deploy.

## 2026-12-06 — provisional monthly management figures

Owner approved warnings instead of whole-month blocking, keeping operating activity
tax-exclusive. A read-only management projection now drives statement/charts/details
and default CSV, with company tax assumptions, bank-month fallback and provisional
operating classification. Strict diagnostics remain. No saved review/source fields
are changed. See [current contract](results/PROVISIONAL_MANAGEMENT_RESULTS.md).
Uncommitted; owner tests pending.

## 2026-12-06 — pre-PR navigation and extraordinary details

Primary navigation prioritizes Records, Closures and Financial results; tools/setup
are secondary. Authorized company/month context follows navigation. Extraordinary
flows open scoped records/charts. 550 finance tests passed (8 PostgreSQL-only skips),
builds/lint, synthetic browser QA and read-only local reconciliation passed. No commit,
deployment or production access. [Contract and tests](results/NAVIGATION_AND_EXTRAORDINARY_DETAILS.md).

Owner accepted local functional testing and authorized commit, merge and push on 2026-12-06. Release retains the frontend build flag NEXT_PUBLIC_FINANCE_RESULTS_PREVIEW=1; backend migrations 0024–0026 run through the existing pre-deploy migration command. Local testing data and runtime settings are excluded.
