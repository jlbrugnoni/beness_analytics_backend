"""Conservative suggestions from visible imported evidence; never lifecycle writes."""
from datetime import date
from rest_framework.exceptions import ValidationError
from .closure import resolution_purchase_dto
from .comparison import saved_day
from .models import FollowUpCase
from .services import _validate_resolution_purchase

MEMBERSHIP_REASONS={'not_renewed_attending_paid','not_renewed_attending_unpaid','not_renewed_inactive','not_renewed_unknown','new_member','retained_member','reactivated_member'}
NON_MEMBER_REASONS={'new_non_member','retained_non_member','abandoned_non_member','returning_other_non_member'}


def resolution_context(request,case,summary,purchases,closure,today,limited=False):
    result={'state':'needs_review','reason':'reference_incomplete','objective':None,'evidence':[],
        'can_review_closure':False,'suggested_purchase_id':None,'scope_only':True,'automatic_closure':False}
    if case.status=='closed':return {**result,'state':'closed','reason':'already_closed'}
    if not summary['opening_context_available']:return {**result,'state':'unavailable','reason':'opening_unavailable'}
    objective='membership' if case.primary_reason in MEMBERSHIP_REASONS else 'trial' if case.primary_reason=='trial' else 'non_member' if case.primary_reason in NON_MEMBER_REASONS else None
    result['objective']=objective
    if summary['restriction_active'] or case.status=='restricted_review':return {**result,'state':'restricted','reason':'outreach_restricted'}
    if objective is None:return {**result,'reason':'manual_objective'}
    snapshot=case.opening_snapshot if isinstance(case.opening_snapshot,dict) else {}
    if type(snapshot.get('schema_version')) is not int or snapshot['schema_version']!=1:return result
    if objective=='trial' and not saved_day(snapshot.get('trial_attendance_date')):return result
    if objective=='membership' and (not saved_day(snapshot.get('membership_expiration_date')) or type(snapshot.get('source_membership_purchase_id')) is not int or snapshot['source_membership_purchase_id']<1):return result
    if objective=='non_member':
        if 'latest_non_trial_purchase_id' not in snapshot:return result
        original=snapshot['latest_non_trial_purchase_id']
        if original is not None and (type(original) is not int or original<1 or not saved_day(snapshot.get('latest_non_trial_purchase_date'))):return result
    candidates=[];issues=set();issue_records={}
    def issue(reason,purchase):
        issues.add(reason);issue_records.setdefault(reason,purchase)
    for purchase in purchases:
        option=purchase.pricing_option;start=purchase.activation_date or purchase.sale_date;expiry=purchase.expiration_date
        if purchase.sale_date>today:issue('future_record',purchase);continue
        if option.is_trial_class:issue('trial_only',purchase);continue
        if purchase.quantity<0 or purchase.total_amount<0:issue('conflicting_records',purchase);continue
        if not (purchase.quantity>0 or purchase.quantity==0 and purchase.total_amount>0):issue('non_positive',purchase);continue
        try:_validate_resolution_purchase(case,purchase)
        except ValidationError as error:
            if error.get_codes()==['import_evidence_removed']:issue('import_evidence_removed',purchase)
            elif objective=='membership' and not option.track_retention and purchase.sale_date>=case.opening_month:issue('extra_classes_not_renewal',purchase)
            elif objective=='membership' and option.track_retention and (not expiry or expiry<start or (expiry-start).days+1<15):issue('invalid_dates',purchase)
            else:issue('no_new_evidence',purchase)
            continue
        if expiry and expiry<start:issue('invalid_dates',purchase);continue
        if start>today:issue('future_start',purchase);continue
        if expiry and expiry<today:issue('expired_option',purchase);continue
        if objective=='non_member' and snapshot.get('latest_non_trial_purchase_id') is not None and purchase.sale_date<=date.fromisoformat(snapshot['latest_non_trial_purchase_date']):
            issue('reference_date_not_later',purchase);continue
        if any(other.pricing_option_id==purchase.pricing_option_id and other.sale_date>=purchase.sale_date and (other.quantity<0 or other.total_amount<0) for other in purchases):
            issue('conflicting_records',purchase);continue
        candidates.append(purchase)
    if candidates:
        chosen=candidates[0];dto=resolution_purchase_dto(request,chosen)
        can_review=closure['can_close'] and 'purchased_renewed' in closure['outcomes'] and any(p['id']==chosen.pk for p in closure['purchases'])
        return {**result,'state':'supported','reason':'qualifying_purchase','evidence':[dto],'can_review_closure':can_review,'suggested_purchase_id':chosen.pk if can_review else None}
    for reason in ['import_evidence_removed','conflicting_records','invalid_dates','future_start','expired_option','reference_date_not_later']:
        if reason in issues:return {**result,'reason':reason,'evidence':[resolution_purchase_dto(request,issue_records[reason])]}
    if limited:return {**result,'reason':'recent_history_only'}
    reason='extra_classes_not_renewal' if 'extra_classes_not_renewal' in issues else 'future_record' if 'future_record' in issues else 'trial_only' if issues=={'trial_only'} else 'no_new_evidence'
    return {**result,'state':'not_supported','reason':reason,'evidence':[resolution_purchase_dto(request,issue_records[reason])] if reason in issue_records else []}
