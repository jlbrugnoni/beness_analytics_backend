from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .access import analytics_guard
from .client_overview import build_monthly_clients


@api_view(['GET'])
@permission_classes([IsAuthenticated])
@analytics_guard
def client_monthly_overview_view(request):
    return Response(build_monthly_clients(request))
