"""Read-only monthly client facts for the new overview, separate from legacy reports."""
from collections import Counter, defaultdict
from datetime import date, timedelta
from decimal import Decimal
import re

from django.db.models import Count, F, Max, Q, Window
from django.db.models.functions import RowNumber
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from core_data.access import authorized_studios, scoped_site_navigation_for_user, user_has_capability
from core_data.models import AttendanceVisit, Client, SaleLine, ServicePurchase, Site
from core_data.request_scope import scoped_clients, scope_queryset
from .classification import membership_transition, post_expiration_activity
from .models import ClientStudioMonthlyMetric, MembershipMonthStatus

CATEGORIES = ('retained_member', 'new_member', 'reactivated_member', 'not_renewed',
              'retained_non_member', 'new_non_member', 'abandoned_non_member',
              'returning_other_non_member', 'trial', 'other')
MEMBER_CATEGORIES = {'retained': 'retained_member', 'new': 'new_member',
                     'reactivated': 'reactivated_member', 'not_renewed': 'not_renewed'}
NON_MEMBER_STATES = ('retained_non_member', 'new_non_member', 'abandoned_non_member', 'returning_other_non_member')
TRIAL_FILTERS = ('attended', 'not_converted', 'converted_member', 'converted_non_member', 'booked_not_attended', 'late_purchase')
ORDER_FIELDS = ('client', 'category', 'last_attendance_date', 'latest_purchase_date', 'monthly_visits',
                'monthly_service_purchases', 'selected_month_spending', 'membership_days',
                'lifetime_visits', 'lifetime_purchases', 'lifetime_spending')
ZERO = Decimal('0.00')


def month_start(day):
    return day.replace(day=1)


def shift_month(day, count):
    index = day.year * 12 + day.month - 1 + count
    return date(index // 12, index % 12 + 1, 1)


def month_end(day):
    return shift_month(day, 1) - timedelta(days=1)


def union_days(intervals):
    end = None
    total = 0
    for start, stop in sorted(intervals):
        if end is None or start > end:
            total += (stop - start).days + 1
        elif stop > end:
            total += (stop - end).days
        end = max(end, stop) if end else stop
    return total


def positive_purchase(purchase):
    # Positive item evidence is not the same as collected money.
    return purchase['quantity'] > 0 or (purchase['quantity'] == 0 and purchase['total_amount'] > 0)


def counted_purchase(purchase):
    """One valid service purchase record, excluding trial and refund evidence."""
    return (purchase['pricing_option_id'] is not None and purchase['pricing_option__site_id'] == purchase['site_id']
            and positive_purchase(purchase) and purchase['total_amount'] >= 0 and not trial_flag(purchase))


def known_non_member(record):
    return bool(record['pricing_option_id'] and not record['pricing_option__track_retention']
                and not record['pricing_option__is_trial_class'])


def trial_flag(record):
    return bool(record['pricing_option_id'] and record['pricing_option__is_trial_class'])


def conflicting_flags(record):
    return bool(trial_flag(record) and record['pricing_option__track_retention'])


def attended(visit):
    return not visit['no_show'] and not visit['late_cancel']


def covering_memberships(purchases, month):
    result = []
    stop = month_end(month)
    for purchase in purchases:
        if (not purchase['pricing_option__track_retention'] or conflicting_flags(purchase)
                or not positive_purchase(purchase) or purchase['sale_date'] > stop):
            continue
        start = purchase['activation_date'] or purchase['sale_date']
        end = purchase['expiration_date'] or month_end(start)
        if start <= stop and end >= month and start <= end:
            result.append(purchase)
    return result


def coverage(purchases, month):
    intervals = [(max(p['activation_date'] or p['sale_date'], month),
                  min(p['expiration_date'] or month_end(p['activation_date'] or p['sale_date']), month_end(month)))
                 for p in covering_memberships(purchases, month)]
    return union_days(intervals)


def has_earlier_member_month(purchases, before):
    tracked = [p for p in purchases if p['pricing_option__track_retention'] and not conflicting_flags(p)
               and positive_purchase(p) and (p['activation_date'] or p['sale_date']) < before]
    if not tracked:
        return False
    current = month_start(min(p['activation_date'] or p['sale_date'] for p in tracked))
    while current < before:
        if coverage(tracked, current) >= 15:
            return True
        current = shift_month(current, 1)
    return False


def iso(day):
    return day.isoformat() if day else None


def money(value, permitted):
    return float(value) if permitted and value is not None else None


def non_member_transition(previous, current, first_purchase):
    if previous:
        return 'retained_non_member' if current else 'abandoned_non_member'
    if current:
        return 'new_non_member' if first_purchase else 'returning_other_non_member'
    return None


def _option(params, name, choices, default='all'):
    value = params.get(name, default)
    if value not in (*choices, 'all'):
        raise ValidationError({name: 'Select one of: ' + ', '.join((*choices, 'all'))})
    return value


def _integer(params, name, default, maximum=None):
    raw = params.get(name, default)
    try:
        result = int(raw)
        if result < 1 or (maximum and result > maximum):
            raise ValueError
    except (TypeError, ValueError):
        raise ValidationError({name: 'Select a valid positive integer.'})
    return result


def _minimum(params, name):
    raw = params.get(name, '')
    if raw in ('', None):
        return None
    if not re.fullmatch(r'\d{1,9}', str(raw)):
        raise ValidationError({name: 'Use a whole number between 0 and 999999999.'})
    return int(raw)


def parse_filters(params, today, can_see_money):
    raw = params.get('month', shift_month(month_start(today), -1).strftime('%Y-%m'))
    if not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])', str(raw)):
        raise ValidationError({'month': 'Use YYYY-MM.'})
    year, number = map(int, raw.split('-'))
    if not 1900 <= year <= 2100:
        raise ValidationError({'month': 'Choose a month between 1900 and 2100.'})
    order = params.get('ordering', 'client')
    if order.lstrip('-') not in ORDER_FIELDS or order.startswith('--'):
        raise ValidationError({'ordering': 'Select a supported ordering field.'})
    if order.lstrip('-') in ('selected_month_spending', 'lifetime_spending') and not can_see_money:
        raise PermissionDenied('Money permission is required for spending ordering.')
    search = str(params.get('search', '')).strip()
    if len(search) > 200:
        raise ValidationError({'search': 'Use at most 200 characters.'})
    return {'month': date(year, number, 1), 'ordering': order, 'search': search,
            'segment': _option(params, 'segment', ('members', 'non_members', 'trials', 'other')),
            'category': _option(params, 'category', CATEGORIES),
            'membership_status': _option(params, 'membership_status', (*MEMBER_CATEGORIES, 'none')),
            'non_member_status': _option(params, 'non_member_status', NON_MEMBER_STATES),
            'activity': _option(params, 'activity', ('attending_paid', 'attending_unpaid', 'inactive', 'unknown')),
            'trial': _option(params, 'trial', TRIAL_FILTERS),
            'min_lifetime_visits': _minimum(params, 'min_lifetime_visits'),
            'min_lifetime_purchases': _minimum(params, 'min_lifetime_purchases'),
            'page': _integer(params, 'page', 1), 'page_size': _integer(params, 'page_size', 25, 100)}


