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
