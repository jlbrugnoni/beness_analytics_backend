"""Scoped creation previews and minimal acknowledgements, separate from write services."""
import hashlib
import json
from types import SimpleNamespace

from django.core import signing
from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from analytics.client_overview import build_monthly_clients, month_end, parse_filters
from analytics.models import ClientStudioMonthlyMetric, MembershipMonthStatus
from core_data.access import authorized_studios
from core_data.models import AttendanceVisit, SaleLine, ServicePurchase
from core_data.request_scope import scoped_clients
from .access import contact_eligible, eligible_assignees, has, identifier, require, studio_for, visible_cases
from .models import WorkflowReceipt
from .read_models import client_followups

SALT='crm.creation-preview.v1'
MAX_PREVIEW_AGE=15*60


def row_digest(row):
    return hashlib.sha256(json.dumps(row,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def preview_token(actor,client_id,studio_id,month,row):
    return signing.dumps({'actor':actor.pk,'client':client_id,'studio':studio_id,'month':month.strftime('%Y-%m'),
        'digest':row_digest(row)},salt=SALT,compress=True)


def validate_preview(token,actor,client_id,studio_id,month,row):
    from .services import Conflict
    try:
        payload=signing.loads(token,salt=SALT,max_age=MAX_PREVIEW_AGE)
    except signing.SignatureExpired:
        raise Conflict('Refresh the client information before creating this case.',code='preview_expired')
    except signing.BadSignature:
        raise ValidationError({'preview_token':'Refresh the client information before creating this case.'})
    expected={'actor':actor.pk,'client':client_id,'studio':studio_id,'month':month.strftime('%Y-%m'),'digest':row_digest(row)}
    if payload!=expected:
        raise Conflict('The client information changed. Review the updated situation before saving.',code='preview_changed')


def _client_studios(actor,client):
    evidence=Q(pk__in=[])
    for model,field in ((AttendanceVisit,'visit_studio_id'),(ServicePurchase,'studio_id'),(SaleLine,'studio_id'),
                        (ClientStudioMonthlyMetric,'studio_id'),(MembershipMonthStatus,'studio_id')):
        rows=model.objects.filter(client_id=client.pk,site_id=client.site_id)
        if model is AttendanceVisit:rows=rows.filter(is_active=True)
        evidence |= Q(pk__in=rows.values(field))
    return authorized_studios(actor,site_id=client.site_id).filter(evidence).order_by('name','pk')


def creation_context(request,client_id):
    from .services import local_date
    require(request.user,'can_create_followup_cases')
    client=scoped_clients(request).filter(pk=client_id).first()
    if not client:raise NotFound('Client not found.')
    month=parse_filters(request.query_params,timezone.localdate(),has(request.user,'can_view_money'))['month']
    choices=list(_client_studios(request.user,client))
    selected=request.query_params.get('studio') or (choices[0].pk if len(choices)==1 else None)
    studio=next((item for item in choices if item.pk==identifier(selected,'studio')),None) if selected else None
    if selected and studio is None:raise NotFound('Client not found in this studio.')
    scope=SimpleNamespace(user=request.user,query_params={'site':str(client.site_id),**({'studio':str(studio.pk)} if studio else {})})
    existing=client_followups(scope,[{'client_id':client.pk}])[client.pk]
    blocked='contact_restricted' if existing['restriction_active'] else 'active_case_exists' if existing['availability'] in ('visible','restricted') else 'no_studios' if not choices else None
    data={'client':{'id':client.pk,'name':client.name,'mindbody_id':client.mindbody_id,'site_id':client.site_id},'month':month.strftime('%Y-%m'),
        'studios':[{'id':item.pk,'name':item.name,'site_id':item.site_id} for item in choices],
        'selected_studio':studio.pk if studio else None,'blocked':blocked,'existing_follow_up':existing,
        'preview':None,'assignees':[],'can_assign':has(request.user,'can_assign_followup_cases'),'can_self_claim':False,
        'can_view_money':has(request.user,'can_view_money')}
    if not studio:return data
    from .workflow import is_shared
    shared=is_shared(studio);data['shared_mode']=shared
    data['can_assign']=data['can_assign'] and not shared
    today=local_date(studio)
    if month>today.replace(day=1):data['blocked']='future_month';return data
    if blocked:return data
    row=build_monthly_clients(scope,client_id=client.pk,month=month)['results'][0]
    source=row['membership']['source_purchase'];latest=row['latest_imported_facts']['last_qualifying_non_trial_purchase']
    reason=row['category'] if row['category']!='not_renewed' else 'not_renewed_'+(row['membership']['not_renewed_activity']['status'] or 'unknown')
    data['preview']={'token':preview_token(request.user,client.pk,studio.pk,month,row),'reason':reason,'today':today.isoformat(),
        'historical':month<today.replace(day=1),'provisional':row['is_provisional'],
        'latest_attendance':row['latest_imported_facts']['last_attended_date'],'latest_service_record_date':row['latest_imported_facts']['last_service_record_date'],
        'latest_purchase':latest,'membership':source,'currency':row['selected_month']['currency'],
        'newer_purchase':bool(latest and latest['date']>month_end(month).isoformat()),
        'warnings':row['evidence_warnings']}
    data['can_self_claim']=not shared and has(request.user,'can_claim_followup_cases') and contact_eligible(request.user,studio)
    if data['can_assign']:
        data['assignees']=[{'id':user.pk,'name':' '.join(filter(None,[user.first_name,user.last_name])) or user.username or user.email}
            for user in eligible_assignees(request.user,studio.pk)]
    elif data['can_self_claim']:
        user=request.user
        data['assignees']=[{'id':user.pk,'name':' '.join(filter(None,[user.first_name,user.last_name])) or user.username or user.email}]
    return data


def creation_ack(actor,receipt):
    """Own action confirmation is not a grant to read an assigned colleague's case."""
    require(actor,'can_create_followup_cases')
    original=receipt.case
    origin=original.opening_snapshot.get('origin_studio_id')
    studio=studio_for(actor,origin)
    scope=SimpleNamespace(user=actor,query_params={'site':str(studio.site_id),'studio':str(studio.pk)})
    if not scoped_clients(scope).filter(pk=original.client_id,site_id=studio.site_id).exists():
        raise NotFound('Client not found.')
    current=visible_cases(actor).select_related('responsible_studio').filter(pk=original.pk).first()
    return {'state':'created','request_id':str(receipt.request_id),'can_open':bool(current),
        'case_id':current.pk if current else None,'studio_id':current.responsible_studio_id if current else None,
        'site_id':current.site_id if current else None}


def matching_creation_receipt(actor,request_id,payload=None):
    require(actor,'can_create_followup_cases')
    receipt=WorkflowReceipt.objects.select_related('case').filter(actor=actor,request_id=request_id,action='create_case',completed_at__isnull=False).first()
    if receipt and payload is not None:
        from .services import Conflict,_fingerprint,create_case
        if receipt.fingerprint!=_fingerprint(create_case.__wrapped__,{'actor':actor,**payload}):
            raise Conflict('This request identifier belongs to different creation input.')
    return receipt