PURCHASE_FIELDS = ('id', 'site_id', 'studio_id', 'client_id', 'sale_date', 'activation_date', 'expiration_date',
                   'quantity', 'total_amount', 'pricing_option_id', 'pricing_option__site_id', 'pricing_option__name',
                   'pricing_option__track_retention', 'pricing_option__is_trial_class')
VISIT_FIELDS = ('id', 'site_id', 'visit_studio_id', 'client_id', 'visit_date', 'no_show', 'late_cancel', 'revenue',
                'pricing_option_id', 'pricing_option__site_id', 'pricing_option__track_retention', 'pricing_option__is_trial_class')


def purchase_fact(purchase, can_see_money):
    if not purchase:
        return None
    return {'id': purchase['id'], 'date': iso(purchase['sale_date']), 'studio_id': purchase['studio_id'],
            'service': purchase['pricing_option__name'], 'tracks_membership': purchase['pricing_option__track_retention'],
            'activation_date': iso(purchase['activation_date']), 'expiration_date': iso(purchase['expiration_date']),
            'amount': money(purchase['total_amount'], can_see_money)}


def _freshness(querysets):
    attendance, purchases, sales = querysets
    return {'last_attendance_record_date': iso(attendance.aggregate(day=Max('visit_date'))['day']),
            'last_service_sale_record_date': iso(purchases.aggregate(day=Max('sale_date'))['day']),
            'last_general_sale_record_date': iso(sales.aggregate(day=Max('sale_date'))['day']),
            'coverage_confirmed': False,
            'note': 'Record dates do not prove that all studio reports have been imported.'}


def _group(records):
    grouped = defaultdict(list)
    for record in records:
        grouped[record['client_id']].append(record)
    return grouped


