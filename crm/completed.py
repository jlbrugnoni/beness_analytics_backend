"""Scoped completed-case listing and guarded reopening previews/receipts."""
from datetime import date,timedelta
from django.db.models import Q,Count
from rest_framework.exceptions import ValidationError,NotFound
from .access import has,require,contact_eligible,eligible_assignees
from .board import board_filters,reason_filters
from .contacts import person,selected_case
from .models import FollowUpCase,ClientContactRestriction,WorkflowReceipt
from .read_models import _selected_cases,_selected_studios,_case_dto,_restriction_clients
from .services import studio_timezone,local_date


def completed_data(request):
    require(request.user,'can_view_followup_cases')
    extra={'outcome','closed_from','closed_to'}
    # Reuse strict ownership/employee/search/pagination validation without accepting queue filters.
    from types import SimpleNamespace
    params=request.query_params.copy()
    for key in extra:params.pop(key,None)
    if 'column' in params:raise ValidationError({'column':'Completed cases have no board column.'})
    filters=board_filters(SimpleNamespace(user=request.user,query_params=params))
    if filters['status_changed']:raise ValidationError({'status_changed':'Status changes are reviewed on active cases.'})
    outcome=request.query_params.get('outcome','')
    if outcome and outcome not in FollowUpCase.Closure.values:raise ValidationError({'outcome':'Select a closure outcome.'})
    bounds={}
    for key in ['closed_from','closed_to']:
        raw=request.query_params.get(key,'')
        if hasattr(request.query_params,'getlist') and len(request.query_params.getlist(key))>1:raise ValidationError({key:'Provide this filter only once.'})
        try:bounds[key]=date.fromisoformat(raw) if raw else None
        except ValueError:raise ValidationError({key:'Use YYYY-MM-DD.'})
        if bounds[key] and (bounds[key].isoformat()!=raw or not 1900<=bounds[key].year<=2100):raise ValidationError({key:'Select a valid date.'})
    if hasattr(request.query_params,'getlist') and len(request.query_params.getlist('outcome'))>1:raise ValidationError({'outcome':'Provide this filter only once.'})
    if bounds['closed_from'] and bounds['closed_to'] and bounds['closed_from']>bounds['closed_to']:raise ValidationError('The closing date range is reversed.')
    studios=list(_selected_studios(request).select_related('site'))
    rows=_selected_cases(request).filter(status='closed')
    if filters['search']:rows=rows.filter(Q(client__name__icontains=filters['search'])|Q(client__mindbody_id__icontains=filters['search']))
    if any(bounds.values()):
        from datetime import datetime,time
        scoped=Q(pk__in=[])
        for studio in studios:
            zone=studio_timezone(studio);term=Q(responsible_studio=studio)
            if bounds['closed_from']:term &= Q(closed_at__gte=datetime.combine(bounds['closed_from'],time.min,tzinfo=zone))
            if bounds['closed_to']:term &= Q(closed_at__lt=datetime.combine(bounds['closed_to']+timedelta(days=1),time.min,tzinfo=zone))
            scoped |= term
        rows=rows.filter(scoped)
    from .workflow import workflow_scope,filter_ownership
    workflow=workflow_scope(studios)
    employees=[]
    if filters['ownership']=='all' and not workflow['shared_studio_ids']:
        from core_data.models import CustomUser
        employees=[{**person(user),'active':user.is_active} for user in CustomUser.objects.filter(pk__in=rows.values('assigned_to_id')).order_by('first_name','last_name','pk')]
    rows=filter_ownership(rows,filters,request.user,workflow)
    rows,reason_summary=reason_filters(rows,filters,[s.pk for s in studios])
    grouped=dict(rows.values_list('closure_outcome').annotate(total=Count('pk')))
    outcome_summary={'total':sum(grouped.values()),'outcomes':[{'key':key,'count':grouped.get(key,0)} for key in FollowUpCase.Closure.values]}
    if outcome:rows=rows.filter(closure_outcome=outcome)
    count=rows.count();offset=(filters['page']-1)*filters['page_size'];ids={s.pk for s in studios}
    cases=list(rows.select_related('client','assigned_to','closed_by','responsible_studio__site').order_by('-closed_at','-pk')[offset:offset+filters['page_size']])
    restricted=_restriction_clients([case.client_id for case in cases])
    results=[{**_case_dto(case,{},ids,case.client_id in restricted),'closed_by':person(case.closed_by),'timezone':str(studio_timezone(case.responsible_studio))} for case in cases]
    return {'reason_summary':reason_summary,'workflow':workflow,'outcome_summary':outcome_summary,'count':count,'page':filters['page'],'page_size':filters['page_size'],'has_next':offset+filters['page_size']<count,'employees':employees,'results':results}


def reopen_context(request,case):
    from .workflow import is_shared
    shared=is_shared(case.responsible_studio)
    allowed=has(request.user,'can_reopen_followup_cases') and case.status=='closed'
    restricted=ClientContactRestriction.objects.filter(client_id=case.client_id,site_id=case.site_id,removed_at__isnull=True).exists()
    duplicate=FollowUpCase.objects.filter(client_id=case.client_id,site_id=case.site_id).exclude(status='closed').exists() if allowed else False
    assign=allowed and not shared and has(request.user,'can_assign_followup_cases')
    return {'can_reopen':allowed and not restricted and not duplicate,'blocked_reason':'restricted' if restricted else 'active_case' if duplicate else None,
        'can_assign':assign,'today':local_date(case.responsible_studio).isoformat(),
        'owner_eligible':contact_eligible(case.assigned_to,case.responsible_studio) if case.assigned_to_id and not shared else None,
        'assignees':[person(user) for user in eligible_assignees(request.user,case.responsible_studio_id)] if assign else []}


def reopen_receipt(request,case_id,key):
    require(request.user,'can_reopen_followup_cases')
    receipt=WorkflowReceipt.objects.select_related('case').filter(actor=request.user,case_id=case_id,request_id=key,action='reopen_case',completed_at__isnull=False).first()
    if receipt and not _selected_studios(request).filter(pk=receipt.case.responsible_studio_id).exists():raise NotFound('Follow-up case not found.')
    return receipt


def reopen_ack(request,receipt):
    readable=_selected_cases(request).filter(pk=receipt.case_id).exists()
    return {'state':'reopened','case_id':receipt.case_id if readable else None,'can_open':readable}
