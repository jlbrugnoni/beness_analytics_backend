import csv
import io
from datetime import date, datetime, timezone
from decimal import Decimal
from unittest.mock import patch
from unittest import skipUnless
from django.contrib.auth.models import Group
from core_data.capabilities import ALL_CAPABILITIES
from core_data.models import GroupAccessProfile
from django.db import connection
from django.test import TestCase
from django.test import TransactionTestCase
from django.db import DatabaseError
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from rest_framework.test import APIClient
from core_data.models import (Site, Studio, Client, PricingOption, ServiceCategory,
    ServicePurchase, AttendanceVisit, CustomUser, UserAccessProfile)
from analytics.models import MembershipMonthStatus
from analytics.performance_classification import service_kind


class StudioPerformanceTests(TestCase):
    def setUp(self):
        self.clock = patch('analytics.performance.timezone.now', return_value=datetime(2026, 11, 30, 12, tzinfo=timezone.utc))
        self.clock.start(); self.addCleanup(self.clock.stop)
        self.site = Site.objects.create(name='Report QA', country_code='DO')
        self.a = Studio.objects.create(site=self.site, name='Visible')
        self.b = Studio.objects.create(site=self.site, name='Hidden')
        self.other = Site.objects.create(name='Other country', country_code='ES')
        self.foreign = Studio.objects.create(site=self.other, name='Foreign')
        self.person = Client.objects.create(site=self.site, name='Private Person')
        self.category = ServiceCategory.objects.create(site=self.site, name='Group classes')
        self.pack = PricingOption.objects.create(site=self.site, name='Pack five', service_category=self.category, performance_kind='group_package')
        self.single = PricingOption.objects.create(site=self.site, name='Single class', service_category=self.category)
        self.member = PricingOption.objects.create(site=self.site, name='Membership', track_retention=True)
        self.trial = PricingOption.objects.create(site=self.site, name='Trial', is_trial_class=True)
        self.private = PricingOption.objects.create(site=self.site, name='Generic pack', performance_kind='private')
        self.massage = PricingOption.objects.create(site=self.site, name='Massage', performance_kind='massage')
        self.user = CustomUser.objects.create_user(email='report@example.test', password='test')
        self.profile = UserAccessProfile.objects.get_or_create(user=self.user)[0]
        self.profile.allowed_studios.add(self.a)
        self.grant('can_view_monthly_dashboard', 'can_view_retention_dashboard', 'can_view_conversion_dashboard',
                   'can_view_attendance_dashboard', 'can_view_money', 'can_view_revenue_dashboard')
        self.api = APIClient(); self.api.force_authenticate(self.user)
        self.url = reverse('analytics-studio-performance')
        self.serial = 0

    def grant(self, *names):
        UserAccessProfile.objects.filter(pk=self.profile.pk).update(**{name: True for name in names})

    def purchase(self, option, amount, sold='2026-01-10', activation=None, studio=None, quantity=1):
        self.serial += 1
        return ServicePurchase.objects.create(site=self.site, studio=studio or self.a, client=self.person,
            pricing_option=option, natural_key=f'purchase-{self.serial}', current_row_hash='hash',
            sale_date=date.fromisoformat(sold), activation_date=date.fromisoformat(activation) if activation else None,
            total_amount=Decimal(str(amount)), quantity=quantity)

    def visit(self, day='2026-01-10', studio=None, option=None, **kwargs):
        self.serial += 1
        return AttendanceVisit.objects.create(site=self.site, visit_studio=studio or self.a, client=self.person,
            natural_key=f'visit-{self.serial}', current_row_hash='hash', pricing_option=option,
            visit_date=date.fromisoformat(day), visit_time_raw='10:00', **kwargs)

    def snapshot(self, status='retained', month='2026-01-01', **kwargs):
        return MembershipMonthStatus.objects.create(site=self.site, studio=self.a, client=self.person,
            month=date.fromisoformat(month), status=status, current_month_member=status != 'not_renewed',
            previous_month_member=status in ('retained', 'not_renewed'), **kwargs)

    def report(self, **params):
        return self.api.get(self.url, {'site': self.site.pk, 'month': '2026-03', 'months': 3, **params})

    def test_activation_and_sale_timing_full_values_refunds_and_counts(self):
        self.purchase(self.member, 100, sold='2025-12-15', activation='2026-01-05')
        self.purchase(self.member, 200, sold='2026-02-10', activation='2026-03-05')
        self.purchase(self.pack, 150, quantity=5)
        self.purchase(self.pack, -20, quantity=-1)
        self.purchase(self.single, 10)
        self.purchase(self.private, 60)
        self.purchase(self.massage, 25)
        self.purchase(self.trial, 5)
        self.snapshot()
        response = self.report(); self.assertEqual(response.status_code, 200, response.data)
        jan, feb, mar = response.data['months']
        self.assertEqual(jan['sales']['membership'], '100.00')
        self.assertEqual(jan['sales']['group_package'], '130.00')
        self.assertEqual(jan['sales']['total'], '330.00')
        self.assertEqual(jan['purchases']['group_package'], 1)
        self.assertEqual(jan['purchases']['total'], 4)
        self.assertEqual(jan['sales_units']['total'], 6)
        self.assertEqual(jan['sales_units']['membership'], 1)
        self.assertEqual(jan['sales_units']['trial'], 1)
        self.assertEqual(jan['sales_units']['group_package'], 1)
        self.assertEqual(feb['sales_units']['membership'], 0)
        self.assertEqual(mar['sales_units']['membership'], 1)
        self.assertEqual(jan['retention']['current_members'], 1)
        self.assertEqual(jan['retention']['rate'], 100)
        self.assertEqual(feb['sales']['membership'], '0.00')
        self.assertEqual(mar['sales']['membership'], '200.00')

    def test_service_units_activation_only_month_preserves_counts_without_money(self):
        self.purchase(self.member, 100, sold='2025-12-15', activation='2026-01-05')
        self.purchase(self.member, -100, sold='2025-12-16', activation='2026-01-05', quantity=-1)
        self.purchase(self.member, 30, sold='2025-12-17', activation=None)
        UserAccessProfile.objects.filter(pk=self.profile.pk).update(can_view_money=False)
        response = self.report()
        self.assertEqual(response.status_code, 200)
        january = response.data['months'][0]
        self.assertNotIn('sales', january)
        self.assertEqual(january['sales_units']['membership'], 1)
        self.assertEqual(january['sales_units']['total'], 1)
        self.assertIsNone(response.data['months'][1]['sales_units']['total'])

    def test_month_slots_year_boundary_missing_and_invalid_parameters(self):
        response = self.report(month='2026-01', months=12)
        self.assertEqual(len(response.data['months']), 12)
        self.assertEqual(response.data['months'][0]['month'], '2025-02-01')
        self.assertIsNone(response.data['months'][0]['purchases']['total'])
        for params in ({'month':'2026-13'}, {'month':'0000-01'}, {'month':'2026-12'}, {'months':4}, {'site':'bad'}):
            self.assertEqual(self.report(**params).status_code, 400)
        self.assertEqual(self.api.get(self.url).status_code, 400)

    def test_partial_and_zero_denominator(self):
        self.visit('2026-11-01')
        self.snapshot(status='new', month='2026-11-01')
        response = self.report(month='2026-11')
        row = response.data['months'][-1]
        self.assertTrue(row['partial'])  # Current month is not a completed period yet.
        self.assertIsNone(row['retention']['rate'])
        self.assertIsNone(row['conversion']['rate'])
        with patch('analytics.performance.timezone.now', return_value=datetime(2026,11,15,12,tzinfo=timezone.utc)):
            self.assertTrue(self.report(month='2026-11').data['months'][-1]['partial'])

    def test_ambiguous_membership_not_hardcoded_and_missing_activation(self):
        unknown = PricingOption.objects.create(site=self.site, name='Membresía (4 x semana)')
        self.purchase(unknown, 40)
        self.purchase(self.member, 90)
        data = self.report().data
        row = data['months'][0]
        self.assertEqual(row['sales']['pending_sale_date_value'], '40.00')
        self.assertEqual(row['sales']['total'], '0.00')
        self.assertFalse(row['sales']['complete'])
        self.assertEqual(data['warnings']['unallocated_membership_value'], '90.00')
        self.assertEqual(row['purchases']['pending_classification'], 1)

    def test_explicit_kind_and_flag_conflicts_and_category_evidence(self):
        self.assertEqual(service_kind(self.private), ('private', None))
        self.member.performance_kind = 'group_single'
        self.assertIsNone(service_kind(self.member)[0])
        category = ServiceCategory.objects.create(site=self.site, name='Clase privada de pilates')
        self.pack.performance_kind = ''; self.pack.name = 'Bono 5 clases'; self.pack.service_category = category
        self.assertEqual(service_kind(self.pack)[0], 'private')
        self.pack.service_category = self.category; self.pack.name = 'Generic'
        self.assertIsNone(service_kind(self.pack)[0])
        self.pack.performance_kind = 'corrupt'; self.assertIsNone(service_kind(self.pack)[0])

    def test_attendance_outcomes_and_private_vs_massages(self):
        self.visit(visit_type='Clase privada de pilates')
        self.visit(visit_type='Masaje Terapeuticos')
        self.visit(no_show=True, visit_type='Clase privada de pilates')
        self.visit(late_cancel=True, visit_type='Masaje Terapeuticos')
        self.visit(is_active=False, visit_type='Clase privada de pilates')
        self.visit(visit_type='Group class')
        self.visit(visit_type='Group class', no_show=True)
        self.visit(visit_type='Group class', late_cancel=True)
        a = self.report().data['months'][0]['attendance']
        self.assertEqual((a['private_attended'], a['massage_attended']), (1, 1))
        self.assertEqual((a['no_shows'], a['late_cancels']), (2, 2))
        self.assertEqual((a['group_attended'],a['group_no_shows'],a['group_late_cancels']),(1,1,1))
        self.assertEqual((a['private_no_shows'],a['private_late_cancels']),(1,0))
        self.assertEqual((a['massage_no_shows'],a['massage_late_cancels']),(0,1))

    def test_not_renewed_pending_paid_precedence_and_hidden_studio_evidence(self):
        purchase = self.purchase(self.member,100, sold='2025-12-01', activation='2025-12-01')
        purchase.expiration_date = date(2025,12,31); purchase.save()
        self.snapshot(status='not_renewed', source_purchase=purchase)
        self.visit(revenue=0)
        self.visit(studio=self.b, revenue=50)
        r = self.report().data['months'][0]['retention']
        self.assertEqual((r['attending_unpaid'], r['attending_paid']), (1,0))
        self.visit(revenue=10)
        self.assertEqual(self.report().data['months'][0]['retention']['attending_paid'],1)
        purchase.expiration_date = None; purchase.save()
        r = self.report().data['months'][0]['retention']
        self.assertEqual(r['activity_pending'],1); self.assertEqual(r['inactive'],0)

    def test_conversion_30_days_positive_nontrial_and_repeat_trial_deduplication(self):
        self.visit('2026-01-01',option=self.trial)
        self.visit('2026-01-05',option=self.trial)
        self.purchase(self.trial, 10, sold='2026-01-02')
        self.purchase(self.member, 0, sold='2026-01-03',activation='2026-01-03')
        self.purchase(self.pack, 30, sold='2026-01-31')  # inclusive day30
        self.purchase(self.member,100,sold='2026-02-01',activation='2026-02-01')
        c = self.report().data['months'][0]['conversion']
        self.assertEqual((c['trial_classes_attended'],c['unique_trial_clients']), (2,1))
        self.assertEqual((c['converted_clients'],c['converted_members'],c['converted_non_members']), (1,0,1))
        self.assertEqual(c['rate'],100)

    def test_conversion_scopes_and_all_studio_unique_clients(self):
        self.visit('2026-01-01',option=self.trial)
        self.visit('2026-01-02',option=self.trial,studio=self.b)
        self.purchase(self.pack,30,sold='2026-01-05',studio=self.b)
        self.assertEqual(self.report().data['months'][0]['conversion']['converted_clients'],0)
        self.profile.allowed_sites.add(self.site)
        c = self.report().data['months'][0]['conversion']
        self.assertEqual((c['unique_trial_clients'],c['converted_clients']), (1,1))
        self.assertEqual(self.report(studio=self.a.pk).data['months'][0]['conversion']['converted_clients'],0)

    def test_conversion_membership_precedence_with_ambiguous_purchase(self):
        unknown=PricingOption.objects.create(site=self.site,name='Unresolved')
        self.visit(option=self.trial)
        self.purchase(unknown,20)
        self.purchase(self.member,100,activation='2026-01-10')
        c=self.report().data['months'][0]['conversion']
        self.assertEqual((c['converted_members'],c['converted_non_members'],c['classification_pending']), (1,0,0))

    def test_provisional_windows_and_no_future_attendance(self):
        self.visit('2026-11-15',option=self.trial)
        self.visit('2026-12-01',option=self.trial)
        self.purchase(self.pack,10,sold='2026-11-20')
        c=self.report(month='2026-11').data['months'][-1]['conversion']
        self.assertEqual(c['unique_trial_clients'],1)
        self.assertTrue(c['provisional'])

    def test_domain_permissions_csv_and_scope_no_pii(self):
        self.purchase(self.pack,123)
        self.visit(option=self.trial)
        UserAccessProfile.objects.filter(pk=self.profile.pk).update(can_view_money=False,can_view_retention_dashboard=False,
            can_view_conversion_dashboard=False,can_view_attendance_dashboard=False)
        response=self.report(); self.assertEqual(response.status_code,200)
        row=response.data['months'][0]
        for field in ('sales','retention','conversion','attendance'):
            self.assertNotIn(field,row)
        self.assertNotIn('123.00',str(response.data));self.assertNotIn('Private Person',str(response.data))
        self.assertEqual(self.report(export=1).status_code,403)
        self.grant('can_export_client_data','can_view_client_dashboard')
        exported=self.report(export=1)
        records=list(csv.DictReader(io.StringIO(exported.content.decode('utf-8-sig'))))
        self.assertEqual(len(records),3)
        self.assertFalse(any('sales.' in key for key in records[0]))
        self.assertEqual(response['Cache-Control'],'private, no-store')

    def test_group_only_grants_and_revocation_are_effective_without_read_writes(self):
        UserAccessProfile.objects.filter(pk=self.profile.pk).update(**{name:False for name in ALL_CAPABILITIES})
        group=Group.objects.create(name='Performance aggregate reader')
        grants=GroupAccessProfile.objects.create(group=group,can_view_monthly_dashboard=True,
                                                 can_view_attendance_dashboard=True)
        self.user.groups.add(group)
        self.visit()
        with CaptureQueriesContext(connection) as queries:
            response=self.report()
        self.assertEqual(response.status_code,200)
        self.assertIn('attendance',response.data['months'][0])
        self.assertNotIn('sales',response.data['months'][0])
        self.assertNotIn('retention',response.data['months'][0])
        self.assertFalse(any(q['sql'].lstrip().upper().startswith(('INSERT','UPDATE','DELETE')) for q in queries))
        grants.can_view_monthly_dashboard=False;grants.save()
        self.assertEqual(self.report().status_code,403)

    def test_revoked_studio_scope_and_inactive_reader_fail_closed(self):
        self.profile.allowed_studios.clear()
        self.assertEqual(self.report(studio=self.a.pk).status_code,404)
        self.profile.allowed_studios.add(self.a)
        self.user.is_active=False;self.user.save()
        self.assertEqual(self.report().status_code,403)

    def test_forged_location_and_anonymous_access(self):
        self.assertEqual(self.report(studio=self.b.pk).status_code,404)
        self.assertEqual(self.report(site=self.other.pk).status_code,404)
        self.api.force_authenticate(None)
        self.assertEqual(self.report().status_code,401)

    def test_get_and_denial_do_not_write_or_create_profiles(self):
        self.purchase(self.pack,20)
        with CaptureQueriesContext(connection) as queries:
            self.assertEqual(self.report().status_code,200)
        self.assertFalse(any(q['sql'].lstrip().upper().startswith(('INSERT','UPDATE','DELETE')) for q in queries))
        UserAccessProfile.objects.filter(user=self.user).delete()
        with CaptureQueriesContext(connection) as queries:
            self.assertEqual(self.report().status_code,403)
        self.assertFalse(UserAccessProfile.objects.filter(user=self.user).exists())
        self.assertFalse(any(q['sql'].lstrip().upper().startswith(('INSERT','UPDATE','DELETE')) for q in queries))

    def test_changed_source_refreshes_report_without_rebuild_or_duplicates(self):
        p=self.purchase(self.pack,20)
        self.assertEqual(self.report().data['months'][0]['sales']['total'],'20.00')
        p.total_amount=30;p.save()
        self.assertEqual(self.report().data['months'][0]['sales']['total'],'30.00')
        self.assertEqual(self.report().data['months'][0]['purchases']['total'],1)


@skipUnless(connection.vendor == 'postgresql', 'Database-enforced read-only transaction requires PostgreSQL')
class PerformanceReadOnlyTransactionTests(TransactionTestCase):
    def test_report_is_read_only_even_if_a_calculation_accidentally_tries_to_write(self):
        site = Site.objects.create(name='Read-only QA', country_code='DO')
        original_count = Site.objects.count()
        user = CustomUser.objects.create_superuser(email='readonly@example.test',password='test')
        api = APIClient(); api.force_authenticate(user)
        url = reverse('analytics-studio-performance')
        params = {'site':site.pk,'month':'2026-01','months':3}
        self.assertEqual(api.get(url,params).status_code,200)
        def accidental_write(request):
            Site.objects.create(name='Must never persist',country_code='DO')
        with patch('analytics.performance_views.build_report',side_effect=accidental_write):
            with self.assertRaises(DatabaseError):
                api.get(url,params)
        self.assertEqual(Site.objects.count(),original_count)
        self.assertFalse(Site.objects.filter(name='Must never persist').exists())
