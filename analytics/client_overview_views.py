from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .access import analytics_guard
from .client_overview import build_monthly_clients


@api_view(['GET'])
@permission_classes([IsAuthenticated])
@analytics_guard
def client_monthly_overview_view(request):
    from crm.read_models import client_followups
    from crm.freshness import freshness
    initial=freshness(request)
    data=build_monthly_clients(request)
    followups=client_followups(request,data['results'])
    for row in data['results']:
        row['follow_up']=followups[row['client_id']]
        if data['period']['is_future_month']:
            row['follow_up']['creation_allowed']=False
    initial['needs_refresh']=initial['version']!=freshness(request)['version']
    data['freshness']=initial
    response=Response(data)
    response['Cache-Control']='private, no-store'
    return response
