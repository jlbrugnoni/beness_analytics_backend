"""Read-only original snapshot versus current responsible-studio evidence.

Monthly category differences are descriptive, never resolution recommendations.
Opening facts are whitelisted from the saved snapshot, not reconstructed purchases.
"""
from datetime import date
from types import SimpleNamespace
from django.db.models import F,Q
from analytics.client_overview import build_monthly_clients,purchase_fact,PURCHASE_FIELDS,studio_classifications
from core_data.models import AttendanceVisit,ServicePurchase
from .access import has
from .read_models import _selected_studios
from .current_status import classification_reason, followup_classification


def saved_day(value):
    if not isinstance(value,str) or len(value)!=10:return None
    try:
        day=date.fromisoformat(value)
        return day.isoformat() if 1900<=day.year<=2100 else None
    except ValueError:return None


def membership_validity(purchase,today):
    if not purchase:return 'unavailable'
    if purchase.get('tracks_membership') is False:return 'untracked_source'
    start=saved_day(purchase.get('activation_date')) or saved_day(purchase.get('date'))
    expiry=saved_day(purchase.get('expiration_date'));sale=saved_day(purchase.get('date'))
    if not start or not expiry:return 'unknown'
    if expiry<start:return 'invalid_dates'
    if sale and sale>today.isoformat():return 'future_record'
    if start>today.isoformat():return 'not_started'
    return 'expired' if expiry<today.isoformat() else 'valid'


def comparison_data(request,case,summary,selected_row,today):
    studios={studio.pk:studio for studio in _selected_studios(request)}
    snapshot=case.opening_snapshot if isinstance(case.opening_snapshot,dict) else {}
    origin=snapshot.get('origin_studio_id');visible=summary['opening_context_available']
    opening=None
    if visible:
        captured=type(snapshot.get('schema_version')) is int and snapshot['schema_version']==1
        opening={'reason':case.primary_reason,'month':case.opening_month.strftime('%Y-%m'),
            'opened_at':case.created_at.isoformat(),'studio':{'id':origin,'name':studios[origin].name},'facts_captured':captured,
            'provisional':snapshot.get('is_provisional') if type(snapshot.get('is_provisional')) is bool else None,
            'membership_expiration_date':saved_day(snapshot.get('membership_expiration_date')) if captured else None,
            'trial_attendance_date':saved_day(snapshot.get('trial_attendance_date')) if captured else None,
            'latest_purchase_date':saved_day(snapshot.get('latest_non_trial_purchase_date')) if captured else None}
    # Even an all-studios selection compares current classification at the responsible
    # studio; its monthly cohort is not merged with another studio's cohort.
    row=selected_row
    if set(studios)!={case.responsible_studio_id}:
        scope=SimpleNamespace(user=request.user,query_params={'site':str(case.site_id),'studio':str(case.responsible_studio_id)})
        rows=build_monthly_clients(scope,client_id=case.client_id,month=today.replace(day=1),today=today)['results']
        row=rows[0] if rows else None
    visits=AttendanceVisit.objects.filter(client_id=case.client_id,site_id=case.site_id,client__site_id=F('site_id'),
        visit_studio_id=case.responsible_studio_id,visit_studio__site_id=F('site_id'),is_active=True,no_show=False,late_cancel=False,visit_date__lte=today).filter(Q(pricing_option__isnull=True)|Q(pricing_option__site_id=F('site_id')))
    attendance=visits.order_by('-visit_date','-visit_time_raw','-pk').values('visit_date','visit_time_raw','pricing_option__name').first()
    trial_day=visits.filter(pricing_option__is_trial_class=True,pricing_option__track_retention=False,pricing_option__site_id=F('site_id')).order_by('visit_date','pk').values_list('visit_date',flat=True).first()
    purchase=ServicePurchase.objects.filter(client_id=case.client_id,site_id=case.site_id,client__site_id=F('site_id'),
        studio_id=case.responsible_studio_id,studio__site_id=F('site_id'),pricing_option__site_id=F('site_id'),pricing_option__is_trial_class=False,sale_date__lte=today,total_amount__gte=0
        ).filter(Q(quantity__gt=0)|Q(quantity=0,total_amount__gt=0)).order_by('-sale_date','-pk').values(*PURCHASE_FIELDS).first()
    latest=None
    if row:
        baseline=case.effective_reason if visible and origin==case.responsible_studio_id else None
        projected = studio_classifications([(case.client_id, case.responsible_studio_id)],
            list(studios.values()), {case.responsible_studio_id: today}).get((case.client_id, case.responsible_studio_id))
        situation=followup_classification(projected or row,baseline,trial_day,purchase,today)
        reason=situation['reason']
        source=row['membership']['source_purchase']
        latest={**situation,'reason':reason,'category':row['category'],'month':today.strftime('%Y-%m'),'as_of_date':today.isoformat(),
            'studio':{'id':case.responsible_studio_id,'name':case.responsible_studio.name},'currency':row['selected_month']['currency'],'provisional':row['is_provisional'],
            'membership':source,'membership_validity':membership_validity(source,today),
            'last_attendance':{'date':attendance['visit_date'].isoformat(),'time':attendance['visit_time_raw'],'service':attendance['pricing_option__name']} if attendance else None,
            'attended_this_month':visits.filter(visit_date__gte=today.replace(day=1)).count(),
            'trial_attendance_date':trial_day.isoformat() if trial_day else None,
            'latest_purchase':purchase_fact(purchase,has(request.user,'can_view_money'))}
    comparable=visible and origin==case.responsible_studio_id and latest is not None
    state='opening_unavailable' if not visible else 'current_unavailable' if not latest else 'different_studios' if origin!=case.responsible_studio_id else 'same_category' if case.effective_reason==latest['reason'] else 'different_category'
    flags={'classification_changed':case.effective_reason!=latest['reason'] if comparable else None,'opening_classification_changed':case.primary_reason!=latest['reason'] if comparable else None,'membership_reference_changed':None,'purchase_reference_changed':None}
    if comparable and opening['facts_captured']:
        if ('source_membership_purchase_id' in snapshot and 'membership_expiration_date' in snapshot
                and (snapshot['source_membership_purchase_id'] is None or type(snapshot['source_membership_purchase_id']) is int and snapshot['source_membership_purchase_id']>0)
                and (snapshot['membership_expiration_date'] is None or saved_day(snapshot['membership_expiration_date']) is not None)):
            source=latest['membership']
            # Unresolved monthly membership evidence must not become an assertion of change.
            if source or row['membership_status'] is None:
                flags['membership_reference_changed']=(snapshot['source_membership_purchase_id']!=(source['id'] if source else None) or saved_day(snapshot['membership_expiration_date'])!=(source['expiration_date'] if source else None))
        if 'latest_non_trial_purchase_id' in snapshot and (snapshot['latest_non_trial_purchase_id'] is None or type(snapshot['latest_non_trial_purchase_id']) is int and snapshot['latest_non_trial_purchase_id']>0):
            flags['purchase_reference_changed']=snapshot['latest_non_trial_purchase_id']!=(purchase['id'] if purchase else None)
    return {'followup_reason':case.effective_reason if visible else None,'reason_reviewed_at':case.reason_updated_at.isoformat() if visible and case.reason_updated_at and case.reason_updated_studio_id==case.responsible_studio_id else None,'opening_available':visible,'opening':opening,'latest':latest,'state':state,'same_studio':visible and origin==case.responsible_studio_id,
        'different_months':case.opening_month.strftime('%Y-%m')!=latest['month'] if visible and latest else None,
        'changes':flags,'classification_scope':'responsible_studio','does_not_resolve_case':True}
