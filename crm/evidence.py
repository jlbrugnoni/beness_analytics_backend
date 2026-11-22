"""Historical closure proof survives removal/correction of an imported purchase."""
import hashlib,json
from rest_framework.exceptions import ValidationError
from django.db.models import F
from core_data.models import ServicePurchase
from .read_models import _selected_studios


def purchase_signature(purchase):
    fields=['site_id','studio_id','client_id','pricing_option_id','sale_date','activation_date','expiration_date','total_amount','quantity']
    values={key:str(getattr(purchase,key)) for key in fields}
    values['tracked']=purchase.pricing_option.track_retention;values['trial']=purchase.pricing_option.is_trial_class
    return hashlib.sha256(json.dumps(values,sort_keys=True).encode()).hexdigest()


def capture_evidence(purchase):
    return {'schema_version':1,'purchase_id':purchase.pk,'studio_id':purchase.studio_id,'signature':purchase_signature(purchase),'captured_at_close':True,'had_import_reference':bool(purchase.last_seen_import_id),
        'service':purchase.pricing_option.name,'sale_date':purchase.sale_date.isoformat(),
        'activation_date':purchase.activation_date.isoformat() if purchase.activation_date else None,
        'expiration_date':purchase.expiration_date.isoformat() if purchase.expiration_date else None}


def evidence_state(request,case):
    if case.status!='closed' or case.closure_outcome!='purchased_renewed':return {'state':'not_applicable','needs_review':False}
    snapshot=case.closing_evidence if isinstance(case.closing_evidence,dict) else {}
    if not snapshot or type(snapshot.get('studio_id')) is not int or snapshot['studio_id']<1:return {'state':'legacy','needs_review':True}
    if not _selected_studios(request).filter(pk=snapshot.get('studio_id')).exists():return {'state':'outside_scope','needs_review':False}
    if case.closing_purchase_id is None:return {'state':'removed','needs_review':True}
    purchase=ServicePurchase.objects.filter(pk=case.closing_purchase_id,client_id=case.client_id,site_id=case.site_id,
        client__site_id=F('site_id'),pricing_option__site_id=F('site_id'),studio__site_id=F('site_id'),
        studio_id__in=_selected_studios(request).values('pk')).select_related('pricing_option').first()
    if purchase is None:return {'state':'changed','needs_review':True}
    if snapshot.get('had_import_reference') and not purchase.last_seen_import_id:return {'state':'changed','needs_review':True}
    if not snapshot.get('captured_at_close'):return {'state':'legacy','needs_review':True}
    from .services import _validate_resolution_purchase
    try:_validate_resolution_purchase(case,purchase)
    except ValidationError:return {'state':'changed','needs_review':True}
    changed=snapshot.get('signature')!=purchase_signature(purchase)
    return {'state':'changed' if changed else 'available','needs_review':changed}
