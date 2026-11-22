"""Explicit read DTOs. Never serialize CRM model instances/snapshots directly."""
from django.db.models import F, Q,Exists,OuterRef
from rest_framework.exceptions import NotFound

from core_data.access import authorized_studios
from .access import has, visible_cases
from .models import ClientContactRestriction, FollowUpActivity, FollowUpCase,StudioFollowUpWorkflow


def _selected_studios(request):
    return authorized_studios(request.user, site_id=request.query_params.get('site') or None,
        studio_id=request.query_params.get('studio') or None)


def _selected_cases(request):
    return visible_cases(request.user).filter(responsible_studio_id__in=_selected_studios(request).values('pk')).annotate(_shared_mode=Exists(StudioFollowUpWorkflow.objects.filter(studio_id=OuterRef('responsible_studio_id'),shared_mode=True)))


def _plans(cases):
    ids=[case.pk for case in cases]
    rows=FollowUpActivity.objects.filter(case_id__in=ids,status='planned',studio_id=F('case__responsible_studio_id'),
        studio__site_id=F('case__site_id')).filter(Q(assigned_to_id=F('case__assigned_to_id')) |
        Q(assigned_to__isnull=True,case__assigned_to__isnull=True))
    return {row.case_id:row for row in rows}


def _restriction_clients(client_ids):
    return set(ClientContactRestriction.objects.filter(client_id__in=client_ids,
        client__site_id=F('site_id'),removed_at__isnull=True).values_list('client_id',flat=True))


def _case_dto(case,plans,context_studios,restricted):
    snapshot=case.opening_snapshot if isinstance(case.opening_snapshot,dict) else {}
    origin=snapshot.get('origin_studio_id')
    context_available=type(origin) is int and origin in context_studios
    from .workflow import is_shared
    if hasattr(case,'_shared_mode'):case.responsible_studio._crm_shared_mode=case._shared_mode
    shared=is_shared(case.responsible_studio)
    owner=case.assigned_to if not shared else None
    plan=plans.get(case.pk) if case.status=='open' else None
    return {'id':case.pk,'revision':case.revision,'status':case.status,'shared_mode':shared,
        'client':{'id':case.client_id,'name':case.client.name,'mindbody_id':case.client.mindbody_id},
        'responsible_studio':{'id':case.responsible_studio_id,'name':case.responsible_studio.name},
        'assigned_to':{'id':owner.pk,'name':(' '.join(filter(None,[owner.first_name,owner.last_name])) or owner.username or owner.email)} if owner else None,
        'next_contact':{'date':plan.scheduled_date.isoformat(),'time':plan.scheduled_time.isoformat(timespec='minutes') if plan.scheduled_time else None} if plan else None,
        'review_date':case.review_date.isoformat() if case.status in ('awaiting_confirmation','restricted_review') and case.review_date else None,
        'opening_context_available':context_available,'primary_reason':case.primary_reason if context_available else None,
        'followup_reason':case.effective_reason if context_available else None,
        'opening_month':case.opening_month.strftime('%Y-%m') if context_available else None,
        'restriction_active':restricted,
        'closure_outcome':case.closure_outcome if case.status=='closed' else None,
        'closed_at':case.closed_at.isoformat() if case.status=='closed' and case.closed_at else None}


def client_followups(request,rows):
    """Bulk current-state indicators for already-authorized clients, bounded to a page."""
    ids=[row['client_id'] for row in rows]
    if not ids:
        return {}
    restricted=_restriction_clients(ids)
    can_read=has(request.user,'can_view_followup_cases')
    can_create=has(request.user,'can_create_followup_cases')
    active_ids=set()
    cases=[]
    if can_read:
        active_ids=set(FollowUpCase.objects.filter(client_id__in=ids,client__site_id=F('site_id')).exclude(status='closed').values_list('client_id',flat=True))
        cases=list(_selected_cases(request).filter(client_id__in=ids).exclude(status='closed').select_related('assigned_to','responsible_studio','client'))
    context_studios=set(_selected_studios(request).values_list('pk',flat=True)) if cases else set()
    plans=_plans(cases) if cases else {}
    visible={case.client_id:case for case in cases}
    result={}
    for row in rows:
        client_id=row['client_id'];case=visible.get(client_id)
        availability='not_permitted' if not can_read else 'visible' if case else 'restricted' if client_id in active_ids else 'none'
        result[client_id]={'availability':availability,'restriction_active':client_id in restricted,
            'case':_case_dto(case,plans,context_studios,client_id in restricted) if case else None,
            'creation_allowed':can_create and availability=='none' and client_id not in restricted,'creation_enabled':True}
    return result


def case_summary(request,case_id):
    case=_selected_cases(request).select_related('assigned_to','responsible_studio','client').filter(pk=case_id).first()
    if not case:
        raise NotFound('Follow-up case not found.')
    studios=set(_selected_studios(request).values_list('pk',flat=True))
    restricted=case.client_id in _restriction_clients([case.client_id])
    return _case_dto(case,_plans([case]),studios,restricted)