def build_monthly_clients(request, *, today=None, client_id=None, month=None):
    """No rebuilds, writes or case creation. Classification uses authorized evidence only."""
    today = today or timezone.localdate()
    see_money = user_has_capability(request.user, 'can_view_money')
    filters = parse_filters({'month': month.strftime('%Y-%m')} if month else request.query_params, today, see_money)
    month = filters['month']
    previous = shift_month(month, -1)
    stop = month_end(month)
    nav_sites = scoped_site_navigation_for_user(Site.objects.all(), request.user)
    client_scope = scoped_clients(request).filter(site_id__in=nav_sites.values('pk'))
    if client_id is not None:
        client_scope = client_scope.filter(pk=client_id)
    clients = list(client_scope.order_by('pk').values(
        'id', 'name', 'site_id', 'site__name', 'site__country_code', 'mindbody_id', 'email', 'phone'))
    client_ids = [c['id'] for c in clients]
    studio_options = list(authorized_studios(request.user).order_by('site__name', 'name').values('id', 'name', 'site_id', 'site__name'))
    studio_names = {studio['id']: studio['name'] for studio in studio_options}
    purchases_qs = scope_queryset(ServicePurchase.objects.filter(Q(studio__site_id=F('site_id')) | Q(studio__isnull=True), client_id__in=client_ids, client__site_id=F('site_id')),
                                  request, studio_field='studio_id')
    visits_qs = scope_queryset(AttendanceVisit.objects.filter(client_id__in=client_ids, client__site_id=F('site_id'), visit_studio__site_id=F('site_id'), is_active=True),
                              request, studio_field='visit_studio_id')
    sales_qs = scope_queryset(SaleLine.objects.filter(Q(studio__site_id=F('site_id')) | Q(studio__isnull=True), client_id__in=client_ids, client__site_id=F('site_id')),
                             request, studio_field='studio_id')
    snapshots = list(scope_queryset(MembershipMonthStatus.objects.filter(
        Q(studio__site_id=F('site_id')) | Q(studio__isnull=True),
        client_id__in=client_ids, client__site_id=F('site_id'), month=month), request, studio_field='studio_id').values(
            'id', 'client_id', 'studio_id', 'status', 'membership_days', 'previous_membership_days', 'source_purchase_id'))
    # Bulk loads avoid per-client database queries and do not depend on metric rebuild freshness.
    purchases = list(purchases_qs.order_by('sale_date', 'id').values(*PURCHASE_FIELDS))
    purchase_by_id = {p['id']: p for p in purchases}
    purchases_by_client = _group(purchases)
    snapshots_by_client = {s['client_id']: s for s in snapshots}
    lower = previous
    for snapshot in snapshots:
        source = purchase_by_id.get(snapshot['source_purchase_id'])
        if snapshot['status'] == 'not_renewed' and source and source['expiration_date']:
            lower = min(lower, source['expiration_date'] + timedelta(days=1))
    recent_visits = list(visits_qs.filter(visit_date__gte=lower).order_by('visit_date', 'id').values(*VISIT_FIELDS))
    visits_by_client = _group(recent_visits)
    latest_visits = {r['client_id']: r['last'] for r in visits_qs.filter(no_show=False, late_cancel=False).values('client_id').annotate(last=Max('visit_date'))}
    monthly_sales = {r['client_id']: r['total'] for r in _sales_totals(sales_qs, month, stop)}
    lifetime_visits = {r['client_id']: r['total'] for r in visits_qs.filter(
        no_show=False, late_cancel=False, visit_date__lte=today).values('client_id').annotate(total=Count('pk'))}
    lifetime_sales = {r['client_id']: r['total'] for r in _sales_totals(sales_qs, date.min, today)} if see_money else {}
    freshness = _freshness((visits_qs, purchases_qs, sales_qs))
    rows = []
    for client in clients:
        row = _client_row(client, purchases_by_client[client['id']], visits_by_client[client['id']],
                          snapshots_by_client.get(client['id']), purchase_by_id, latest_visits.get(client['id']),
                          monthly_sales.get(client['id'], ZERO), month, previous, stop, today, see_money)
        row['lifetime'] = {
            'attended_visits': lifetime_visits.get(client['id'], 0),
            'service_purchase_rows': sum(counted_purchase(p) and p['sale_date'] <= today for p in purchases_by_client[client['id']]),
            'general_sales_spending': money(lifetime_sales.get(client['id'], ZERO), see_money),
            'currency': row['selected_month']['currency'], 'as_of_date': iso(today),
        }
        row['studios'] = [{'id': studio_id, 'name': studio_names[studio_id]} for studio_id in row['studio_ids'] if studio_id in studio_names]
        search = filters['search'].casefold()
        if search and not any(search in str(row.get(key) or '').casefold() for key in ('client', 'mindbody_id', 'email', 'phone')):
            continue
        if any(filters[key] is not None and row['lifetime'][field] < filters[key] for key, field in (
                ('min_lifetime_visits', 'attended_visits'), ('min_lifetime_purchases', 'service_purchase_rows'))):
            continue
        rows.append(row)
    counts = overview_counts(rows)
    category_summary = overview_counts([row for row in rows if row_matches(row, {**filters, 'category': 'all', **({'activity': 'all'} if filters['segment'] == 'members' else {})})])
    if filters['segment'] == 'trials':
        category_summary['primary_categories'] = {key: sum(row['trial_category'] == key for row in rows if row_matches(row, {**filters, 'category': 'all'})) for key in ('new_member','new_non_member','trial')}
    filtered = [row for row in rows if row_matches(row, filters)]
    filtered_counts = overview_counts(filtered)
    filtered.sort(key=lambda row: (row['client'].casefold(), row['site_id'], row['client_id']))
    field = filters['ordering'].lstrip('-')
    values = [(sort_value(row, field), row) for row in filtered]
    present = [(value, row) for value, row in values if value is not None]
    missing = [row for value, row in values if value is None]
    present.sort(key=lambda pair: pair[0], reverse=filters['ordering'].startswith('-'))
    filtered = [row for _, row in present] + missing
    count = len(filtered)
    page, size = filters['page'], filters['page_size']
    pages = (count + size - 1) // size
    offset = (page - 1) * size
    page_rows = filtered[offset:offset + size]
    history = visits_qs.filter(client_id__in=[row['client_id'] for row in page_rows]).annotate(
        history_rank=Window(expression=RowNumber(), partition_by=[F('client_id')],
                            order_by=[F('visit_date').desc(), F('visit_time_raw').desc(), F('id').desc()])
    ).filter(history_rank__lte=10).order_by('client_id', '-visit_date', '-visit_time_raw', '-id').values(
        'id', 'client_id', 'visit_date', 'visit_time_raw', 'pricing_option__name', 'visit_studio_id', 'visit_studio__name', 'no_show', 'late_cancel')
    history_by_client = _group(history)
    for row in page_rows:
        row['latest_imported_facts']['recent_attendance'] = [
            {'id': visit['id'], 'date': iso(visit['visit_date']), 'time': visit['visit_time_raw'],
             'outcome': 'no_show' if visit['no_show'] else 'late_cancel' if visit['late_cancel'] else 'attended',
             'service': visit['pricing_option__name'], 'studio_id': visit['visit_studio_id'], 'studio': visit['visit_studio__name']}
            for visit in history_by_client[row['client_id']]]
    return {'schema_version': 1,
            'period': {'month': month.strftime('%Y-%m'), 'from': iso(month), 'to': iso(stop),
                       'previous_month': previous.strftime('%Y-%m'), 'as_of_date': iso(today),
                       'is_current_month': month == month_start(today), 'is_future_month': month > month_start(today),
                       'is_provisional': month >= month_start(today)},
            'data_freshness': freshness,
            'total_clients': len(rows), 'count': count, 'page': page, 'page_size': size, 'pages': pages,
            'next_page': page + 1 if page < pages else None, 'previous_page': page - 1 if page > 1 else None,
            'ordering': filters['ordering'], 'counts': counts, 'filtered_counts': filtered_counts,
            'category_summary': {'total': category_summary['unique_clients'], 'categories': category_summary['primary_categories'], 'not_renewed_activity': category_summary['not_renewed_activity']},
            'counts_scope': 'authorized_locations_search_and_lifetime_filters_before_category_filters',
            'category_counts_are_a_partition': True, 'segment_and_indicator_counts_can_overlap': True,
            'results': page_rows,
            'filters': {key: value for key, value in filters.items() if key not in ('month', 'page', 'page_size', 'ordering')},
            'options': {'sites': list(nav_sites.values('id', 'name')),
                        'studios': [{'id': st['id'], 'name': st['name'], 'site_id': st['site_id'], 'site': st['site__name']} for st in studio_options],
                        'categories': list(CATEGORIES), 'segments': ['members', 'non_members', 'trials', 'other'],
                        'non_member_statuses': list(NON_MEMBER_STATES), 'trial': list(TRIAL_FILTERS),
                        'ordering': [n for n in ORDER_FIELDS if n not in ('selected_month_spending', 'lifetime_spending') or see_money]}}


