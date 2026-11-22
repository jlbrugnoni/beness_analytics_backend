"""Scoped assignment previews and actor-specific successful acknowledgements."""
from rest_framework.exceptions import NotFound
from .access import contact_eligible, eligible_assignees, has, require
from .models import WorkflowReceipt
from .read_models import _selected_cases, _selected_studios, case_summary
from .services import Conflict, _fingerprint, assign_case, claim_case


ACTIONS={'claim':('claim_case','can_claim_followup_cases',claim_case),
         'assign':('assign_case','can_assign_followup_cases',assign_case)}


def assignment_context(request,case_id):
    summary=case_summary(request,case_id)
    case=_selected_cases(request).select_related('assigned_to','responsible_studio').get(pk=case_id)
    from .workflow import is_shared
    active=case.status!='closed' and not is_shared(case.responsible_studio)
    can_assign=active and has(request.user,'can_assign_followup_cases')
    return {'revision':case.revision,'assigned_to':summary['assigned_to'],
        'owner_eligible':contact_eligible(case.assigned_to,case.responsible_studio) if case.assigned_to_id else None,
        'can_claim':active and case.assigned_to_id is None and has(request.user,'can_claim_followup_cases') and contact_eligible(request.user,case.responsible_studio),
        'can_assign':can_assign,
        'assignees':[{'id':user.pk,'name':(' '.join(filter(None,[user.first_name,user.last_name])) or user.username or user.email)}
            for user in eligible_assignees(request.user,case.responsible_studio_id)] if can_assign else []}


def assignment_receipt(request,case_id,request_id,action=None,payload=None):
    require(request.user,'can_view_followup_cases')
    receipt=WorkflowReceipt.objects.select_related('case').filter(actor=request.user,request_id=request_id,
        case_id=case_id,action__in=['claim_case','assign_case'],completed_at__isnull=False).first()
    if receipt:
        if action:
            name,cap,function=ACTIONS[action]
            if receipt.action!=name or receipt.fingerprint!=_fingerprint(function.__wrapped__,{'actor':request.user,'case_id':case_id,**payload}):
                raise Conflict('This request identifier belongs to different assignment input.')
        required=next(cap for name,cap,function in ACTIONS.values() if name==receipt.action)
        require(request.user,required)
        if not _selected_studios(request).filter(pk=receipt.case.responsible_studio_id).exists():
            raise NotFound('Follow-up case not found.')
    return receipt


def assignment_ack(request,receipt):
    # Assignment may intentionally remove the creator's own-case visibility.
    can_open=_selected_cases(request).filter(pk=receipt.case_id).exists()
    return {'state':'updated','can_open':can_open,'case_id':receipt.case_id if can_open else None}
