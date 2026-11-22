"""Manual closure authority and a bounded preview of visible resolution evidence."""
from django.db.models import F
from rest_framework.exceptions import ValidationError,NotFound
from core_data.models import ServicePurchase
from .access import has,require
from .models import ClientContactRestriction,FollowUpCase,WorkflowReceipt
from .read_models import _selected_studios
from .services import _validate_resolution_purchase


def closure_right(actor,case,restricted):
    return has(actor,'can_close_own_followup_cases' if case.assigned_to_id==actor.pk else 'can_close_other_followup_cases') and (not restricted or has(actor,'can_close_do_not_contact_cases'))


def closure_context(request,case,restricted,purchases=None):
    allowed=case.status!='closed' and closure_right(request.user,case,restricted)
    outcomes=[value for value in FollowUpCase.Closure.values if value!='do_not_contact' or restricted and ClientContactRestriction.objects.filter(client_id=case.client_id,site_id=case.site_id,removed_at__isnull=True).exists()] if allowed else []
    evidence=[]
    if allowed:
        purchases=visible_resolution_purchases(request,case) if purchases is None else purchases
        for purchase in purchases:
            try:_validate_resolution_purchase(case,purchase)
            except ValidationError:continue
            evidence.append(resolution_purchase_dto(request,purchase))
    return {'can_close':allowed,'outcomes':outcomes,'purchases':evidence,'candidate_limit':100,'scope_only':True}


def close_receipt(request,case_id,request_id):
    from .contacts import selected_case
    case=selected_case(request,case_id)
    receipt=WorkflowReceipt.objects.filter(actor=request.user,case_id=case_id,request_id=request_id,action='close_case',completed_at__isnull=False).first()
    if receipt:
        require(request.user,'can_close_own_followup_cases' if case.assigned_to_id==request.user.pk else 'can_close_other_followup_cases')
        if case.closure_outcome=='do_not_contact' or ClientContactRestriction.objects.filter(client_id=case.client_id,site_id=case.site_id,removed_at__isnull=True).exists():require(request.user,'can_close_do_not_contact_cases')
    return receipt


def validate_selected_evidence(request,case,purchase_id):
    if purchase_id is not None and not ServicePurchase.objects.filter(pk=purchase_id,client_id=case.client_id,site_id=case.site_id,
        pricing_option__site_id=F('site_id'),studio__site_id=F('site_id'),studio_id__in=_selected_studios(request).values('pk')).exists():
        raise ValidationError('Selected imported purchase evidence is unavailable.')


def require_closure_rights(actor,case):
    require(actor,'can_close_own_followup_cases' if case.assigned_to_id==actor.pk else 'can_close_other_followup_cases')
    if case.status=='restricted_review' or case.closure_outcome=='do_not_contact' or ClientContactRestriction.objects.filter(client_id=case.client_id,site_id=case.site_id,removed_at__isnull=True).exists():
        require(actor,'can_close_do_not_contact_cases')


def visible_resolution_purchases(request,case,limit=100):
    return list(ServicePurchase.objects.filter(client_id=case.client_id,site_id=case.site_id,client__site_id=F('site_id'),
        pricing_option__site_id=F('site_id'),studio__site_id=F('site_id'),studio_id__in=_selected_studios(request).values('pk'))
        .select_related('pricing_option','studio').order_by('-sale_date','-pk')[:limit])


def resolution_purchase_dto(request,purchase):
    return {'id':purchase.pk,'service':purchase.pricing_option.name,'date':purchase.sale_date.isoformat(),
        'studio':purchase.studio.name,'activation_date':purchase.activation_date.isoformat() if purchase.activation_date else None,
        'expiration_date':purchase.expiration_date.isoformat() if purchase.expiration_date else None,
        'amount':str(purchase.total_amount) if has(request.user,'can_view_money') else None}
