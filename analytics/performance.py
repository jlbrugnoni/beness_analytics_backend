"""Read-only monthly report over canonical service, attendance and snapshot records."""
from collections import Counter, defaultdict
from datetime import date, timedelta
from decimal import Decimal
from calendar import monthrange
from zoneinfo import ZoneInfo

from django.db.models import Min, Max, F, Q
from django.utils import timezone
from rest_framework import serializers
from core_data.models import AttendanceVisit, ServicePurchase, Site
from core_data.request_scope import scope_queryset
from analytics.models import MembershipMonthStatus
from analytics.access import has
from analytics.classification import post_expiration_activity
from .performance_classification import service_kind, attendance_kind

ZERO = Decimal('0.00')
SALES_KINDS = ('membership', 'group_package', 'group_single', 'private', 'massage', 'trial')


def add_month(month, count):
    value = month.year * 12 + month.month - 1 + count
    return date(value // 12, value % 12 + 1, 1)


def end_month(month):
    return month.replace(day=monthrange(month.year, month.month)[1])


def rate(numerator, denominator):
    return round(numerator / denominator * 100, 2) if denominator else None


class Selection(serializers.Serializer):
    site = serializers.IntegerField(min_value=1)
    studio = serializers.IntegerField(min_value=1, required=False)
    month = serializers.RegexField(r'^\d{4}-(0[1-9]|1[0-2])$', required=False)
    months = serializers.ChoiceField(choices=(3, 6, 12), default=6)
    export = serializers.ChoiceField(choices=('0', '1'), default='0')


def bounds(queryset, field):
    return queryset.aggregate(first=Min(field), last=Max(field))


def observed(bounds_value, month):
    return bool(bounds_value['first'] and bounds_value['first'].replace(day=1) <= month <= bounds_value['last'].replace(day=1))


def build_report(request):
    selection = Selection(data=request.query_params)
    selection.is_valid(raise_exception=True)
    values = selection.validated_data
    site = Site.objects.get(pk=values['site'])  # scope validated by analytics_guard
    zones = {'DO': ('America/Santo_Domingo', 'DOP'), 'ES': ('Europe/Madrid', 'EUR')}
    if site.country_code not in zones:
        raise serializers.ValidationError('This report requires a supported country.')
    zone, currency = zones[site.country_code]
    today = timezone.now().astimezone(ZoneInfo(zone)).date()
    try:
        ending = date.fromisoformat(values['month'] + '-01') if values.get('month') else add_month(today.replace(day=1), -1)
    except ValueError:
        raise serializers.ValidationError({'month': 'Choose a valid calendar month.'})
    if ending.year < 1900 or ending > today.replace(day=1):
        raise serializers.ValidationError({'month': 'Choose a past or current month, from 1900 onwards.'})
    months = [add_month(ending, i - int(values['months']) + 1) for i in range(int(values['months']))]
    start, stop = months[0], min(today, end_month(ending))
    allowed = {'retention': has(request, 'can_view_retention_dashboard'),
               'conversion': has(request, 'can_view_conversion_dashboard'),
               'attendance': has(request, 'can_view_attendance_dashboard'), 'purchases': True,
               'sales_units': True, 'sales': has(request, 'can_view_money') and has(request, 'can_view_revenue_dashboard')}
    source_visits = scope_queryset(AttendanceVisit.objects.filter(is_active=True, visit_date__lte=today,
        client__site_id=F('site_id')), request, studio_field='visit_studio_id')
    source_purchases = scope_queryset(ServicePurchase.objects.filter(sale_date__lte=today,
        client__site_id=F('site_id'), pricing_option__site_id=F('site_id')), request, studio_field='studio_id')
    source_statuses = scope_queryset(MembershipMonthStatus.objects.filter(client__site_id=F('site_id')),
                                    request, studio_field='studio_id')
    vb, pb = bounds(source_visits, 'visit_date'), bounds(source_purchases, 'sale_date')
    snapshots = list(source_statuses.filter(month__in=months).select_related('source_purchase')) if allowed['retention'] else []
    visits = list(source_visits.filter(visit_date__range=(start, stop)).select_related('pricing_option', 'service_category')) if any(allowed[k] for k in ('attendance', 'conversion')) else []
    purchases = list(source_purchases.filter(Q(sale_date__gte=start) | Q(activation_date__range=(start, stop)) |
        Q(activation_date__isnull=True, pricing_option__track_retention=True)).select_related('pricing_option__service_category'))
    by_month = {m: {'attendance': Counter(), 'retention': Counter(), 'purchases': Counter(),
        'sales': defaultdict(lambda: ZERO), 'sales_units': Counter(), 'conversion': Counter()} for m in months}
    issues = Counter()
    missing_activation_value = ZERO
    first_trials = {}
    kind_cache = {}
    for visit in visits:
        month = visit.visit_date.replace(day=1)
        a = by_month[month]['attendance']
        a['bookings'] += 1
        a['no_shows'] += int(visit.no_show)
        a['late_cancels'] += int(visit.late_cancel)
        kind = attendance_kind(visit)
        if kind in ('group', 'private', 'massage'):
            a[kind + '_no_shows'] += int(visit.no_show)
            a[kind + '_late_cancels'] += int(visit.late_cancel)
        if visit.no_show or visit.late_cancel:
            continue
        a['attended'] += 1
        if kind == 'group':
            a['group_attended'] += 1
        if kind in ('private', 'massage'):
            a[kind + '_attended'] += 1
        if allowed['conversion'] and visit.pricing_option and visit.pricing_option.site_id == site.id and visit.pricing_option.is_trial_class:
            c = by_month[month]['conversion']
            c['trial_classes_attended'] += 1
            key = (month, visit.client_id)
            first_trials[key] = min(first_trials.get(key, visit.visit_date), visit.visit_date)
    purchases_by_client = defaultdict(list)
    for purchase in purchases:
        option = purchase.pricing_option
        if option.id not in kind_cache:
            kind_cache[option.id] = service_kind(option)
        kind, issue = kind_cache[option.id]
        month = purchase.sale_date.replace(day=1)
        if month in by_month and issue:
            by_month[month]['purchases']['pending_classification'] += 1
            by_month[month]['sales']['pending_sale_date_value'] += purchase.total_amount
            issues[issue] += 1
        if purchase.total_amount > 0 and not option.is_trial_class:
            purchases_by_client[purchase.client_id].append((purchase.sale_date, kind))
        if kind == 'membership':
            if not purchase.activation_date:
                issues['membership_activation_missing'] += 1
                missing_activation_value += purchase.total_amount
                continue
            assignment = purchase.activation_date
        elif kind:
            assignment = purchase.sale_date
        else:
            continue
        assigned_month = assignment.replace(day=1)
        if assignment <= stop and assigned_month in by_month:
            by_month[assigned_month]['sales'][kind] += purchase.total_amount
            if purchase.quantity > 0 and purchase.total_amount >= 0:
                by_month[assigned_month]['sales_units'][kind] += 1
        if month in by_month and kind not in ('membership', 'trial'):
            p = by_month[month]['purchases']
            if purchase.quantity > 0 and purchase.total_amount >= 0:
                p[kind] += 1
            elif purchase.quantity == 0 and purchase.total_amount > 0:
                p['zero_quantity_review'] += 1
    # Resolve each trial client once per month at the requested scope, never by
    # summing independently calculated studio rates or client denominators.
    for (month, client), trial in first_trials.items():
        candidates = [kind for day, kind in purchases_by_client[client] if trial <= day <= trial + timedelta(days=30)]
        c = by_month[month]['conversion']
        c['unique_trial_clients'] += 1
        c['converted_clients'] += bool(candidates)
        c['converted_members'] += 'membership' in candidates
        c['classification_pending_clients'] += bool(candidates) and None in candidates and 'membership' not in candidates
        c['pending_windows'] += not pb['last'] or trial + timedelta(days=30) > min(today, pb['last'])
    # Paid/unpaid labels are allowed retention aggregates. No revenue or client
    # fields are returned from this internal evidence pass.
    def expiry_available(s):
        return bool(s.source_purchase and s.source_purchase.expiration_date
                    and s.source_purchase.site_id == s.site_id and s.source_purchase.client_id == s.client_id)
    eligible = [s for s in snapshots if s.status == 'not_renewed' and expiry_available(s)]
    followup = defaultdict(list)
    if eligible:
        first = min(s.source_purchase.expiration_date for s in eligible) + timedelta(days=1)
        for v in source_visits.filter(visit_date__range=(first, stop), no_show=False, late_cancel=False,
            client_id__in={s.client_id for s in eligible}).values('client_id', 'visit_date', 'revenue'):
            followup[v['client_id']].append((v['visit_date'], (v['revenue'] or ZERO) > 0))
    snapshot_times = []
    for s in snapshots:
        r = by_month[s.month]['retention']
        r[s.status] += 1
        r['current_members'] += s.current_month_member
        r['previous_members'] += s.previous_month_member
        r['snapshot_rows'] += 1
        snapshot_times.append(s.rebuilt_at)
        if s.status == 'not_renewed':
            if not expiry_available(s):
                r['activity_pending'] += 1
            else:
                evidence = [paid for day, paid in followup[s.client_id]
                    if s.source_purchase.expiration_date < day <= min(today, end_month(s.month))]
                r[post_expiration_activity(sum(evidence), len(evidence) - sum(evidence))] += 1
    latest_purchase_change = source_purchases.aggregate(value=Max('updated_at'))['value']
    product_change = source_purchases.aggregate(value=Max('pricing_option__updated_at'))['value']
    changed = max([d for d in (latest_purchase_change, product_change) if d], default=None)
    stale = bool(snapshot_times and changed and changed > min(snapshot_times))
    results = []
    for month in months:
        data = by_month[month]
        row = {'month': month.isoformat(), 'partial': month == today.replace(day=1),
               'coverage': {}}
        if allowed['attendance']:
            a = data['attendance']
            row['attendance'] = {k: a[k] if observed(vb, month) else None
                for k in ('bookings', 'attended', 'no_shows', 'late_cancels', 'private_attended', 'massage_attended', 'group_attended', 'group_no_shows', 'group_late_cancels',
                          'private_no_shows', 'private_late_cancels', 'massage_no_shows', 'massage_late_cancels')}
            row['coverage']['attendance'] = 'observed_range' if observed(vb, month) else 'no_source_data'
        if allowed['retention']:
            r = data['retention']
            row['retention'] = {k: r[k] if r['snapshot_rows'] else None for k in
                ('current_members', 'previous_members', 'retained', 'new', 'reactivated', 'not_renewed',
                 'inactive', 'attending_paid', 'attending_unpaid', 'activity_pending')}
            row['retention']['rate'] = rate(r['retained'], r['previous_members']) if r['snapshot_rows'] else None
            row['retention']['consistent'] = (r['current_members'] == r['retained'] + r['new'] + r['reactivated']) if r['snapshot_rows'] else None
            row['coverage']['retention'] = 'possibly_stale' if r['snapshot_rows'] and stale else 'available' if r['snapshot_rows'] else 'no_snapshot_evidence'
        if allowed['conversion']:
            c = data['conversion']
            unknown_clients = c['classification_pending_clients']
            known_non_members = c['converted_clients'] - c['converted_members'] - unknown_clients
            row['conversion'] = {k: c[k] if observed(vb, month) else None for k in
                ('trial_classes_attended', 'unique_trial_clients', 'converted_clients', 'converted_members', 'pending_windows')}
            row['conversion'].update(converted_non_members=known_non_members if observed(vb, month) else None,
                classification_pending=unknown_clients if observed(vb, month) else None,
                rate=rate(c['converted_clients'], c['unique_trial_clients']),
                member_rate=rate(c['converted_members'], c['unique_trial_clients']),
                non_member_rate=rate(known_non_members, c['unique_trial_clients']),
                provisional=bool(c['pending_windows']))
            row['coverage']['conversion'] = 'observed_range' if observed(vb, month) else 'no_source_data'
        p = data['purchases']
        purchases_available = observed(pb, month)
        row['purchases'] = {k: p[k] if purchases_available else None for k in
                           ('group_package', 'group_single', 'private', 'massage', 'pending_classification', 'zero_quantity_review')}
        row['purchases']['total'] = sum(p[k] for k in ('group_package', 'group_single', 'private', 'massage')) if purchases_available else None
        row['coverage']['purchases'] = 'observed_range' if purchases_available else 'no_source_data'
        unit_available = purchases_available or bool(data['sales'])
        row['sales_units'] = {k: data['sales_units'][k] if unit_available else None for k in SALES_KINDS}
        row['sales_units']['total'] = sum(data['sales_units'][k] for k in SALES_KINDS) if unit_available else None
        row['coverage']['sales_units'] = 'observed_range' if unit_available else 'no_source_data'
        if allowed['sales']:
            s = data['sales']
            available = purchases_available or bool(s)
            row['sales'] = {k: f'{s[k]:.2f}' if available else None for k in SALES_KINDS + ('pending_sale_date_value',)}
            row['sales'].update(total=f'{sum(s[k] for k in SALES_KINDS):.2f}' if available else None,
                non_membership_total=f'{sum(s[k] for k in SALES_KINDS if k != "membership"):.2f}' if available else None,
                complete=not p['pending_classification'] and not issues['membership_activation_missing'])
            row['coverage']['sales'] = 'observed_range' if available else 'no_source_data'
        results.append(row)
    sources = {'purchases': {'first_date': pb['first'], 'last_date': pb['last'], 'coverage_certified': False}}
    if allowed['attendance'] or allowed['conversion']:
        sources['attendance'] = {'first_date': vb['first'], 'last_date': vb['last'], 'coverage_certified': False}
    if allowed['retention']:
        sources['snapshots'] = {'oldest_rebuild': min(snapshot_times) if snapshot_times else None,
            'latest_rebuild': max(snapshot_times) if snapshot_times else None, 'possibly_stale': stale}
    warnings = dict(issues)
    if allowed['sales']:
        warnings['unallocated_membership_value'] = f'{missing_activation_value:.2f}'
    return {'version': 1, 'site': site.id, 'studio': values.get('studio'), 'currency': currency, 'timezone': zone, 'as_of': today,
        'ending_month': ending.isoformat(), 'month_count': len(months), 'sections': allowed,
        'sources': sources, 'warnings': warnings, 'months': results,
        'definitions': {'members': 'Monthly membership snapshots; not membership purchases.',
            'retention': 'Retained / previous-month members.', 'conversion_days': 30,
            'sales': 'Full membership value by activation date; other service values by sale date.',
            'sales_units': 'Positive-quantity, non-negative-value sales records; membership by activation, others by sale date. Packs count once; reversals remain in money values only.',
            'pending_sales': 'Unclassified sale-date values are excluded from the known sales total.',
            'coverage': 'Observed dates do not certify complete reporting. No read triggers rebuilds.'}}
