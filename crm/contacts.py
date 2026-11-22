"""Explicit contact-workspace DTOs and studio-scoped client interaction history."""
from django.db.models import F
from rest_framework.exceptions import NotFound,ValidationError
from django.utils import timezone
from analytics.client_overview import build_monthly_clients
from .access import contact_eligible,has,require,visible_activities
from .models import FollowUpAuditEntry,WorkflowReceipt
from .read_models import _selected_cases,_selected_studios,_plans,case_summary
from .services import Conflict,_fingerprint,record_contact,local_date,studio_timezone


def person(user):
    return {'id':user.pk,'name':' '.join(filter(None,[user.first_name,user.last_name])) or user.username or user.email}


def selected_case(request,case_id):
    case=_selected_cases(request).select_related('client','assigned_to','responsible_studio__site').filter(pk=case_id).first()
    if not case:raise NotFound('Follow-up case not found.')
    return case


def contact_context(request,case_id):
    from .freshness import freshness
    initial=freshness(request)
    case=selected_case(request,case_id);summary=case_summary(request,case_id)
    from .workflow import is_shared
    shared=is_shared(case.responsible_studio)
    own=case.assigned_to_id==request.user.pk;active=case.status!='closed'
    can_record=active and contact_eligible(request.user,case.responsible_studio) and (shared or own or has(request.user,'can_record_other_case_interactions'))
    can_schedule=shared or own or has(request.user,'can_manage_other_case_activities')
    today=local_date(case.responsible_studio)
    rows=build_monthly_clients(request,client_id=case.client_id,month=today.replace(day=1),today=today)['results']
    row=rows[0] if rows else None
    from .comparison import comparison_data
    comparison=comparison_data(request,case,summary,row,today)
    plan=_plans([case]).get(case.pk)
    from .closure import closure_context,visible_resolution_purchases
    from .resolution import resolution_context
    scanned=visible_resolution_purchases(request,case,limit=101) if case.status!='closed' else []
    purchases=scanned[:100]
    closure=closure_context(request,case,summary['restriction_active'] or case.status=='restricted_review',purchases=purchases)
    resolution=resolution_context(request,case,summary,purchases,closure,today,limited=len(scanned)>100)
    from .purchase_review import review_context
    review=review_context(request,case,summary,today)
    from .completed import reopen_context
    from .evidence import evidence_state
    initial['needs_refresh']=initial['version']!=freshness(request)['version']
    from .replies import pending_context
    from .reason_updates import reason_update_context
    reason_update=reason_update_context(request,case,comparison,resolution,summary['restriction_active'])
    return {'reason_update':reason_update,'pending_replies':pending_context(request,case),'reopening':reopen_context(request,case),'completion':{'closed_at':summary['closed_at'],'closed_by':person(case.closed_by) if case.closed_by_id else None,'note':case.closure_note if has(request.user,'can_view_client_interactions') else None},'freshness':initial,'closure_evidence':evidence_state(request,case),'purchase_review':review,'case':summary,'comparison':comparison,'closure':closure,'resolution':resolution,'phone':case.client.phone,'email':case.client.email,'timezone':str(studio_timezone(case.responsible_studio)),
        'owner_eligible':contact_eligible(case.assigned_to,case.responsible_studio) if case.assigned_to_id and not shared else None,
        'today':today.isoformat(),'now':timezone.now().isoformat(),'can_view_money':has(request.user,'can_view_money'),
        'can_view_history':has(request.user,'can_view_client_interactions'),
        'opening_note':case.opening_note if summary['opening_context_available'] and has(request.user,'can_view_client_interactions') else None,
        'permissions':{'can_resolve_reply':contact_eligible(request.user,case.responsible_studio) and has(request.user,'can_view_client_interactions') and (shared or own or has(request.user,'can_record_other_case_interactions')),'can_record':can_record,'can_outbound':can_record and case.status=='open' and not summary['restriction_active'],
            'can_schedule':can_record and can_schedule and case.status=='open' and not summary['restriction_active'],
            'can_review_purchase':can_record and can_schedule and case.status=='open' and not summary['restriction_active'],
            'can_preserve':can_record and (shared or not own or case.status in ['awaiting_confirmation','restricted_review']),
            'requires_change_note':not own and not shared},
        'planned_activity_id':plan.pk if plan and can_record and can_schedule else None,
        'current':{'month':today.strftime('%Y-%m'),'category':row['category'],'provisional':row['is_provisional'],
            'currency':row['selected_month']['currency'],'membership':row['membership']['source_purchase'],
            'latest_attendance':row['latest_imported_facts']['last_attended_date'],
            'purchases':row['latest_imported_facts']['recent_purchases'],'attendance':row['latest_imported_facts'].get('recent_attendance',[])} if row else None}


def contact_history(request,case_id):
    require(request.user,'can_view_client_interactions');case=selected_case(request,case_id)
    return _client_history_data(request,case.client_id,case.site_id)