def _sales_totals(queryset, start, end):
    from django.db.models import Sum
    return queryset.filter(sale_date__range=(start, end)).values('client_id').annotate(total=Sum('paid_total'))


def studio_classifications(pairs,studios,days):
    """Internal bulk projection for already-authorized (client, studio) pairs.

    Reuse the exact monthly classifier without history DTOs, money totals, or
    per-client queries. Callers supply studios obtained from authorized_studios.
    """
    wanted={(client_id,studio_id) for client_id,studio_id in pairs if studio_id in days}
    if not wanted:return {}
    studio_ids={studio.pk for studio in studios} & {pair[1] for pair in wanted}
    client_ids={pair[0] for pair in wanted}
    clients={row['id']:row for row in Client.objects.filter(pk__in=client_ids).values(
        'id','site_id','site__name','site__country_code','name','mindbody_id','email','phone')}
    purchases=list(ServicePurchase.objects.filter(client_id__in=client_ids,studio_id__in=studio_ids,
        client__site_id=F('site_id'),studio__site_id=F('site_id')).order_by('sale_date','id').values(*PURCHASE_FIELDS))
    visits=list(AttendanceVisit.objects.filter(client_id__in=client_ids,visit_studio_id__in=studio_ids,is_active=True,
        client__site_id=F('site_id'),visit_studio__site_id=F('site_id')).order_by('visit_date','id').values(*VISIT_FIELDS))
    snapshots=list(MembershipMonthStatus.objects.filter(studio_id__in=studio_ids,client_id__in=client_ids,
        client__site_id=F('site_id'),studio__site_id=F('site_id')).values(
            'id','client_id','studio_id','month','status','membership_days','previous_membership_days','source_purchase_id'))
    purchase_groups=defaultdict(list);visit_groups=defaultdict(list)
    for row in purchases:purchase_groups[(row['client_id'],row['studio_id'])].append(row)
    for row in visits:visit_groups[(row['client_id'],row['visit_studio_id'])].append(row)
    historical_snapshots = defaultdict(list)
    for snapshot in snapshots:
        historical_snapshots[(snapshot['client_id'], snapshot['studio_id'])].append(snapshot)
    snapshot_groups={(row['client_id'],row['studio_id']):row for row in snapshots
        if row['month']==days[row['studio_id']].replace(day=1)}
    available=set(purchase_groups)|set(visit_groups)|{(r['client_id'],r['studio_id']) for r in snapshots}
    # Match studio-scoped profile availability, including historical metrics or
    # general sales, without exposing their amounts or needing per-client checks.
    sales_pairs=SaleLine.objects.filter(client_id__in=client_ids,studio_id__in=studio_ids,
        client__site_id=F('site_id'),studio__site_id=F('site_id')).values_list('client_id','studio_id')
    metric_pairs=ClientStudioMonthlyMetric.objects.filter(client_id__in=client_ids,studio_id__in=studio_ids,
        client__site_id=F('site_id'),studio__site_id=F('site_id')).values_list('client_id','studio_id')
    available.update(sales_pairs.order_by().union(metric_pairs.order_by()))
    result={}
    for key in wanted:
        client_id,studio_id=key
        if studio_id not in studio_ids or client_id not in clients or key not in available:continue
        day=days[studio_id];month=day.replace(day=1);items=purchase_groups[key]
        row=_client_row(clients[client_id],items,visit_groups[key],snapshot_groups.get(key),
            {p['id']:p for p in items},None,ZERO,month,shift_month(month,-1),month_end(month),day,False)
        # These scoped history rows are already loaded for classification.
        # Reuse them for trial follow-up relevance without additional queries.
        trial_days=[v['visit_date'] for v in visit_groups[key]
            if trial_flag(v) and not conflicting_flags(v) and attended(v)
            and v['pricing_option__site_id']==v['site_id'] and v['visit_date']<=day]
        trial_day=min(trial_days) if trial_days else None
        after_trial=next((p for p in reversed(items) if trial_day and
            trial_day<=p['sale_date']<=day and counted_purchase(p)),None)
        row['_trial_evidence']=(trial_day,{
            'sale_date':after_trial['sale_date'],
            'pricing_option__track_retention':after_trial['pricing_option__track_retention'],
        } if after_trial else None)
        row['_followup_history'] = _historical_followup(clients[client_id], items, visit_groups[key],
            historical_snapshots[key], row, day)
        result[key]=row
    return result


