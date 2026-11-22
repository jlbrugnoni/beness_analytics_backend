"""Studio-aware read contracts shared by client metadata and analytics."""
from django.db.models import Q
from rest_framework.exceptions import NotFound, ValidationError

from .access import (authorized_studios, location_grants, scoped_queryset_for_user,
                     scoped_site_navigation_for_user)
from .models import AttendanceVisit, Client, SaleLine, ServicePurchase, Site


def validate_requested_scope(request):
    """Validate every supplied ID; query parameters and JSON cannot override grants."""
    values = [request.query_params]
    if request.method not in ('GET', 'HEAD', 'OPTIONS'):
        values.append(request.data)
    for params in values:
        selected = {}
        for name in ('site', 'studio'):
            raw = params.get(name)
            if raw in (None, ''):
                continue
            try:
                value = int(raw)
                if value <= 0:
                    raise ValueError
            except (ValueError, TypeError):
                raise ValidationError({name: 'Select a valid location.'})
            selected[name] = value
        if 'site' in selected and not scoped_site_navigation_for_user(Site.objects.all(), request.user).filter(pk=selected['site']).exists():
            raise NotFound('Location not found.')
        if 'studio' in selected and not authorized_studios(request.user, studio_id=selected['studio'], site_id=selected.get('site')).exists():
            raise NotFound('Location not found.')


def scope_queryset(queryset, request, site_field='site_id', studio_field=None, include_null_studio=False):
    queryset = scoped_queryset_for_user(queryset, request.user, site_field=site_field,
                                       studio_field=studio_field, include_null_studio=include_null_studio)
    site = request.query_params.get('site')
    studio = request.query_params.get('studio')
    if site:
        queryset = queryset.filter(**{site_field: site})
    if studio and studio_field:
        queryset = queryset.filter(**{studio_field: studio})
    return queryset


def scoped_clients(request, queryset=None):
    """A studio-only reader needs actual client evidence within authorized studios."""
    from analytics.models import ClientStudioMonthlyMetric, MembershipMonthStatus
    queryset = Client.objects.select_related('site') if queryset is None else queryset
    global_access, sites, _ = location_grants(request.user)
    selected_studio = request.query_params.get('studio')
    if global_access and not selected_studio:
        allowed = Q()
    else:
        allowed = Q(site_id__in=sites) if not selected_studio else Q(pk__in=[])
        for model, studio_field in ((AttendanceVisit, 'visit_studio_id'), (ServicePurchase, 'studio_id'),
                                    (SaleLine, 'studio_id'), (ClientStudioMonthlyMetric, 'studio_id'),
                                    (MembershipMonthStatus, 'studio_id')):
            records = model.objects.all()
            if model is AttendanceVisit:
                records = records.filter(is_active=True)
            records = scope_queryset(records, request, studio_field=studio_field)
            allowed |= Q(pk__in=records.values('client_id'))
    queryset = queryset.filter(allowed)
    if request.query_params.get('site'):
        queryset = queryset.filter(site_id=request.query_params['site'])
    return queryset


def scope_contract(request):
    studios = authorized_studios(request.user, site_id=request.query_params.get('site') or None,
                                 studio_id=request.query_params.get('studio') or None)
    return {'label': 'authorized_selected_studios', 'studio_ids': list(studios.values_list('pk', flat=True)),
            'selected_site': request.query_params.get('site') or None,
            'selected_studio': request.query_params.get('studio') or None,
            'includes_inaccessible_studios': False}