def _client_history_data(request,client_id,site_id):
    kind=request.query_params.get('kind','contacts')
    if kind not in ['contacts','events']:raise ValidationError({'kind':'Select contacts or events.'})
    raw=request.query_params.get('page','1')
    if not raw.isascii() or not raw.isdigit() or len(raw)>6 or int(raw)<1:raise ValidationError({'page':'Select a valid page.'})
    page=int(raw);size=20;studios=_selected_studios(request)
    if kind=='contacts':
        rows=visible_activities(request.user).filter(case__client_id=client_id,status='completed',studio_id__in=studios.values('pk')).select_related('performed_by','studio__site','reply_resolution__completed_by').order_by('-completed_at','-pk')
    else:
        rows=FollowUpAuditEntry.objects.filter(case__client_id=client_id,case__site_id=site_id,
            case__client__site_id=F('case__site_id'),studio__site_id=F('case__site_id'),studio_id__in=studios.values('pk')).exclude(event='contact_recorded').select_related('actor','studio__site').order_by('-occurred_at','-pk')
    count=rows.count();results=[]
    for item in rows[(page-1)*size:page*size]:
        dto={'id':item.pk,'timezone':str(studio_timezone(item.studio)),'studio':{'id':item.studio_id,'name':item.studio.name}}
        if kind=='contacts':dto.update(actor=person(item.performed_by),occurred_at=item.completed_at.isoformat(),recorded_at=item.recorded_at.isoformat(),channel=item.channel,direction=item.direction,outcome=item.outcome,notes=item.notes,scheduled_date=item.scheduled_date.isoformat() if item.scheduled_date else None)
        if kind=='contacts':
            resolution=getattr(item,'reply_resolution',None)
            dto.update(interaction_state=item.interaction_state,
                response={'outcome':resolution.outcome,'notes':resolution.response_notes,'completed_at':resolution.completed_at.isoformat(),'completed_by':person(resolution.completed_by)} if resolution else None)
        if kind!='contacts':
            dto.update(actor=person(item.actor),occurred_at=item.occurred_at.isoformat(),event=item.event,notes=item.note)
            if item.event=='reason_updated':dto['reason_change']={'from':item.before.get('reason'),'to':item.after.get('reason')}
        results.append(dto)
    return {'kind':kind,'count':count,'page':page,'has_next':page*size<count,'results':results}


def contact_receipt(request,case_id,request_id,payload=None):
    require(request.user,'can_contact_clients')
    receipt=WorkflowReceipt.objects.select_related('case__responsible_studio').filter(actor=request.user,request_id=request_id,case_id=case_id,action='record_contact',completed_at__isnull=False).first()
    if receipt:
        if payload is not None and receipt.fingerprint!=_fingerprint(record_contact.__wrapped__,{'actor':request.user,'case_id':case_id,**payload}):
            raise Conflict('This request identifier belongs to different interaction input.')
        if not _selected_studios(request).filter(pk=receipt.case.responsible_studio_id).exists():raise NotFound('Follow-up case not found.')
    return receipt


def contact_ack(request,receipt):
    can_open=_selected_cases(request).filter(pk=receipt.case_id).exists()
    return {'state':'recorded','can_open':can_open,'case_id':receipt.case_id if can_open else None}


def client_contact_history(request,client_id):
    from core_data.request_scope import scoped_clients
    require(request.user,'can_view_client_profiles')
    require(request.user,'can_view_followup_cases' if request.query_params.get('kind')=='cases' else 'can_view_client_interactions')
    client=scoped_clients(request).filter(pk=client_id).first()
    if not client:raise NotFound('Client not found in this studio.')
    if request.query_params.get('kind','contacts')!='cases':return _client_history_data(request,client.pk,client.site_id)
    require(request.user,'can_view_followup_cases')
    from .read_models import _case_dto,_restriction_clients
    raw=request.query_params.get('page','1')
    if not raw.isascii() or not raw.isdigit() or len(raw)>6 or int(raw)<1:raise ValidationError({'page':'Select a valid page.'})
    page=int(raw);size=20
    rows=_selected_cases(request).filter(client_id=client.pk,site_id=client.site_id).select_related('client','assigned_to','responsible_studio__site','closed_by').order_by('-created_at','-pk')
    count=rows.count();cases=list(rows[(page-1)*size:page*size]);studios=set(_selected_studios(request).values_list('pk',flat=True))
    restricted=bool(_restriction_clients([client.pk]));plans=_plans(cases)
    notes_allowed=has(request.user,'can_view_client_interactions')
    results=[{**_case_dto(case,plans,studios,restricted),'created_at':case.created_at.isoformat(),'timezone':str(studio_timezone(case.responsible_studio)),'closed_by':person(case.closed_by) if case.closed_by_id else None,'closure_note':case.closure_note if case.status=='closed' and notes_allowed else None} for case in cases]
    return {'kind':'cases','count':count,'page':page,'has_next':page*size<count,'results':results}