def _historical_followup(client, purchases, visits, snapshots, current, today):
    """Read-only meaningful situation; event/expiry months include inactivity.

    This internal projection never changes monthly dashboard categories. Reuse
    already-scoped history and examine boundary months without per-card queries.
    """
    if current['category'] in MEMBER_CATEGORIES.values():
        return None
    items = [p for p in purchases if counted_purchase(p) and p['sale_date'] <= today]
    history = [v for v in visits if attended(v) and v['visit_date'] <= today
               and (v['pricing_option_id'] is None or v['pricing_option__site_id'] == v['site_id'])]
    months = {today.replace(day=1)}
    for value in [v['visit_date'] for v in history] + [
            d for p in items for d in (p['sale_date'], p['activation_date'], p['expiration_date']) if d]:
        month = value.replace(day=1)
        months.update((month, shift_month(month, 1)))
    by_month = {s['month']: s for s in snapshots if s['month'] <= today.replace(day=1)}
    months.update(by_month)
    latest = None
    latest_month = None
    for month in sorted((m for m in months if m <= today.replace(day=1)), reverse=True):
        row = _client_row(client, items, history, by_month.get(month), {p['id']: p for p in items},
            None, ZERO, month, shift_month(month, -1), min(month_end(month), today), today, False)
        if row['category'] == 'other':
            continue
        if latest is None:
            latest = row
            latest_month = month
        if row['category'] == 'not_renewed':
            source = row['membership']['source_purchase']
            expiry = date.fromisoformat(source['expiration_date']) if source and source['expiration_date'] else None
            # Subsequent service purchases are genuine developments.
            if not expiry or not any(p['sale_date'] > expiry for p in items):
                source_row = next((p for p in items if source and p['id'] == source['id']), None)
                activity = _not_renewed_activity('not_renewed', source_row, history, today, False)
                return {'reason': 'not_renewed_' + (activity['status'] or 'unknown'),
                        'month': month.strftime('%Y-%m')}
            break
        if row['category'] in ('new_member', 'retained_member', 'reactivated_member'):
            break
    if current['category'] == 'other' and latest:
        return {'reason': latest['category'], 'month': latest_month.strftime('%Y-%m')}
    return None


