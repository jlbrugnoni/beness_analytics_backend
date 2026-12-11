from datetime import date
from decimal import Decimal

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from core_data.models import SaleLine, Site, PricingOption
from .test_client_overview import MonthlyClientOverviewFixtures


class ClientLifetimeTests(MonthlyClientOverviewFixtures, TestCase):
    def sale(self, client, day, amount, studio=None):
        self.sequence += 1
        return SaleLine.objects.create(site=self.site, studio=studio or self.a, client=client,
            sale_date=day, paid_total=Decimal(str(amount)), item_name='Recorded payment',
            natural_key=f'lifetime-sale-{self.sequence}', current_row_hash=f'lifetime-sale-{self.sequence}')

    def allow_money(self):
        self.profile.can_view_money = True
        self.profile.save()

    def test_trials_are_attendance_but_not_purchase_counts_and_history_is_preserved(self):
        client = self.make_client()
        trial = self.purchase(client, date(2026, 10, 5), option=self.trial, total_amount=15)
        self.purchase(client, date(2026, 10, 10), quantity=12, total_amount=120)
        self.purchase(client, date(2026, 10, 11), quantity=-1, total_amount=-120)
        self.purchase(client, date(2026, 10, 12), quantity=1, total_amount=-10)
        self.visit(client, date(2026, 10, 5), option=self.trial)
        self.visit(client, date(2026, 10, 10))
        self.visit(client, date(2026, 10, 11), no_show=True)
        self.visit(client, date(2026, 10, 12), late_cancel=True)
        self.visit(client, date(2026, 10, 13), is_active=False)
        row = self.rows()[client.pk]
        self.assertEqual(row['selected_month']['attended_visits'], 2)
        self.assertEqual(row['selected_month']['service_purchase_rows'], 1)
        self.assertEqual(row['selected_month']['qualifying_non_trial_purchases'], 1)
        self.assertEqual(row['lifetime']['attended_visits'], 2)
        self.assertEqual(row['lifetime']['service_purchase_rows'], 1)
        self.assertIn(trial.pk, [p['id'] for p in row['latest_imported_facts']['recent_purchases']])

    def test_lifetime_is_current_history_not_the_selected_month_and_excludes_future_records(self):
        client = self.make_client()
        for day in [date(2026, 8, 1), date(2026, 10, 1), date(2026, 11, 21), date(2026, 11, 22)]:
            self.purchase(client, day)
            self.visit(client, day)
        historical = self.rows(month='2026-10')[client.pk]
        current = self.rows(month='2026-11')[client.pk]
        older = self.rows(month='2026-08')[client.pk]
        self.assertEqual(historical['lifetime'], current['lifetime'])
        self.assertEqual(current['lifetime'], older['lifetime'])
        self.assertEqual(current['lifetime']['attended_visits'], 3)
        self.assertEqual(current['lifetime']['service_purchase_rows'], 3)
        self.assertEqual(current['lifetime']['as_of_date'], '2026-11-21')
        self.assertEqual(historical['selected_month']['attended_visits'], 1)

    def test_spending_uses_general_sales_including_trial_payments_and_net_refunds(self):
        self.allow_money()
        client = self.make_client()
        self.purchase(client, date(2026, 10, 1), total_amount=350)
        self.sale(client, date(2026, 8, 1), 90)
        self.sale(client, date(2026, 10, 5), 15)  # Trial payment stays in money totals.
        self.sale(client, date(2026, 10, 6), -5)
        self.sale(client, date(2026, 11, 21), 20)
        self.sale(client, date(2026, 11, 22), 200)
        self.sale(client, date(2026, 10, 5), 1000, studio=self.b)
        row = self.rows(studio=self.a.pk)[client.pk]
        self.assertEqual(row['lifetime']['general_sales_spending'], 120)
        self.assertEqual(row['selected_month']['general_sales_spending'], 10)
        self.assertEqual(row['lifetime']['currency'], 'EUR')

    def test_money_permissions_apply_to_values_and_both_spending_orderings(self):
        client = self.make_client()
        self.sale(client, date(2026, 10, 1), 50)
        data = self.get().data
        self.assertIsNone(data['results'][0]['lifetime']['general_sales_spending'])
        for ordering in ['lifetime_spending', '-lifetime_spending', '-selected_month_spending']:
            self.assertEqual(self.get(ordering=ordering).status_code, 403)
        self.assertNotIn('lifetime_spending', data['options']['ordering'])
        self.assertNotIn('selected_month_spending', data['options']['ordering'])
        self.assertEqual(self.get(min_lifetime_visits='0').status_code, 200)

    def test_sorting_and_minimums_apply_before_counts_categories_and_pagination(self):
        clients = [self.make_client(name) for name in ['Zulu', 'Middle', 'Alpha']]
        for count, client in enumerate(clients, 1):
            for _ in range(count):
                self.visit(client, date(2026, 10, 1))
                self.purchase(client, date(2026, 10, 1))
        params = dict(ordering='-lifetime_visits', min_lifetime_visits=2,
                      min_lifetime_purchases=2, page_size=1)
        first = self.get(**params).data
        second = self.get(**params, page=2).data
        self.assertEqual(first['count'], 2)
        self.assertEqual(first['total_clients'], 2)
        self.assertEqual(first['category_summary']['total'], 2)
        self.assertEqual(first['results'][0]['client_id'], clients[2].pk)
        self.assertEqual(second['results'][0]['client_id'], clients[1].pk)
        self.assertEqual(self.get(ordering='lifetime_purchases').data['results'][0]['client_id'], clients[0].pk)
        self.assertEqual(self.get(min_lifetime_purchases=4).data['count'], 0)

    def test_spending_ordering_is_lifetime_instead_of_monthly(self):
        self.allow_money()
        first = self.make_client('First')
        second = self.make_client('Second')
        self.sale(first, date(2026, 9, 1), 100)
        self.sale(second, date(2026, 10, 1), 20)
        self.assertEqual(self.get(ordering='-lifetime_spending').data['results'][0]['client_id'], first.pk)
        self.assertEqual(self.get(ordering='-selected_month_spending').data['results'][0]['client_id'], second.pk)

    def test_scope_applies_to_all_lifetime_totals(self):
        self.allow_money()
        client = self.make_client()
        for studio in [self.a, self.b]:
            self.purchase(client, date(2026, 10, 1), studio=studio)
            self.visit(client, date(2026, 10, 1), studio=studio)
            self.sale(client, date(2026, 10, 1), 20, studio=studio)
        row = self.rows()[client.pk]
        self.assertEqual(row['lifetime']['attended_visits'], 1)
        self.assertEqual(row['lifetime']['service_purchase_rows'], 1)
        self.assertEqual(row['lifetime']['general_sales_spending'], 20)
        self.assertEqual(self.get(studio=self.b.pk).status_code, 404)
        self.profile.allowed_studios.add(self.b)
        all_studios = self.rows()[client.pk]['lifetime']
        selected = self.rows(studio=self.a.pk)[client.pk]['lifetime']
        self.assertEqual(all_studios['attended_visits'], 2)
        self.assertEqual(all_studios['service_purchase_rows'], 2)
        self.assertEqual(all_studios['general_sales_spending'], 40)
        self.assertEqual(selected, row['lifetime'])

    def test_inconsistent_price_site_does_not_create_purchase_counts(self):
        other = Site.objects.create(name='Other site', country_code='DO')
        option = PricingOption.objects.create(site=other, name='Foreign option')
        client = self.make_client()
        self.purchase(client, date(2026, 10, 1), option=option)
        row = self.rows()[client.pk]
        self.assertEqual(row['lifetime']['service_purchase_rows'], 0)
        self.assertEqual(row['selected_month']['service_purchase_rows'], 0)

    def test_minimum_validation_and_zero(self):
        client = self.make_client()
        self.visit(client, date(2026, 10, 1))
        for field in ['min_lifetime_visits', 'min_lifetime_purchases']:
            for invalid in ['-1', '1.5', '1e3', '1000000000', 'no']:
                self.assertEqual(self.get(**{field: invalid}).status_code, 400)
            self.assertEqual(self.get(**{field: '0'}).data['count'], 1)
            self.assertEqual(self.get(**{field: ''}).data['count'], 1)

    def test_bulk_lifetime_aggregates_do_not_add_queries_per_client_or_write_data(self):
        self.allow_money()
        first = self.make_client()
        self.visit(first, date(2026, 10, 1))
        self.sale(first, date(2026, 10, 1), 15)
        with CaptureQueriesContext(connection) as small:
            self.assertEqual(self.get().status_code, 200)
        for index in range(20):
            client = self.make_client(f'Historical {index}')
            self.visit(client, date(2026, 10, 1))
            self.sale(client, date(2026, 10, 1), 15)
        with CaptureQueriesContext(connection) as large:
            result = self.get().data
        self.assertEqual(result['count'], 21)
        self.assertLessEqual(len(large), len(small) + 2)
        self.assertFalse(any(q['sql'].lstrip().upper().startswith(('INSERT', 'UPDATE', 'DELETE')) for q in large))
