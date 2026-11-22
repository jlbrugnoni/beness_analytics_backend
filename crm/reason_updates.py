"""Preview and receipts for deliberate, non-purchase follow-up reason updates."""
from types import SimpleNamespace
from .access import has
from .models import FollowUpCase,WorkflowReceipt
from .contacts import selected_case
from .services import _authorize_replay,_fingerprint,update_followup_reason,Conflict


def reason_update_context(request,case,comparison,resolution,restricted):
    from .workflow import is_shared
    from .freshness import freshness
    direct=is_shared(case.responsible_studio) or case.assigned_to_id==request.user.pk
    can_update=has(request.user,'can_update_followup_reason')
    latest=comparison['latest'];target=latest['reason'] if latest else None
    no_purchase=(resolution['state']=='not_supported' and resolution['reason'] in ['no_new_evidence','trial_only','extra_classes_not_renewal']) or (
        resolution['reason']=='manual_objective' and comparison['changes']['purchase_reference_changed'] is False)
    eligible=bool(case.status=='open' and not restricted and comparison['changes']['classification_changed'] is True
        and target in FollowUpCase.Reason.values and target not in ['new_member','retained_member','reactivated_member'] and no_purchase)
    scope=SimpleNamespace(user=request.user,query_params={'site':str(case.site_id),'studio':str(case.responsible_studio_id)})
    source=freshness(scope)['version'] if eligible and can_update else None
    return {'eligible':eligible,'can_update':can_update,'requires_note':not direct,
        'target_reason':target if eligible else None,'current_reason':case.effective_reason if comparison['opening_available'] else None,
        'month':latest['month'] if latest else None,'source_version':source}


def reason_update_receipt(request,case_id,request_id,payload=None):
    case=selected_case(request,case_id)
    receipt=WorkflowReceipt.objects.filter(actor=request.user,case=case,request_id=request_id,
        action='update_followup_reason',completed_at__isnull=False).first()
    if receipt:
        params=payload or {'note':'Recover the reason update I already submitted.'}
        if payload and receipt.fingerprint!=_fingerprint(update_followup_reason.__wrapped__,{'actor':request.user,'case_id':case_id,**payload}):
            raise Conflict('This request identifier belongs to another reason update.')
        _authorize_replay(request.user,receipt,params)
    return receipt


def reason_update_ack(request,receipt):
    selected_case(request,receipt.case_id)
    return {'state':'reason_updated','can_open':True,'case_id':receipt.case_id}