def _client_row(client, purchases, visits, snapshot, purchase_by_id, last_attendance, sales_total,
                month, previous, stop, today, see_money):
    warnings = []
    month_visits = [v for v in visits if month <= v['visit_date'] <= stop]
    actual = [v for v in month_visits if attended(v)]
    previous_actual = [v for v in visits if previous <= v['visit_date'] < month and attended(v)]
    month_purchases = [p for p in purchases if month <= p['sale_date'] <= stop]
    previous_purchases = [p for p in purchases if previous <= p['sale_date'] < month]
    qualifying = [p for p in purchases if positive_purchase(p) and not trial_flag(p)]
    first_date = qualifying[0]['sale_date'] if qualifying else None
    first_day = [p for p in qualifying if p['sale_date'] == first_date]
    new_non_member = bool(first_date and month <= first_date <= stop
                          and not any(p['pricing_option__track_retention'] for p in first_day))
    previous_non_member_visits = [v for v in previous_actual if known_non_member(v)]
    non_member_visits = [v for v in actual if known_non_member(v)]
    previous_non_member_purchases = [p for p in previous_purchases if known_non_member(p) and positive_purchase(p)]
    non_member_purchases = [p for p in month_purchases if known_non_member(p) and positive_purchase(p)]
    previous_activity = bool(previous_non_member_visits or previous_non_member_purchases)
    current_activity = bool(non_member_visits or non_member_purchases)
    continuity = non_member_transition(previous_activity, current_activity, new_non_member)
    days = coverage(purchases, month)
    previous_days = coverage(purchases, previous)
    status = snapshot['status'] if snapshot else None
    status_source = 'monthly_snapshot' if snapshot else 'scoped_purchase_coverage'
    snapshot_source = purchase_by_id.get(snapshot['source_purchase_id']) if snapshot else None
    if snapshot and snapshot['source_purchase_id'] and not snapshot_source:
        warnings.append('membership_source_outside_selected_scope')
    if snapshot_source and (conflicting_flags(snapshot_source) or snapshot_source['sale_date'] > stop
                            or snapshot_source['client_id'] != client['id'] or snapshot_source['site_id'] != client['site_id']):
        warnings.append('inconsistent_membership_snapshot_source')
        status = None
        status_source = 'unresolved_snapshot'
        snapshot_source = None
    if not snapshot and (days >= 15 or previous_days >= 15):
        historical = days >= 15 and previous_days < 15 and has_earlier_member_month(purchases, previous)
        status = membership_transition(days >= 15, previous_days >= 15, historical)
        warnings.append('membership_snapshot_missing_derived_from_scoped_purchases')
        sources = covering_memberships(purchases, month if days >= 15 else previous)
        snapshot_source = sources[-1] if sources else None
    if snapshot and status in ('retained', 'new', 'reactivated') and days < 15:
        warnings.append('snapshot_membership_differs_from_scoped_purchase_coverage')
    if snapshot and status == 'retained' and previous_days < 15:
        warnings.append('snapshot_previous_month_differs_from_scoped_purchase_coverage')
    if snapshot and status == 'not_renewed' and days >= 15:
        warnings.append('snapshot_membership_may_need_refresh')
    if snapshot and any(code in warnings for code in ['inconsistent_membership_snapshot_source',
            'snapshot_membership_differs_from_scoped_purchase_coverage','snapshot_previous_month_differs_from_scoped_purchase_coverage','snapshot_membership_may_need_refresh']):
        historical = days >= 15 and previous_days < 15 and has_earlier_member_month(purchases, previous)
        status = membership_transition(days >= 15, previous_days >= 15, historical) if days >= 15 or previous_days >= 15 else None
        status_source = 'scoped_purchase_coverage'
        sources = covering_memberships(purchases, month if days >= 15 else previous)
        snapshot_source = sources[-1] if sources else None
    if 0 < days < 15:
        warnings.append('tracked_coverage_below_monthly_member_threshold')
    if any(v['pricing_option_id'] is None for v in actual):
        warnings.append('attendance_pricing_option_unknown')
    if any(p['expiration_date'] and p['expiration_date'] < (p['activation_date'] or p['sale_date'])
           for p in month_purchases if positive_purchase(p)):
        warnings.append('invalid_purchase_validity_dates')
    if any(conflicting_flags(v) for v in month_visits) or any(conflicting_flags(p) for p in month_purchases):
        warnings.append('conflicting_trial_and_membership_flags')
    activity = _not_renewed_activity(status, snapshot_source, visits, stop, see_money)
    if status == 'not_renewed' and activity['status'] == 'unknown':
        warnings.append('not_renewed_expiry_evidence_unavailable')
    # Membership lifecycle takes precedence over supplemental pack activity.
    # Preserve purchase/attendance facts, but never create a competing pack status.
    tracked_month_purchases = [p for p in month_purchases if p['pricing_option__track_retention'] and not conflicting_flags(p) and positive_purchase(p)]
    membership_cohort = bool(status or days or previous_days or tracked_month_purchases)
    if membership_cohort:
        continuity = None
        new_non_member = False
    trial = _trial_facts(month_visits, purchases, stop, today, see_money)
    if status in MEMBER_CATEGORIES:
        primary = MEMBER_CATEGORIES[status]
    elif continuity:
        primary = continuity
    elif trial['attended_count']:
        primary = 'trial'
    else:
        primary = 'other'
    segments = []
    if membership_cohort:
        segments.append('members')
    if continuity:
        segments.append('non_members')
    if trial['attended_count']:
        segments.append('trials')
    if primary == 'other':
        segments.append('other')
    absence_based = continuity == 'abandoned_non_member' or (status == 'not_renewed' and activity['status'] in ('inactive', 'unknown'))
    if absence_based:
        warnings.append('absence_is_recorded_evidence_not_confirmed_departure')
    if new_non_member:
        # First imported positive non-trial sale is an independent fact, even if membership wins.
        new_indicator = True
    else:
        new_indicator = False
    latest = qualifying[-1] if qualifying else None
    latest_recorded = purchases[-1] if purchases else None
    products = []
    for purchase in purchases:
        if not known_non_member(purchase) or not positive_purchase(purchase) or purchase['sale_date'] > stop:
            continue
        active_from = purchase['activation_date'] or purchase['sale_date']
        expiry = purchase['expiration_date']
        if expiry and expiry < month:
            continue
        products.append({**purchase_fact(purchase, see_money),
                         'valid_at_month_end': (active_from <= stop <= expiry) if expiry else None,
                         'remaining_credits': None})
    # Multiple currencies are never added into a cross-site money total.
    currency = {'DO': 'DOP', 'ES': 'EUR'}.get(client['site__country_code'])
    current_studios = {v['visit_studio_id'] for v in month_visits} | {p['studio_id'] for p in month_purchases}
    previous_studios = {v['visit_studio_id'] for v in previous_actual} | {p['studio_id'] for p in previous_purchases}
    if snapshot:
        current_studios.add(snapshot['studio_id'])
    current_studios.update(p['studio_id'] for p in covering_memberships(purchases, month))
    return {'client_id': client['id'], 'site_id': client['site_id'], 'site': client['site__name'],
            'client': client['name'], 'mindbody_id': client['mindbody_id'], 'email': client['email'], 'phone': client['phone'],
            'category': primary, 'trial_category': 'new_member' if trial['converted_to_member_within_30_days'] else 'new_non_member' if trial['converted_within_30_days'] else 'trial', 'segments': segments, 'membership_status': status,
            'studio_ids': sorted((current_studios | previous_studios) - {None}),
            'selected_month_studio_ids': sorted(current_studios - {None}),
            'previous_month_studio_ids': sorted(previous_studios - {None}),
            'membership': {'status': status, 'source': status_source,
                           'snapshot_id': snapshot['id'] if snapshot else None,
                           'recorded_snapshot_status': snapshot['status'] if snapshot else None,
                           'snapshot_membership_days': snapshot['membership_days'] if snapshot else None,
                           'previous_snapshot_membership_days': snapshot['previous_membership_days'] if snapshot else None,
                           'scoped_coverage_days': days, 'previous_scoped_coverage_days': previous_days,
                           'monthly_member_threshold': 15,
                           'positive_tracked_purchases_in_month': len(tracked_month_purchases),
                           'latest_purchase_in_month': purchase_fact(tracked_month_purchases[-1], see_money) if tracked_month_purchases else None,
                           'has_tracked_purchase_history': any(p['pricing_option__track_retention'] and not conflicting_flags(p) and positive_purchase(p) for p in purchases),
                           'source_purchase': purchase_fact(snapshot_source, see_money),
                           'not_renewed_activity': activity},
            'non_member': {'status': continuity, 'first_known_positive_non_trial_purchase_date': iso(first_date),
                           'new_non_member_purchase_in_month': new_indicator,
                           'previous_month_activity': previous_activity, 'current_month_activity': current_activity,
                           'previous_attendance_count': len(previous_non_member_visits), 'attendance_count': len(non_member_visits),
                           'previous_purchase_count': len(previous_non_member_purchases), 'purchase_count': len(non_member_purchases),
                           'products': products},
            'trial': trial,
            'trial_history': _trial_facts([v for v in visits if v['visit_date'] <= today],
                [p for p in purchases if p['sale_date'] <= today], today, today, see_money),
            'selected_month': {'bookings': len(month_visits), 'attended_visits': len(actual),
                               'no_shows': sum(v['no_show'] for v in month_visits),
                               'late_cancels': sum(v['late_cancel'] and not v['no_show'] for v in month_visits),
                               'service_purchase_rows': sum(counted_purchase(p) for p in month_purchases),
                               'qualifying_non_trial_purchases': sum(counted_purchase(p) for p in month_purchases),
                               'currency': currency, 'general_sales_spending': money(sales_total, see_money),
                               'service_purchase_amount': money(sum((p['total_amount'] for p in month_purchases), ZERO), see_money),
                               'attendance_revenue': money(sum((v['revenue'] or ZERO for v in actual), ZERO), see_money)},
            'latest_imported_facts': {'last_attended_date': iso(last_attendance),
                                      'last_service_record_date': iso(latest_recorded['sale_date']) if latest_recorded else None,
                                      'last_qualifying_non_trial_purchase': purchase_fact(latest, see_money),
                                      'recent_purchases': [purchase_fact(p, see_money) for p in reversed(purchases[-6:])],
                                      'scope_only': True},
            'is_provisional': month >= month_start(today) or absence_based or bool(warnings)
                              or bool(trial['attended_count'] and (not trial['conversion_window_elapsed'] or not trial['converted_within_30_days'])),
            'evidence_warnings': sorted(set(warnings))}


