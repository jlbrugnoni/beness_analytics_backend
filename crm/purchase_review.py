"""Scoped report details and idempotent acknowledgements for internal reviews."""
from .access import has
from .models import WorkflowReceipt
from .services import Conflict,_fingerprint,_schedule_right,review_reported_purchase


def review_context(request,case,summary,today):
    from .contacts import person
    from .read_models import _selected_studios
    from .workflow import is_shared
    shared=is_shared(case.responsible_studio)
    awaiting=case.status=='awaiting_confirmation'
    active=awaiting and not summary['restriction_active']
    can_manage=active and ((shared or case.assigned_to_id==request.user.pk) and has(request.user,'can_contact_clients') or has(request.user,'can_manage_other_case_activities'))
    report=None
    if case.purchase_reported_at and has(request.user,'can_view_client_interactions'):
        # The case can move studios after the report. The report belongs to the
        # historical studio, not automatically to its current responsible studio.
        event=case.audit_entries.filter(event='awaiting_confirmation').select_related('studio','actor').order_by('-occurred_at','-pk').first()
        if event and event.actor_id==case.purchase_reported_by_id and event.note==case.purchase_report_note and _selected_studios(request).filter(pk=event.studio_id).exists():
            report={'note':case.purchase_report_note,'reported_at':case.purchase_reported_at.isoformat(),
                'reported_by':person(event.actor),'studio':{'id':event.studio_id,'name':event.studio.name}}
    return {'awaiting_confirmation':awaiting,'review_date':case.review_date.isoformat() if awaiting and case.review_date else None,
        'due':awaiting and case.review_date is not None and case.review_date<=today,
        'report':report,'report_details_available':report is not None,'can_manage':can_manage,
        'requires_explanation':True,'automatic_resume':False}


def review_receipt(request,case,request_id,payload=None):
    receipt=WorkflowReceipt.objects.filter(actor=request.user,case=case,request_id=request_id,action='review_reported_purchase',completed_at__isnull=False).first()
    if receipt:
        _schedule_right(request.user,case,payload.get('note','') if payload else 'Check my saved review decision.')
        if payload and receipt.fingerprint!=_fingerprint(review_reported_purchase.__wrapped__,{'actor':request.user,'case_id':case.pk,**payload}):
            raise Conflict('This request identifier belongs to different review input.')
    return receipt
