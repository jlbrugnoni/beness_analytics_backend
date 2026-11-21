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
