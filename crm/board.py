"""Bounded, read-only operational queues. Analysis months never determine current work."""
from collections import defaultdict
from django.db.models import Case,Count,DateField,Exists,F,OuterRef,Q,Subquery,Value,When
from django.db.models.functions import Coalesce
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from .access import has,require
from .models import ClientContactRestriction,FollowUpActivity,FollowUpCase
from .read_models import _case_dto,_plans,_selected_cases,_selected_studios
from .services import studio_timezone

COLUMNS=('overdue','today','upcoming','awaiting_confirmation')
OWNERSHIPS=('mine','unassigned','all','shared')
PARAMETERS={'site','studio','ownership','column','search','page','page_size','employee','reason','status_changed'}


def _number(params,name,default,maximum):
    raw=params.get(name,str(default))
    if not isinstance(raw,str) or not raw.isascii() or not raw.isdigit() or len(raw)>len(str(maximum)) or not 1<=int(raw)<=maximum:
        raise ValidationError({name:f'Provide a whole number between 1 and {maximum}.'})
    return int(raw)


def board_filters(request):
    params=request.query_params
    unknown=set(params)-PARAMETERS
    if unknown:raise ValidationError({key:'This board filter is not accepted.' for key in sorted(unknown)})
    if hasattr(params,'getlist'):
        repeated=[key for key in params if len(params.getlist(key))!=1]
        if repeated:raise ValidationError({key:'Provide this filter only once.' for key in repeated})
    ownership=params.get('ownership','mine');column=params.get('column','today')
    if ownership not in OWNERSHIPS:raise ValidationError({'ownership':'Select mine, unassigned or all.'})
    if column not in (*COLUMNS,'needs_review'):raise ValidationError({'column':'Select a board column or needs_review.'})
    if ownership=='all':require(request.user,'can_view_other_cases')
    employee=params.get('employee','')
    if employee:
        if ownership!='all':raise ValidationError({'employee':'Employee filtering requires All cases.'})
        if not employee.isascii() or not employee.isdigit() or len(employee)>19 or not 1<=int(employee)<2**63:raise ValidationError({'employee':'Select a valid employee.'})
    changed=params.get('status_changed','')
    if changed not in ('','1'):raise ValidationError({'status_changed':'Use 1 to select changed cases.'})
    reason=params.get('reason','')
    if reason and reason not in [*FollowUpCase.Reason.values,'unavailable']:
        raise ValidationError({'reason':'Select a case reason.'})
    search=params.get('search','').strip()
    if len(search)>200:raise ValidationError({'search':'Use at most 200 characters.'})
    return {'ownership':ownership,'column':column,'search':search,'reason':reason,'status_changed':changed=='1',
        'employee':int(employee) if employee else None,'page':_number(params,'page',1,1000000),'page_size':_number(params,'page_size',25,100)}


def reason_filters(rows,filters,studio_ids,summary_case_ids=None):
    # Match the opening-context visibility used by the case DTO; hidden reasons
    # cannot be inferred from facet counts or reason-filter membership.
    rows=rows.annotate(_visible_reason=Case(
        When(opening_snapshot__origin_studio_id__in=studio_ids,opening_snapshot__origin_studio_id__regex=r'^[0-9]+$',then=Case(When(~Q(working_reason=''),reason_updated_studio_id=F('responsible_studio_id'),then=F('working_reason')),default=F('primary_reason'))),
        default=Value('unavailable')))
    facet_rows=rows.filter(pk__in=summary_case_ids) if summary_case_ids is not None else rows
    grouped=dict(facet_rows.values_list('_visible_reason').annotate(total=Count('pk')))
    summary={'total':sum(grouped.values()),'reasons':[{'key':key,'count':grouped.get(key,0)}
        for key in [*FollowUpCase.Reason.values,'unavailable']]}
    if filters['reason']:rows=rows.filter(_visible_reason=filters['reason'])
    return rows,summary


def _queues(request,studios,now):
    dates=defaultdict(list);clocks=[]
    for studio in studios:
        zone=studio_timezone(studio);today=timezone.localdate(now,timezone=zone)
        dates[today].append(studio.pk)
        clocks.append({'id':studio.pk,'name':studio.name,'site_id':studio.site_id,'today':today.isoformat(),'timezone':str(zone)})
    planned=FollowUpActivity.objects.filter(case_id=OuterRef('pk'),status='planned',
        studio_id=OuterRef('responsible_studio_id'),studio__site_id=OuterRef('site_id')).filter(
        Q(assigned_to_id=OuterRef('assigned_to_id')) | Q(assigned_to__isnull=True,case__assigned_to__isnull=True))
    restrictions=ClientContactRestriction.objects.filter(client_id=OuterRef('client_id'),site_id=OuterRef('site_id'),removed_at__isnull=True)
    rows=_selected_cases(request).exclude(status='closed').annotate(
        _local_today=Case(*[When(responsible_studio_id__in=ids,then=Value(day)) for day,ids in dates.items()],default=Value(None),output_field=DateField()),
        _planned_date=Subquery(planned.values('scheduled_date')[:1]),
        _planned_time=Subquery(planned.values('scheduled_time')[:1]),_contact_restricted=Exists(restrictions))
    paused=Q(_contact_restricted=True)|Q(status='restricted_review')
    missing=Q(status='open',_planned_date__isnull=True)
    rows=rows.annotate(_queue=Case(
        When(paused|missing,then=Value('needs_review')),
        When(status='awaiting_confirmation',then=Value('awaiting_confirmation')),
        When(_planned_date__lt=F('_local_today'),then=Value('overdue')),
        When(_planned_date=F('_local_today'),then=Value('today')),
        default=Value('upcoming')),
        _action_date=Case(When(status__in=['awaiting_confirmation','restricted_review'],then=F('review_date')),default=F('_planned_date'),output_field=DateField()))
    return rows,clocks


