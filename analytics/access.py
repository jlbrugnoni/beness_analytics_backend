"""Endpoint permissions and response boundaries for existing analytical surfaces."""
from functools import wraps

from rest_framework.exceptions import PermissionDenied, ValidationError

from core_data.access import location_grants, user_has_capability
from core_data.request_scope import scope_contract, validate_requested_scope

MONTHLY = ('can_view_monthly_dashboard', 'can_view_revenue_dashboard', 'can_view_retention_dashboard', 'can_view_conversion_dashboard')
WEEKLY = ('can_view_weekly_dashboard', 'can_view_attendance_dashboard', 'can_view_occupancy_dashboard', 'can_view_conversion_dashboard')
POLICIES = {
    'studio_performance_view': ('can_view_monthly_dashboard',),
    'client_monthly_overview_view': ('can_view_client_dashboard',),
    'client_export_view': ('can_export_client_data',),
    'client_directory_view': ('can_view_client_dashboard', 'can_view_client_rankings'),
    'client_search_view': ('can_view_client_profiles',),
    'client_profile_view': ('can_view_client_profiles',),
    'client_history_view': ('can_view_client_profiles',),
    'churn_research_dataset_view': ('can_export_client_data',),
    'summary_view': ('can_view_monthly_dashboard', 'can_view_weekly_dashboard'),
    'revenue_view': ('can_view_revenue_dashboard',),
    'attendance_view': ('can_view_attendance_dashboard',),
    'trial_conversion_view': ('can_view_conversion_dashboard',),
    'retention_view': ('can_view_retention_dashboard',),
    'retention_followup_view': ('can_view_retention_dashboard',),
    'retention_followup_activity_view': ('can_view_retention_dashboard',),
    'retention_purchase_history_view': ('can_view_retention_dashboard',),
    'retention_client_purchase_history_view': ('can_view_retention_dashboard',),
    'dashboard_monthly_view': MONTHLY,
    'dashboard_monthly_trends_view': MONTHLY,
    'dashboard_monthly_retention_tables_view': ('can_view_retention_dashboard',),
    'dashboard_weekly_view': WEEKLY,
    'dashboard_weekly_trends_view': WEEKLY,
    'dashboard_weekly_occupancy_hour_matrix_view': ('can_view_occupancy_dashboard',),
    'dashboard_occupancy_view': ('can_view_occupancy_dashboard',),
    'occupation_view': ('can_view_occupancy_dashboard',),
    'weekly_report_view': ('can_view_weekly_report',),
    'unresolved_attendance_matches_view': ('can_edit_data',),
    'rebuild_attendance_class_matches_view': ('can_edit_data',),
    'rebuild_membership_months_view': ('can_edit_data',),
    'rebuild_client_metrics_view': ('can_reset_data',),
}
DETAILS = {'retention_followup_view', 'retention_followup_activity_view', 'retention_purchase_history_view',
           'retention_client_purchase_history_view', 'dashboard_monthly_retention_tables_view', 'churn_research_dataset_view'}


def has(request, capability):
    cache = getattr(request, '_analytics_capability_cache', None)
    if cache is None:
        cache = request._analytics_capability_cache = {}
    if capability not in cache:
        cache[capability] = user_has_capability(request.user, capability)
    return cache[capability]


