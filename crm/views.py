from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from core_data.request_scope import validate_requested_scope
from .read_models import case_summary
from .access import require


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def case_summary_view(request,case_id):
    require(request.user, 'can_view_followup_cases')
    validate_requested_scope(request)
    response=Response(case_summary(request,case_id))
    response['Cache-Control']='private, no-store'
    return response


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def creation_context_view(request,client_id):
    from .creation import creation_context
    require(request.user,'can_create_followup_cases')
    validate_requested_scope(request)
    response=Response(creation_context(request,client_id))
    response['Cache-Control']='private, no-store'
    return response


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def create_case_view(request):
    from .creation import creation_ack,matching_creation_receipt
    from .serializers import CaseCreateSerializer
    from .services import Conflict,create_case
    from rest_framework.exceptions import NotFound
    require(request.user,'can_create_followup_cases')
    serializer=CaseCreateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    key=serializer.validated_data['request_id'];payload=serializer.service_payload()
    try:
        receipt=matching_creation_receipt(request.user,key,payload)
        replayed=receipt is not None
        if receipt is None:
            try:
                saved=create_case(request_id=key,actor=request.user,**payload)
                replayed=getattr(saved,'_crm_replayed',False)
            except NotFound:
                # Concurrent identical assignment may have committed a case the creator cannot read.
                receipt=matching_creation_receipt(request.user,key,payload)
                if receipt is None:raise
                replayed=True
            receipt=matching_creation_receipt(request.user,key,payload)
        result=creation_ack(request.user,receipt)
        result['replayed']=replayed
        response=Response(result,status=200 if replayed else 201)
    except Conflict as error:
        response=Response({'code':error.get_codes(),'detail':str(error.detail)},status=409)
    response['Cache-Control']='private, no-store'
    return response


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def creation_request_view(request,request_id):
    from .creation import creation_ack,matching_creation_receipt
    require(request.user,'can_create_followup_cases')
    receipt=matching_creation_receipt(request.user,request_id)
    result=creation_ack(request.user,receipt) if receipt else {'state':'unconfirmed'}
    if receipt:result['replayed']=True
    response=Response(result,status=200 if receipt else 202)
    response['Cache-Control']='private, no-store'
    return response


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def assignment_context_view(request,case_id):
    from .assignment import assignment_context
    require(request.user,'can_view_followup_cases')
    validate_requested_scope(request)
    response=Response(assignment_context(request,case_id))
    response['Cache-Control']='private, no-store'
    return response


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def assignment_view(request,case_id):
    from .assignment import ACTIONS,assignment_receipt,assignment_ack
    from .serializers import CaseAssignmentSerializer
    from .read_models import case_summary
    from .services import Conflict
    from rest_framework.exceptions import NotFound
    require(request.user,'can_view_followup_cases')
    validate_requested_scope(request)
    serializer=CaseAssignmentSerializer(data=request.data);serializer.is_valid(raise_exception=True)
    action=serializer.validated_data['action'];key=serializer.validated_data['request_id']
    payload=serializer.service_payload();name,cap,function=ACTIONS[action]
    require(request.user,cap)
    try:
        receipt=assignment_receipt(request,case_id,key,action,payload)
        replayed=receipt is not None
        if receipt is None:
            case_summary(request,case_id)  # Enforce selected scope before the service's broader actor scope.
            try:
                saved=function(request_id=key,actor=request.user,case_id=case_id,**payload)
                replayed=getattr(saved,'_crm_replayed',False)
            except NotFound:
                # A simultaneous identical assignment can make the case no longer readable.
                if assignment_receipt(request,case_id,key,action,payload) is None:raise
                replayed=True
            receipt=assignment_receipt(request,case_id,key,action,payload)
        result=assignment_ack(request,receipt);result['replayed']=replayed
        response=Response(result)
    except Conflict as error:
        response=Response({'code':error.get_codes(),'detail':str(error.detail)},status=409)
    response['Cache-Control']='private, no-store'
    return response


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def assignment_request_view(request,case_id,request_id):
    from .assignment import assignment_receipt,assignment_ack
    validate_requested_scope(request)
    receipt=assignment_receipt(request,case_id,request_id)
    result=assignment_ack(request,receipt) if receipt else {'state':'unconfirmed'}
    if receipt:result['replayed']=True
    response=Response(result,status=200 if receipt else 202)
    response['Cache-Control']='private, no-store'
    return response


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def board_view(request):
    from .board import board_data
    require(request.user,'can_view_followup_cases')
    validate_requested_scope(request)
    from .freshness import freshness
    initial=freshness(request)
    data=board_data(request)
    initial['needs_refresh']=initial['version']!=freshness(request)['version']
    data['freshness']=initial
    response=Response(data)
    response['Cache-Control']='private, no-store'
    return response


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def contact_context_view(request,case_id):
    from .contacts import contact_context
    validate_requested_scope(request)
    response=Response(contact_context(request,case_id));response['Cache-Control']='private, no-store'
    return response


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def contact_history_view(request,case_id):
    from .contacts import contact_history
    validate_requested_scope(request)
    response=Response(contact_history(request,case_id));response['Cache-Control']='private, no-store'
    return response


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def record_contact_view(request,case_id):
    from .contacts import contact_receipt,contact_ack,selected_case
    from .serializers import ContactRecordSerializer
    from .services import record_contact,Conflict
    from rest_framework.exceptions import NotFound
    require(request.user,'can_contact_clients');validate_requested_scope(request)
    serializer=ContactRecordSerializer(data=request.data);serializer.is_valid(raise_exception=True)
    key=serializer.validated_data['request_id'];payload=serializer.service_payload()
    try:
        receipt=contact_receipt(request,case_id,key,payload);replayed=receipt is not None
        if receipt is None:
            case=selected_case(request,case_id)
            if payload.get('next_step')=='close':
                from .closure import validate_selected_evidence,require_closure_rights
                require_closure_rights(request.user,case)
                validate_selected_evidence(request,case,payload.get('purchase_id'))
            try:
                saved=record_contact(request_id=key,actor=request.user,case_id=case_id,**payload);replayed=getattr(saved,'_crm_replayed',False)
            except NotFound:
                if contact_receipt(request,case_id,key,payload) is None:raise
                replayed=True
            receipt=contact_receipt(request,case_id,key,payload)
        result=contact_ack(request,receipt);result['replayed']=replayed;response=Response(result)
    except Conflict as error:response=Response({'code':error.get_codes(),'detail':str(error.detail)},status=409)
    response['Cache-Control']='private, no-store'
    return response


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def contact_request_view(request,case_id,request_id):
    from .contacts import contact_receipt,contact_ack
    validate_requested_scope(request);receipt=contact_receipt(request,case_id,request_id)
    result=contact_ack(request,receipt) if receipt else {'state':'unconfirmed'}
    if receipt:result['replayed']=True
    response=Response(result,status=200 if receipt else 202);response['Cache-Control']='private, no-store'
    return response


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def close_case_view(request,case_id):
    from .contacts import selected_case
    from .serializers import CaseCloseSerializer
    from .services import close_case,Conflict
    validate_requested_scope(request);case=selected_case(request,case_id)
    from .closure import require_closure_rights
    require_closure_rights(request.user,case)
    serializer=CaseCloseSerializer(data=request.data);serializer.is_valid(raise_exception=True)
    payload=dict(serializer.validated_data)
    from .models import WorkflowReceipt
    from .closure import validate_selected_evidence
    if not WorkflowReceipt.objects.filter(actor=request.user,case_id=case_id,request_id=payload['request_id'],action='close_case',completed_at__isnull=False).exists():
        validate_selected_evidence(request,case,payload.get('purchase_id'))
    try:
        saved=close_case(actor=request.user,case_id=case_id,**payload)
        response=Response({'state':'closed','case_id':case_id,'can_open':True,'replayed':getattr(saved,'_crm_replayed',False)})
    except Conflict as error:response=Response({'code':error.get_codes(),'detail':str(error.detail)},status=409)
    response['Cache-Control']='private, no-store'
    return response


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def close_request_view(request,case_id,request_id):
    from .closure import close_receipt
    validate_requested_scope(request);receipt=close_receipt(request,case_id,request_id)
    response=Response({'state':'closed','case_id':case_id,'can_open':True,'replayed':True} if receipt else {'state':'unconfirmed'},status=200 if receipt else 202)
    response['Cache-Control']='private, no-store'
    return response


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def purchase_review_view(request,case_id):
    from .contacts import selected_case
    from .serializers import PurchaseReviewSerializer
    from .purchase_review import review_receipt
    from .services import review_reported_purchase,Conflict
    validate_requested_scope(request);case=selected_case(request,case_id)
    serializer=PurchaseReviewSerializer(data=request.data);serializer.is_valid(raise_exception=True)
    payload=dict(serializer.validated_data);key=payload.pop('request_id')
    try:
        receipt=review_receipt(request,case,key,payload);replayed=receipt is not None
        if receipt is None:
            saved=review_reported_purchase(request_id=key,actor=request.user,case_id=case_id,**payload)
            replayed=getattr(saved,'_crm_replayed',False)
        response=Response({'state':'reviewed','case_id':case_id,'can_open':True,'replayed':replayed})
    except Conflict as error:response=Response({'code':error.get_codes(),'detail':str(error.detail)},status=409)
    response['Cache-Control']='private, no-store'
    return response


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def purchase_review_request_view(request,case_id,request_id):
    from .contacts import selected_case
    from .purchase_review import review_receipt
    validate_requested_scope(request);case=selected_case(request,case_id)
    receipt=review_receipt(request,case,request_id)
    response=Response({'state':'reviewed','case_id':case_id,'can_open':True,'replayed':True} if receipt else {'state':'unconfirmed'},status=200 if receipt else 202)
    response['Cache-Control']='private, no-store'
    return response


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def freshness_view(request):
    from .freshness import freshness
    validate_requested_scope(request)
    response=Response(freshness(request));response['Cache-Control']='private, no-store'
    return response


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def completed_view(request):
    from .completed import completed_data
    validate_requested_scope(request)
    from .freshness import freshness
    initial=freshness(request);data=completed_data(request)
    initial['needs_refresh']=initial['version']!=freshness(request)['version'];data['freshness']=initial
    response=Response(data);response['Cache-Control']='private, no-store'
    return response


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def reopen_view(request,case_id):
    from .completed import reopen_receipt,reopen_ack
    from .contacts import selected_case
    from .serializers import CaseReopenSerializer
    from .services import reopen_case,Conflict
    validate_requested_scope(request);require(request.user,'can_reopen_followup_cases')
    serializer=CaseReopenSerializer(data=request.data);serializer.is_valid(raise_exception=True)
    payload=dict(serializer.validated_data);key=payload.pop('request_id')
    try:
        receipt=reopen_receipt(request,case_id,key)
        replayed=receipt is not None
        if receipt:
            from .services import _fingerprint
            if receipt.fingerprint!=_fingerprint(reopen_case.__wrapped__,{'actor':request.user,'case_id':case_id,**payload}):
                raise Conflict('This request identifier belongs to different reopening input.')
        else:
            selected_case(request,case_id)
            saved=reopen_case(request_id=key,actor=request.user,case_id=case_id,**payload)
            replayed=getattr(saved,'_crm_replayed',False)
            receipt=reopen_receipt(request,case_id,key)
        result=reopen_ack(request,receipt);result['replayed']=replayed
        response=Response(result)
    except Conflict as error:response=Response({'code':error.get_codes(),'detail':str(error.detail)},status=409)
    response['Cache-Control']='private, no-store'
    return response


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def reopen_request_view(request,case_id,request_id):
    from .completed import reopen_receipt,reopen_ack
    validate_requested_scope(request);receipt=reopen_receipt(request,case_id,request_id)
    response=Response({**reopen_ack(request,receipt),'replayed':True} if receipt else {'state':'unconfirmed'},status=200 if receipt else 202)
    response['Cache-Control']='private, no-store'
    return response


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def client_history_view(request,client_id):
    from .contacts import client_contact_history
    validate_requested_scope(request)
    response=Response(client_contact_history(request,client_id));response['Cache-Control']='private, no-store'
    return response


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def workflow_settings_view(request):
    from .workflow import settings_data
    response=Response(settings_data(request.user));response['Cache-Control']='private, no-store'
    return response


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def workflow_change_view(request,studio_id):
    from .workflow import change_workflow
    from .serializers import StudioWorkflowSerializer
    from .services import Conflict
    from django.db import IntegrityError,OperationalError
    from django.core.exceptions import ValidationError as ModelValidationError
    require(request.user,'can_manage_followup_settings')
    serializer=StudioWorkflowSerializer(data=request.data);serializer.is_valid(raise_exception=True)
    try:response=Response(change_workflow(request.user,studio_id,**serializer.validated_data))
    except (Conflict,IntegrityError,ModelValidationError) as error:response=Response({'code':'followup_conflict','detail':'The setting or request changed. Reload and retry.'},status=409)
    except OperationalError as error:
        code=getattr(error.__cause__,'pgcode',None);sqlite_code=getattr(error.__cause__,'sqlite_errorname','')
        if code not in ('40001','40P01','55P03') and not sqlite_code.startswith(('SQLITE_BUSY','SQLITE_LOCKED')):raise
        response=Response({'code':'storage_busy','detail':'The setting is busy. Reload and retry.'},status=409)
    response['Cache-Control']='private, no-store'
    return response


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def contact_reply_view(request,case_id):
    from .contacts import selected_case
    from .replies import scoped_reply,reply_receipt,reply_ack
    from .serializers import ContactReplySerializer
    from .services import resolve_contact_reply,Conflict
    require(request.user,'can_contact_clients');require(request.user,'can_view_client_interactions')
    validate_requested_scope(request)
    serializer=ContactReplySerializer(data=request.data);serializer.is_valid(raise_exception=True)
    key=serializer.validated_data['request_id'];payload=serializer.service_payload()
    try:
        case=selected_case(request,case_id);scoped_reply(request,case,payload['activity_id'])
        saved=resolve_contact_reply(request_id=key,actor=request.user,case_id=case_id,**payload)
        receipt=reply_receipt(request,case_id,key,payload)
        result=reply_ack(request,receipt);result['replayed']=getattr(saved,'_crm_replayed',False)
        response=Response(result)
    except Conflict as error:response=Response({'code':error.get_codes(),'detail':str(error.detail)},status=409)
    response['Cache-Control']='private, no-store';return response


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def contact_reply_request_view(request,case_id,request_id):
    from .replies import reply_receipt,reply_ack
    validate_requested_scope(request)
    receipt=reply_receipt(request,case_id,request_id)
    result=reply_ack(request,receipt) if receipt else {'state':'unconfirmed'}
    if receipt:result['replayed']=True
    response=Response(result,status=200 if receipt else 202)
    response['Cache-Control']='private, no-store';return response


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def reason_update_view(request,case_id):
    from .contacts import selected_case
    from .reason_updates import reason_update_receipt,reason_update_ack
    from .serializers import ReasonUpdateSerializer
    from .services import update_followup_reason,Conflict
    require(request.user, 'can_update_followup_reason')
    validate_requested_scope(request);selected_case(request,case_id)
    serializer=ReasonUpdateSerializer(data=request.data);serializer.is_valid(raise_exception=True)
    key=serializer.validated_data['request_id'];payload=serializer.service_payload()
    try:
        saved=update_followup_reason(request_id=key,actor=request.user,case_id=case_id,**payload)
        receipt=reason_update_receipt(request,case_id,key,payload)
        response=Response({**reason_update_ack(request,receipt),'replayed':getattr(saved,'_crm_replayed',False)})
    except Conflict as error:response=Response({'code':error.get_codes(),'detail':str(error.detail)},status=409)
    response['Cache-Control']='private, no-store';return response


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def reason_update_request_view(request,case_id,request_id):
    from .reason_updates import reason_update_receipt,reason_update_ack
    require(request.user, 'can_update_followup_reason')
    validate_requested_scope(request)
    receipt=reason_update_receipt(request,case_id,request_id)
    result={**reason_update_ack(request,receipt),'replayed':True} if receipt else {'state':'unconfirmed'}
    response=Response(result,status=200 if receipt else 202)
    response['Cache-Control']='private, no-store';return response