def _not_renewed_activity(status, source, visits, stop, see_money):
    result = {'status': None, 'from': None, 'to': iso(stop), 'attended_visits': 0, 'paid_visits': 0, 'unpaid_visits': 0,
              'attendance_revenue': None}
    if status != 'not_renewed':
        return result
    if not source or not source['expiration_date']:
        result['status'] = 'unknown'
        return result
    start = source['expiration_date'] + timedelta(days=1)
    eligible = [v for v in visits if start <= v['visit_date'] <= stop and attended(v)]
    paid = sum((v['revenue'] or ZERO) > 0 for v in eligible)
    unpaid = len(eligible) - paid
    result.update(status=post_expiration_activity(paid, unpaid), **{'from': iso(start)},
                  attended_visits=len(eligible), paid_visits=paid, unpaid_visits=unpaid,
                  attendance_revenue=money(sum((v['revenue'] or ZERO for v in eligible), ZERO), see_money))
    return result


def _trial_facts(visits, purchases, stop, today, see_money):
    booked = [v for v in visits if trial_flag(v)]
    actual = [v for v in booked if attended(v)]
    first = actual[0]['visit_date'] if actual else None
    window_end = first + timedelta(days=30) if first else None
    paid = [p for p in purchases if first and p['sale_date'] >= first
            and p['total_amount'] > 0 and not trial_flag(p)]
    within = [p for p in paid if p['sale_date'] <= window_end] if first else []
    members = [p for p in within if p['pricing_option__track_retention']]
    return {'bookings': len(booked), 'attended_count': len(actual),
            'no_shows': sum(v['no_show'] for v in booked), 'late_cancels': sum(v['late_cancel'] and not v['no_show'] for v in booked),
            'first_attended_date': iso(first), 'conversion_window_end': iso(window_end),
            'converted_within_30_days': bool(within) if first else None,
            'converted_to_member_within_30_days': bool(members) if first else None,
            'conversion_window_elapsed': today >= window_end if window_end else None,
            'conversion_import_coverage_confirmed': False,
            'first_conversion_purchase': purchase_fact(within[0], see_money) if within else None,
            'membership_conversion_purchase': purchase_fact(members[0], see_money) if members else None,
            'latest_purchase_after_trial': purchase_fact(paid[-1], see_money) if paid else None,
            'later_purchase_outside_30_days': bool(paid and not within),
            'window_extends_past_selected_month': bool(window_end and window_end > stop)}