def trim_sections(data, request):
    """Bundled transport never grants access to unrelated report sections."""
    if not isinstance(data, dict):
        return
    sections = {'retention': 'can_view_retention_dashboard', 'conversion': 'can_view_conversion_dashboard',
                'attendance': 'can_view_attendance_dashboard', 'occupation': 'can_view_occupancy_dashboard',
                'revenue': 'can_view_revenue_dashboard'}
    for container in ('current', 'comparison'):
        payload = data.get(container)
        if isinstance(payload, dict):
            for section, permission in sections.items():
                if section in payload and not has(request, permission):
                    payload[section] = {}
    summary_allowed = any(has(request, n) for n in ('can_view_monthly_dashboard', 'can_view_weekly_dashboard', 'can_view_attendance_dashboard', 'can_view_revenue_dashboard'))
    for container in ('current', 'comparison'):
        if isinstance(data.get(container), dict) and not summary_allowed:
            data[container].pop('summary', None)
    # Explicit field groups prevent an alias/trend from revealing another domain.
    groups = {
        'retention': {'previous_members', 'current_members', 'current_member_mix', 'retained_members', 'new_members',
                      'reactivated_members', 'not_renewed_members', 'not_renewed_unassigned_studio', 'renewal_rate', 'churn_rate', 'not_renewed_value'},
        'conversion': {'trial_bookings', 'attended_trials', 'unique_trial_clients', 'converted_clients', 'converted_members',
                       'converted_non_members', 'not_converted_clients', 'client_conversion_rate', 'member_conversion_rate', 'non_member_conversion_rate'},
        'occupancy': {'scheduled_capacity', 'attendance_used', 'scheduled_classes', 'closed_or_unavailable_classes', 'occupation_rate'},
        'attendance': {'total_bookings', 'completed_visits', 'no_show_rate', 'late_cancel_rate', 'active_clients', 'no_shows', 'late_cancels'},
        'money': {'sales_revenue', 'visit_revenue', 'average_ticket', 'average_revenue_per_attended_visit'},
    }
    allowed = {
        'retention': has(request, 'can_view_retention_dashboard'),
        'conversion': has(request, 'can_view_conversion_dashboard'),
        'occupancy': has(request, 'can_view_occupancy_dashboard'),
        'attendance': has(request, 'can_view_attendance_dashboard') or has(request, 'can_view_weekly_dashboard'),
        'money': has(request, 'can_view_money') and any(has(request, n) for n in ('can_view_monthly_dashboard', 'can_view_weekly_dashboard', 'can_view_revenue_dashboard')),
    }
    for rows_key in ('months', 'weeks', 'weekday_rows'):
        for row in data.get(rows_key, []):
            for group, fields in groups.items():
                if not allowed[group]:
                    for field in fields:
                        row.pop(field, None)


def analytics_guard(function):
    name = function.__name__
    @wraps(function)
    def guarded(request, *args, **kwargs):
        if not any(has(request, permission) for permission in POLICIES[name]):
            raise PermissionDenied('Permission to view this section is required.')
        if name in DETAILS and not has(request, 'can_view_client_profiles'):
            raise PermissionDenied('Client profile permission is required for client details.')
        validate_requested_scope(request)
        if name in ('rebuild_membership_months_view', 'rebuild_client_metrics_view'):
            global_access, sites, _ = location_grants(request.user)
            site = request.data.get('site') or request.query_params.get('site')
            if not global_access and (not sites or (site and int(site) not in sites)):
                raise PermissionDenied('Whole-site authority is required for this site-wide rebuild.')
        if name == 'rebuild_attendance_class_matches_view':
            global_access, sites, _ = location_grants(request.user)
            site = request.data.get('site') or request.query_params.get('site')
            studio = request.data.get('studio') or request.query_params.get('studio')
            if not global_access and not studio and (not site or int(site) not in sites):
                raise PermissionDenied('Select an authorized studio or an explicitly authorized whole site.')
        exporting = request.query_params.get('export') == '1'
        if exporting and not has(request, 'can_export_client_data'):
            raise PermissionDenied('Client export permission is required.')
        response = function(request, *args, **kwargs)
        if hasattr(response, 'data') and isinstance(response.data, dict):
            data = response.data
            if name.startswith('dashboard_'):
                trim_sections(data, request)
            if name == 'client_directory_view':
                if not has(request, 'can_view_client_rankings'):
                    data['rankings'] = {}
                if not has(request, 'can_view_client_dashboard'):
                    data['results'] = []
            data['scope'] = scope_contract(request)
        response['Cache-Control'] = 'private, no-store'
        return response
    return guarded
