"""Per-studio workflow switches. Missing policies retain the legacy assignment mode."""
from django.db import transaction
from django.db.models import F
from rest_framework.exceptions import NotFound,ValidationError
from core_data.access import authorized_studios
from core_data.models import Studio
from .access import has,require,studio_for
from .models import StudioFollowUpWorkflow,StudioFollowUpWorkflowAudit,FollowUpCase


def shared_studio_ids():
    return StudioFollowUpWorkflow.objects.filter(shared_mode=True).values('studio_id')


def is_shared(studio):
    if hasattr(studio,'_crm_shared_mode'):return studio._crm_shared_mode
    studio._crm_shared_mode=StudioFollowUpWorkflow.objects.filter(studio=studio,shared_mode=True).exists()
    return studio._crm_shared_mode


def closure_capability(actor,case):
    if is_shared(case.responsible_studio):
        return 'can_close_other_followup_cases' if has(actor,'can_close_other_followup_cases') else 'can_close_own_followup_cases'
    return 'can_close_own_followup_cases' if case.assigned_to_id==actor.pk else 'can_close_other_followup_cases'


def workflow_scope(studios):
    ids=[s.pk for s in studios]
    shared=list(StudioFollowUpWorkflow.objects.filter(studio_id__in=ids,shared_mode=True).values_list('studio_id',flat=True))
    for studio in studios:studio._crm_shared_mode=studio.pk in shared
    return {'shared_studio_ids':shared,'all_shared':bool(ids) and len(shared)==len(ids),'mixed':bool(shared) and len(shared)!=len(ids)}


def filter_ownership(rows,filters,actor,scope):
    from django.db.models import Q
    if scope['all_shared']:
        filters['employee']=None
        filters['ownership']='shared'
        return rows
    if filters['ownership']=='shared':
        filters['ownership']='mine'  # Scope changed while the page was open.
    if scope['shared_studio_ids']:filters['employee']=None
    shared=Q(responsible_studio_id__in=scope['shared_studio_ids'])
    if filters['ownership']=='mine':rows=rows.filter(shared | Q(assigned_to=actor))
    elif filters['ownership']=='unassigned':rows=rows.filter(~shared,assigned_to__isnull=True)
    if filters['employee']:rows=rows.filter(assigned_to_id=filters['employee'])
    return rows


def settings_data(actor):
    require(actor,'can_manage_followup_settings')
    studios=list(authorized_studios(actor).select_related('site').order_by('site__name','name','pk'))
    policies={p.studio_id:p for p in StudioFollowUpWorkflow.objects.filter(studio_id__in=[s.pk for s in studios])}
    from django.db.models import OuterRef,Subquery
    latest=StudioFollowUpWorkflowAudit.objects.filter(studio_id=OuterRef('pk')).order_by('-changed_at','-pk')
    latest_ids=authorized_studios(actor).annotate(_last_workflow=Subquery(latest.values('pk')[:1])).values('_last_workflow')
    last={}
    for row in StudioFollowUpWorkflowAudit.objects.filter(pk__in=latest_ids).select_related('actor'):
        if row.studio_id not in last:last[row.studio_id]={'at':row.changed_at.isoformat(),'by':' '.join(filter(None,[row.actor.first_name,row.actor.last_name])) or row.actor.username or row.actor.email}
    return {'studios':[{'id':s.pk,'name':s.name,'site':s.site.name,'shared_mode':policies[s.pk].shared_mode if s.pk in policies else False,'revision':policies[s.pk].revision if s.pk in policies else 0,'last_change':last.get(s.pk)} for s in studios]}


@transaction.atomic
def change_workflow(actor,studio_id,shared_mode,expected_revision,request_id):
    from .services import Conflict
    require(actor,'can_manage_followup_settings');studio_for(actor,studio_id)
    Studio.objects.select_for_update().get(pk=studio_id)
    receipt=StudioFollowUpWorkflowAudit.objects.filter(actor=actor,request_id=request_id).first()
    if receipt:
        if (receipt.studio_id,receipt.shared_mode,receipt.expected_revision)!=(studio_id,shared_mode,expected_revision):raise Conflict('This request identifier belongs to another setting change.')
        return {'state':'saved','replayed':True}
    policy,_=StudioFollowUpWorkflow.objects.get_or_create(studio_id=studio_id,defaults={'shared_mode':False,'revision':0})
    if policy.revision!=expected_revision:raise Conflict('The studio setting changed. Reload before saving.')
    before=policy.shared_mode
    policy.shared_mode=shared_mode;policy.revision+=1;policy.save(update_fields=['shared_mode','revision'])
    # Invalidate every open form without changing assignments, plans or contact history.
    FollowUpCase.objects.filter(responsible_studio_id=studio_id).update(revision=F('revision')+1)
    StudioFollowUpWorkflowAudit.objects.create(studio_id=studio_id,actor=actor,request_id=request_id,previous_shared_mode=before,shared_mode=shared_mode,expected_revision=expected_revision,applied_revision=policy.revision)
    return {'state':'saved','replayed':False}


def lock_workflow_studios(kwargs):
    from .access import identifier
    ids=[]
    if 'studio_id' in kwargs:ids.append(identifier(kwargs['studio_id'],'studio_id'))
    if 'case_id' in kwargs:
        studio=FollowUpCase.objects.filter(pk=identifier(kwargs['case_id'],'case_id')).values_list('responsible_studio_id',flat=True).first()
        if studio:ids.append(studio)
    # Serialize workflow changes without blocking imports' foreign-key KEY SHARE
    # checks on Studio. FOR UPDATE can deadlock with an import holding Client.
    list(Studio.objects.filter(pk__in=ids).order_by('pk').select_for_update(no_key=True).values_list('pk',flat=True))
