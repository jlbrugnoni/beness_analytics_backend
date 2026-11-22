"""Studio-scoped pending-message DTOs and reply request acknowledgements."""
from django.db.models import Count,F,OuterRef,Subquery
from rest_framework.exceptions import NotFound
from .access import contact_eligible,has,require,visible_activities
from .contacts import person,selected_case
from .models import FollowUpActivity,WorkflowReceipt
from .read_models import _selected_studios
from .services import Conflict,_fingerprint,_authorize_replay,resolve_contact_reply,studio_timezone


def pending_rows(studio_ids):
    # These IDs come from authorized_studios for this request, never raw filters.
    return FollowUpActivity.objects.filter(status='completed',outcome='awaiting_reply',
        reply_resolution__isnull=True,studio_id__in=studio_ids,
        studio__site_id=F('case__site_id'),case__client__site_id=F('case__site_id'))


def reply_dto(row):
    return {'id':row.pk,'channel':row.channel,'actor':person(row.performed_by),
        'occurred_at':row.completed_at.isoformat(),'timezone':str(studio_timezone(row.studio)),
        'studio':{'id':row.studio_id,'name':row.studio.name}}


def board_pending(request,cases,studio_ids):
    if not cases or not has(request.user,'can_view_client_interactions'):return {}
    rows=pending_rows(studio_ids).filter(case_id__in=[case.pk for case in cases])
    counts={row['case_id']:row['count'] for row in rows.values('case_id').annotate(count=Count('pk'))}
    latest=rows.filter(case_id=OuterRef('case_id')).order_by('-completed_at','-pk').values('pk')[:1]
    return {row.case_id:{'count':counts[row.case_id],'latest':reply_dto(row)} for row in
        rows.annotate(_latest=Subquery(latest)).filter(pk=F('_latest')).select_related('performed_by','studio__site')}


def pending_context(request,case):
    if not has(request.user,'can_view_client_interactions'):return []
    from .workflow import is_shared
    can_resolve=contact_eligible(request.user,case.responsible_studio) and (is_shared(case.responsible_studio)
        or case.assigned_to_id==request.user.pk or has(request.user,'can_record_other_case_interactions'))
    return [{**reply_dto(row),'notes':row.notes,'can_resolve':can_resolve} for row in
        pending_rows(_selected_studios(request).values('pk')).filter(case=case).select_related('performed_by','studio__site').order_by('-completed_at','-pk')]


def scoped_reply(request,case,activity_id):
    row=visible_activities(request.user).filter(case=case,pk=activity_id,outcome='awaiting_reply',
        studio_id__in=_selected_studios(request).values('pk')).first()
    if not row:raise NotFound('Awaiting-reply interaction not found.')
    return row


def reply_receipt(request,case_id,request_id,payload=None):
    require(request.user,'can_contact_clients');require(request.user,'can_view_client_interactions')
    case=selected_case(request,case_id)
    receipt=WorkflowReceipt.objects.filter(actor=request.user,case=case,request_id=request_id,
        action='resolve_contact_reply',completed_at__isnull=False).first()
    if not receipt:return None
    if payload is not None:
        if receipt.fingerprint!=_fingerprint(resolve_contact_reply.__wrapped__,{'actor':request.user,'case_id':case_id,**payload}):
            raise Conflict('This request identifier belongs to different response input.')
        scoped_reply(request,case,payload['activity_id'])
        _authorize_replay(request.user,receipt,payload)
    else:
        from .workflow import is_shared
        if not is_shared(case.responsible_studio) and case.assigned_to_id!=request.user.pk:
            require(request.user,'can_record_other_case_interactions')
    return receipt


def reply_ack(request,receipt):
    selected_case(request,receipt.case_id)
    return {'state':'reply_completed','can_open':True,'case_id':receipt.case_id}
