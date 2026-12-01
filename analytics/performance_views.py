import csv
import io
from django.db import connection, transaction
from django.http import HttpResponse
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from .access import analytics_guard
from .performance_access import readonly_capabilities
from .performance import build_report


def csv_report(data):
    columns = [(name, key) for name, allowed in data['sections'].items() if allowed
               for key in data['months'][0].get(name, {})]
    output = io.StringIO(newline='')
    writer = csv.writer(output)
    coverage = [name for name, allowed in data['sections'].items() if allowed]
    writer.writerow(['month', 'site', 'studio', 'currency', 'partial'] + [f'{section}.{key}' for section, key in columns]
                    + [f'coverage.{name}' for name in coverage])
    for row in data['months']:
        def value(section, key):
            result = row[section][key]
            if result is None and key in ('rate', 'member_rate', 'non_member_rate') and row['coverage'].get(section) not in ('no_source_data', 'no_snapshot_evidence'):
                return 'N/A'
            return result
        writer.writerow([row['month'], data['site'], data['studio'], data['currency'], row['partial']]
                        + [value(section, key) for section, key in columns]
                        + [row['coverage'].get(name, '') for name in coverage])
    response = HttpResponse('\ufeff' + output.getvalue(), content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="studio-performance.csv"'
    return response


@api_view(['GET'])
@permission_classes([IsAuthenticated])
@readonly_capabilities
@analytics_guard
def studio_performance_view(request):
    outer = connection.in_atomic_block
    with transaction.atomic():
        if connection.vendor == 'postgresql' and not outer:
            with connection.cursor() as cursor:
                cursor.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
        data = build_report(request)
    return csv_report(data) if request.query_params.get('export') == '1' else Response(data)
