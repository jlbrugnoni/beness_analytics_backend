# Follow-up interface simplification checkpoint

Requested by the owner after Phase 6.3 review. Implemented locally and accepted
after manual review. Recorded with Phase 6.3 in feature-branch commits. Phase 6.4
has not started. No push, deployment or schema change.

## Everyday workflow

The case dialog has two tabs: Follow-up and Client history. Follow-up shows the
original reason, current monthly category, next contact, latest attendance and
available contact details. Record interaction is the primary action. Assigned
studio/owner are a compact line. Empty contact fields and unavailable actions are
omitted. Assignment is collapsed and only offered for assignment/claim capabilities;
the authoritative scoped context and service continue to validate the actual action.

The interaction form puts result, notes and next contact first. Ordinary results
initially select an authorized schedule/preserve option. Already bought initially
selects purchase review/preserve when permitted, with notes and review date visible.
No default selects closure. Direction, actual contact time and planned/unscheduled
mode remain accessible in a collapsed section. Explicit next-step choices still
use the existing permissions and payload validation. Pending submissions are kept
unchanged and recovered by actor/case with the existing UUID mechanism.

Purchase-reported cases show one short paused notice with review date and Review
purchase. Review opens a focused dialog with imported evidence, optional original
report details and explicit Change review date / Resume actions. Their explanation
and date fields only appear after choosing the action. Finish follow-up opens the
existing closure form directly, with authority, explanations and evidence rules
unchanged. Suggestions and opening dialogs perform no writes. Uncertain original
submissions are restored even though the dialog normally starts closed. Users can
leave an uncertain submission without discarding its stored intent; competing
writes remain disabled until that original intent is confirmed.

Client history groups interactions, last six purchases and last ten attendances.
Detailed opening/current comparison and administrative history are collapsed.
History remains available when the current monthly analysis has no row. Imported
amounts and contact/report history retain their existing independent permissions.

All new labels are English/Spanish. Backend Phase 6.3 workflows and access rules
are unchanged by this simplification. Old Phase 6.3 UI walkthroughs are historical;
use private PRUEBAS_SEGUIMIENTO_SIMPLE_ES.txt for the current concise walkthrough.

## Verification

- 88 frontend tests pass, including defaults that respect authority and never
  automatically select closure. Changed-file lint and diff checks pass.
- Browser: no answer and interested save one real interaction plus next contact;
  already bought saves one real interaction and pauses outreach; changing review
  date retains pause and returns to the short summary.
- History shows saved interactions, and Finish follow-up opens the short existing
  closure form. Imported purchase review still prefills without saving closure.
- Reader sees evidence without record/review/closure write actions.
- Mobile summary width and scrollWidth both 390 pixels; compact summary fits the
  viewport. Viewport override was reset after testing.
- Four new synthetic local scenarios; Ready to contact remains untouched. Original
  records in ten source/user/access tables match the immutable local snapshot.
- Existing Phase 6.3 backend validation: 420 SQLite tests (eight PostgreSQL-only
  skips) and 228 passing private PostgreSQL CRM tests. No backend-code changes were
  needed for simplification.