def board_data(request):
    require(request.user,'can_view_followup_cases')
    filters=board_filters(request);now=timezone.now()
    studios=list(_selected_studios(request).select_related('site').order_by('site_id','name','pk'))
    from .workflow import workflow_scope,filter_ownership
    workflow=workflow_scope(studios)
    rows,clocks=_queues(request,studios,now)
    if filters['search']:rows=rows.filter(Q(client__name__icontains=filters['search'])|Q(client__mindbody_id__icontains=filters['search']))
    employees=[]
    can_all=filters['ownership']=='all' or has(request.user,'can_view_other_cases')
    if can_all and filters['ownership']=='all' and not workflow['shared_studio_ids']:
        # Filter choices describe existing visible work, including ineligible former
        # owners. They are not the eligible-assignee list and grant no authority.
        from core_data.models import CustomUser
        employees=[{'id':user.pk,'name':' '.join(filter(None,[user.first_name,user.last_name])) or user.username or user.email,
            'active':user.is_active} for user in CustomUser.objects.filter(pk__in=rows.exclude(assigned_to__isnull=True).values('assigned_to_id')).order_by('first_name','last_name','pk')]
    rows=filter_ownership(rows,filters,request.user,workflow)
    from .status_changes import board_status_changes
    changes=board_status_changes(rows,studios)
    changed_ids=[pk for pk,value in changes.items() if value['changed'] is True]
    rows,reason_summary=reason_filters(rows,filters,[s.pk for s in studios],changed_ids if filters['status_changed'] else None)
    if filters['status_changed']:rows=rows.filter(pk__in=changed_ids)
    review=Q(_queue='needs_review') | Q(_queue='awaiting_confirmation',review_date__lte=F('_local_today'))
    counts=rows.aggregate(total=Count('pk'),status_changed=Count('pk',filter=Q(pk__in=changed_ids)),unassigned=Count('pk',filter=Q(assigned_to__isnull=True)),**{key:Count('pk',filter=Q(_queue=key)) for key in COLUMNS},
        needs_review=Count('pk',filter=review),paused=Count('pk',filter=Q(_contact_restricted=True)|Q(status='restricted_review')),
        missing_plan=Count('pk',filter=Q(_queue='needs_review',_contact_restricted=False,status='open')),
        awaiting_due=Count('pk',filter=Q(_queue='awaiting_confirmation',review_date__lte=F('_local_today'))))
    selected=rows.filter(review if filters['column']=='needs_review' else Q(_queue=filters['column']))
    count=counts[filters['column']];offset=(filters['page']-1)*filters['page_size']
    cases=list(selected.select_related('assigned_to','responsible_studio','client').order_by(
        F('_action_date').asc(nulls_last=True),F('_planned_time').asc(nulls_last=True),'client__name','pk')[offset:offset+filters['page_size']])
    plans=_plans(cases);context_studios={studio.pk for studio in studios}
    from .replies import board_pending
    pending=board_pending(request,cases,context_studios)
    results=[]
    for case in cases:
        dto=_case_dto(case,plans,context_studios,case._contact_restricted)
        paused=case._contact_restricted or case.status=='restricted_review'
        missing=case.status=='open' and case._planned_date is None
        due=case._action_date
        reason='contact_restricted' if case._contact_restricted else 'restricted_review' if paused else 'missing_plan' if missing else 'confirmation_due' if case._queue=='awaiting_confirmation' and due<=case._local_today else None
        dto.update(status_change=changes.get(case.pk),pending_reply=pending.get(case.pk),site_id=case.site_id,queue={'column':case._queue,'contact_paused':paused,
            'needs_review':reason is not None,'review_reason':reason,
            'next_action_date':due.isoformat() if due else None,
            'timing':('overdue' if due<case._local_today else 'today' if due==case._local_today else 'upcoming') if due else 'unscheduled'})
        results.append(dto)
    return {'computed_at':now.isoformat(),'filters':filters,'reason_summary':reason_summary,'workflow':workflow,'ownership_options':(['shared'] if workflow['all_shared'] else ['mine','unassigned']+(['all'] if can_all else [])),
        'scope':{'studios':clocks,'includes_inaccessible_studios':False},
        'employees':employees,'summary':{'overdue':counts['overdue'],'today':counts['today'],'needs_review':counts['needs_review'],'unassigned':counts['unassigned'],'scope':'current_filters'},
        'active_total':counts['total'],'columns':[{'key':key,'count':counts[key]} for key in COLUMNS],
        'status_changed':{'count':counts['status_changed']},
        'needs_review':{'count':counts['needs_review'],'paused_count':counts['paused'],'missing_plan_count':counts['missing_plan'],'awaiting_due_count':counts['awaiting_due']},
        'count':count,'page':filters['page'],'page_size':filters['page_size'],
        'has_next':offset+filters['page_size']<count,'has_previous':filters['page']>1 and count>0,'results':results}