def trial_matches(row, value):
    trial = row['trial']
    return {'all': True, 'attended': trial['attended_count'] > 0,
            'not_converted': trial['attended_count'] > 0 and not trial['converted_within_30_days'],
            'converted_member': bool(trial['converted_to_member_within_30_days']),
            'converted_non_member': bool(trial['converted_within_30_days'] and not trial['converted_to_member_within_30_days']),
            'booked_not_attended': trial['bookings'] > 0 and trial['attended_count'] == 0,
            'late_purchase': trial['later_purchase_outside_30_days']}[value]


def row_matches(row, filters):
    return ((filters['segment'] == 'all' or filters['segment'] in row['segments'])
            and (filters['category'] == 'all' or (row['trial_category'] if filters['segment']=='trials' else row['category']) == filters['category'])
            and (filters['membership_status'] == 'all' or (row['membership_status'] or 'none') == filters['membership_status'])
            and (filters['non_member_status'] == 'all' or row['non_member']['status'] == filters['non_member_status'])
            and (filters['activity'] == 'all' or row['membership']['not_renewed_activity']['status'] == filters['activity'])
            and trial_matches(row, filters['trial']))


def overview_counts(rows):
    primary = Counter(row['category'] for row in rows)
    segments = Counter(segment for row in rows for segment in row['segments'])
    membership = Counter(row['membership_status'] for row in rows if row['membership_status'])
    non_members = Counter(row['non_member']['status'] for row in rows if row['non_member']['status'])
    activity = Counter(row['membership']['not_renewed_activity']['status'] for row in rows if row['membership_status'] == 'not_renewed')
    return {'unique_clients': len(rows), 'primary_categories': {name: primary[name] for name in CATEGORIES},
            'segments': {name: segments[name] for name in ('members', 'non_members', 'trials', 'other')},
            'membership_status': {name: membership[name] for name in MEMBER_CATEGORIES},
            'non_member_status': {name: non_members[name] for name in NON_MEMBER_STATES},
            'not_renewed_activity': {name: activity[name] for name in ('attending_paid', 'attending_unpaid', 'inactive', 'unknown')},
            'trial': {name: sum(trial_matches(row, name) for row in rows) for name in TRIAL_FILTERS},
            'indicators': {'new_non_member_purchase_in_month': sum(row['non_member']['new_non_member_purchase_in_month'] for row in rows),
                           'partial_membership_coverage': sum(0 < row['membership']['scoped_coverage_days'] < 15 for row in rows),
                           'unknown_attendance_pricing': sum('attendance_pricing_option_unknown' in row['evidence_warnings'] for row in rows),
                           'conflicting_pricing_flags': sum('conflicting_trial_and_membership_flags' in row['evidence_warnings'] for row in rows)},
            'membership_sources': dict(Counter(row['membership']['source'] for row in rows if row['membership_status']))}


def sort_value(row, field):
    return {'client': row['client'].casefold(), 'category': CATEGORIES.index(row['category']),
            'last_attendance_date': row['latest_imported_facts']['last_attended_date'],
            'latest_purchase_date': row['latest_imported_facts']['last_service_record_date'],
            'monthly_visits': row['selected_month']['attended_visits'],
            'monthly_service_purchases': row['selected_month']['service_purchase_rows'],
            'selected_month_spending': row['selected_month']['general_sales_spending'],
            'lifetime_visits': row['lifetime']['attended_visits'],
            'lifetime_purchases': row['lifetime']['service_purchase_rows'],
            'lifetime_spending': row['lifetime']['general_sales_spending'],
            'membership_days': row['membership']['scoped_coverage_days']}[field]
