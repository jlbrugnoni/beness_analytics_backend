from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.db import connection
from django.test import SimpleTestCase, TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from rest_framework.test import APIClient

from analytics.client_overview import non_member_transition
from analytics.models import MembershipMonthStatus
from core_data.models import (AttendanceVisit, Client, CustomUser, PricingOption, SaleLine,
                              ServicePurchase, Site, Studio, UserAccessProfile)


class MonthlyClientOverviewFixtures:
    def setUp(self):
        self.site = Site.objects.create(name='Monthly Overview QA', country_code='ES')
        self.a = Studio.objects.create(site=self.site, name='Allowed')
        self.b = Studio.objects.create(site=self.site, name='Other')
        self.pack = PricingOption.objects.create(site=self.site, name='12 class pack')
        self.member = PricingOption.objects.create(site=self.site, name='Membership', track_retention=True)
        self.trial = PricingOption.objects.create(site=self.site, name='Trial', is_trial_class=True)
        self.user = CustomUser.objects.create_user(email='monthly-overview@example.test', password='test')
        self.profile = UserAccessProfile.objects.get_or_create(user=self.user)[0]
        self.profile.can_view_client_dashboard = True
        self.profile.save()
        self.profile.allowed_studios.add(self.a)
        self.api = APIClient()
        self.api.force_authenticate(self.user)
        self.sequence = 0
        self.clock = patch('analytics.client_overview.timezone.localdate', return_value=date(2026,11,21))
        self.clock.start()
        self.addCleanup(self.clock.stop)

    def make_client(self, name='Client', **extra):
        self.sequence += 1
        return Client.objects.create(site=extra.pop('site',self.site),name=name,mindbody_id=str(self.sequence),**extra)

    def purchase(self, client, day, *, option=None, studio='default', **extra):
        self.sequence += 1
        return ServicePurchase.objects.create(site=self.site,studio=self.a if studio=='default' else studio,client=client,
            pricing_option=option or self.pack, sale_date=day,natural_key=f'p-{self.sequence}',current_row_hash=f'p-{self.sequence}',
            quantity=extra.pop('quantity',Decimal('1')),total_amount=extra.pop('total_amount',Decimal('100')),**extra)

    def visit(self, client, day, *, option='pack', studio=None, **extra):
        self.sequence += 1
        return AttendanceVisit.objects.create(site=self.site,visit_studio=studio or self.a,client=client,
            pricing_option=self.pack if option=='pack' else option,visit_date=day,visit_time_raw='08:00',
            natural_key=f'v-{self.sequence}',current_row_hash=f'v-{self.sequence}',**extra)

    def get(self, **params):
        return self.api.get(reverse('analytics-client-monthly-overview'),{'month':'2026-10','page_size':100,**params})

    def rows(self, **params):
        response = self.get(**params)
        self.assertEqual(response.status_code,200,response.data)
        return {r['client_id']:r for r in response.data['results']}

class MonthlyClientOverviewTests(MonthlyClientOverviewFixtures, TestCase):
    def test_pack_purchase_and_attendance_across_months_is_retained_without_repurchase(self):
        client=self.make_client()
        self.purchase(client,date(2026,9,15),expiration_date=date(2026,12,14))
        self.visit(client,date(2026,10,8),revenue=0)
        row=self.rows()[client.pk]
        self.assertEqual(row['category'],'retained_non_member')
        self.assertEqual(row['non_member']['previous_purchase_count'],1)
        self.assertEqual(row['non_member']['purchase_count'],0)
        self.assertEqual(row['non_member']['attendance_count'],1)
        self.assertTrue(row['non_member']['products'][0]['valid_at_month_end'])
        self.assertIsNone(row['non_member']['products'][0]['remaining_credits'])

    def test_reverse_combination_attendance_then_purchase_also_retains(self):
        client=self.make_client()
        self.visit(client,date(2026,9,10))
        self.purchase(client,date(2026,10,10))
        row=self.rows()[client.pk]
        self.assertEqual(row['category'],'retained_non_member')
        self.assertTrue(row['non_member']['new_non_member_purchase_in_month'])

    def test_no_activity_is_abandoned_even_with_valid_pack_and_is_not_repeated(self):
        client=self.make_client()
        self.purchase(client,date(2026,9,10),expiration_date=date(2026,12,9))
        october=self.rows()[client.pk]
        self.assertEqual(october['category'],'abandoned_non_member')
        self.assertTrue(october['is_provisional'])
        self.assertTrue(october['non_member']['products'][0]['valid_at_month_end'])
        november=self.rows(month='2026-11')[client.pk]
        self.assertEqual(november['category'],'other')
        self.assertIsNone(november['non_member']['status'])

    def test_returning_after_gap_is_not_consecutive_retention(self):
        client=self.make_client()
        self.purchase(client,date(2026,8,10))
        self.visit(client,date(2026,10,10))
        self.assertEqual(self.rows()[client.pk]['category'],'returning_other_non_member')

    def test_attendance_only_is_other_non_member_not_invented_first_sale(self):
        client=self.make_client()
        self.visit(client,date(2026,10,10))
        row=self.rows()[client.pk]
        self.assertEqual(row['category'],'returning_other_non_member')
        self.assertFalse(row['non_member']['new_non_member_purchase_in_month'])

    def test_no_show_cancelled_inactive_unknown_and_trial_visits_do_not_qualify(self):
        for name,extra in [('no-show',{'no_show':True}),('cancel',{'late_cancel':True}),('removed',{'is_active':False}),
                           ('unknown',{'option':None}),('trial',{'option':self.trial})]:
            client=self.make_client(name)
            self.purchase(client,date(2026,9,10))
            self.visit(client,date(2026,10,10),**extra)
            row=self.rows()[client.pk]
            self.assertEqual(row['non_member']['status'],'abandoned_non_member',name)
            self.assertEqual(row['non_member']['attendance_count'],0,name)
            if name=='unknown':
                self.assertIn('attendance_pricing_option_unknown',row['evidence_warnings'])

    def test_positive_predicate_excludes_corrections_but_accepts_quantity_or_amount(self):
        for name,quantity,total,expected in [('correction',-1,100,False),('zero',0,0,False),
                                            ('free-positive-item',1,0,True),('paid-zero-quantity',0,10,True)]:
            client=self.make_client(name)
            self.purchase(client,date(2026,10,10),quantity=quantity,total_amount=total)
            row=self.rows()[client.pk]
            self.assertEqual(row['non_member']['new_non_member_purchase_in_month'],expected,name)
        client=self.make_client('correction before first qualifying sale')
        self.purchase(client,date(2026,9,1),quantity=-1,total_amount=-100)
        self.purchase(client,date(2026,10,1))
        self.assertEqual(self.rows()[client.pk]['category'],'new_non_member')

    def test_first_day_membership_blocks_new_non_member_and_member_wins(self):
        client=self.make_client()
        self.purchase(client,date(2026,10,1))
        self.purchase(client,date(2026,10,1),option=self.member,expiration_date=date(2026,10,31))
        row=self.rows()[client.pk]
        self.assertEqual(row['category'],'new_member')
        self.assertFalse(row['non_member']['new_non_member_purchase_in_month'])

    def test_membership_excludes_supplemental_pack_retention_and_abandonment(self):
        for current_pack in (False, True):
            client=self.make_client()
            self.purchase(client,date(2026,9,1),option=self.member,expiration_date=date(2026,10,31))
            self.purchase(client,date(2026,9,12))
            if current_pack:
                self.purchase(client,date(2026,10,12))
            row=self.rows()[client.pk]
            self.assertEqual(row['category'],'retained_member')
            self.assertIsNone(row['non_member']['status'])
            self.assertEqual(row['segments'],['members'])
            self.assertEqual(row['non_member']['previous_purchase_count'],1)
        self.assertEqual(self.get(segment='non_members').data['count'],0)
        self.assertEqual(self.get(non_member_status='abandoned_non_member').data['count'],0)

    def test_first_pack_then_membership_has_no_competing_pack_status(self):
        client=self.make_client()
        self.purchase(client,date(2026,10,1))
        self.purchase(client,date(2026,10,2),option=self.member,expiration_date=date(2026,10,31))
        self.visit(client,date(2026,10,2),option=self.trial)
        row=self.rows()[client.pk]
        self.assertEqual(row['category'],'new_member')
        self.assertFalse(row['non_member']['new_non_member_purchase_in_month'])
        self.assertIsNone(row['non_member']['status'])
        self.assertEqual(set(row['segments']),{'members','trials'})
        self.assertEqual(self.get(segment='non_members').data['count'],0)

    def test_coverage_fourteen_vs_fifteen_overlap_and_missing_expiry(self):
        partial=self.make_client('Fourteen days')
        self.purchase(partial,date(2026,10,1),option=self.member,expiration_date=date(2026,10,14))
        fifteen=self.make_client('Fifteen days')
        self.purchase(fifteen,date(2026,10,1),option=self.member,expiration_date=date(2026,10,15))
        overlap=self.make_client('Overlapping purchases')
        self.purchase(overlap,date(2026,10,1),option=self.member,expiration_date=date(2026,10,10))
        self.purchase(overlap,date(2026,10,1),option=self.member,activation_date=date(2026,10,5),expiration_date=date(2026,10,14))
        no_expiry=self.make_client('No expiry')
        self.purchase(no_expiry,date(2026,9,1),option=self.member)
        rows=self.rows()
        self.assertIsNone(rows[partial.pk]['membership_status'])
        self.assertIn('tracked_coverage_below_monthly_member_threshold',rows[partial.pk]['evidence_warnings'])
        self.assertEqual(rows[fifteen.pk]['membership_status'],'new')
        self.assertEqual(rows[overlap.pk]['membership']['scoped_coverage_days'],14)
        self.assertEqual(rows[no_expiry.pk]['membership']['scoped_coverage_days'],0)
        self.assertEqual(rows[no_expiry.pk]['membership']['previous_scoped_coverage_days'],30)

    def test_reactivation_uses_earlier_covered_member_month(self):
        client=self.make_client()
        self.purchase(client,date(2026,8,1),option=self.member,expiration_date=date(2026,8,31))
        self.purchase(client,date(2026,10,1),option=self.member,expiration_date=date(2026,10,31))
        self.assertEqual(self.rows()[client.pk]['category'],'reactivated_member')

    def test_not_renewed_paid_precedence_includes_post_expiry_visit_before_month(self):
        client=self.make_client()
        source=self.purchase(client,date(2026,9,1),option=self.member,expiration_date=date(2026,9,15))
        MembershipMonthStatus.objects.create(site=self.site,studio=self.a,client=client,month=date(2026,10,1),
            status='not_renewed',source_purchase=source,previous_month_member=True,previous_membership_days=15)
        self.visit(client,date(2026,9,16),revenue=10)
        self.visit(client,date(2026,10,10),revenue=0)
        row=self.rows()[client.pk]
        self.assertEqual(row['category'],'not_renewed')
        activity=row['membership']['not_renewed_activity']
        self.assertEqual(activity['status'],'attending_paid')
        self.assertEqual(activity['from'],'2026-09-16')
        self.assertEqual((activity['paid_visits'],activity['unpaid_visits']),(1,1))
        self.assertIsNone(row['non_member']['status'])
        self.assertNotIn('non_members',row['segments'])
        self.assertEqual(len(self.rows()),1)

    def test_missing_expiry_is_unknown_not_inactive(self):
        client=self.make_client()
        source=self.purchase(client,date(2026,9,1),option=self.member)
        MembershipMonthStatus.objects.create(site=self.site,studio=self.a,client=client,month=date(2026,10,1),
            status='not_renewed',source_purchase=source)
        row=self.rows()[client.pk]
        self.assertEqual(row['membership']['not_renewed_activity']['status'],'unknown')
        self.assertIn('not_renewed_expiry_evidence_unavailable',row['evidence_warnings'])

    def test_trial_conversion_inclusive_thirty_days_and_late_purchase_separate(self):
        for days,expected in [(0,True),(30,True),(31,False)]:
            client=self.make_client(f'Trial plus {days}')
            self.visit(client,date(2026,10,20),option=self.trial)
            from datetime import timedelta
            self.purchase(client,date(2026,10,20)+timedelta(days=days),option=self.member,
                          expiration_date=date(2026,12,31))
            row=self.rows()[client.pk]
            self.assertEqual(row['trial']['converted_within_30_days'],expected)
            self.assertEqual(row['trial']['later_purchase_outside_30_days'],not expected)
            self.assertEqual(row['trial']['first_attended_date'],'2026-10-20')
            if days>0:
                self.assertIsNone(row['membership_status'])
                self.assertEqual(row['category'],'trial')

    def test_trial_window_pending_after_historical_month_is_still_provisional(self):
        client=self.make_client()
        self.visit(client,date(2026,10,31),option=self.trial)
        row=self.rows()[client.pk]
        self.assertFalse(row['trial']['conversion_window_elapsed'])
        self.assertFalse(row['trial']['conversion_import_coverage_confirmed'])
        self.assertTrue(row['is_provisional'])

    def test_trial_repeat_counts_first_attended_in_month_and_no_show_not_attended(self):
        client=self.make_client()
        self.visit(client,date(2026,10,1),option=self.trial,no_show=True)
        self.visit(client,date(2026,10,10),option=self.trial)
        self.visit(client,date(2026,10,20),option=self.trial)
        row=self.rows()[client.pk]
        self.assertEqual(row['trial']['bookings'],3)
        self.assertEqual(row['trial']['attended_count'],2)
        self.assertEqual(row['trial']['first_attended_date'],'2026-10-10')

    def test_trial_preserves_legacy_amount_predicate_independent_of_positive_item_rule(self):
        client=self.make_client()
        self.visit(client,date(2026,10,1),option=self.trial)
        self.purchase(client,date(2026,10,2),quantity=-1,total_amount=20)
        row=self.rows()[client.pk]
        self.assertTrue(row['trial']['converted_within_30_days'])
        self.assertFalse(row['non_member']['current_month_activity'])

    def test_historical_category_does_not_change_from_later_purchase(self):
        client=self.make_client()
        self.purchase(client,date(2026,10,1))
        self.purchase(client,date(2026,11,1),option=self.member,expiration_date=date(2026,11,30))
        row=self.rows()[client.pk]
        self.assertEqual(row['category'],'new_non_member')
        self.assertEqual(row['latest_imported_facts']['last_qualifying_non_trial_purchase']['date'],'2026-11-01')
        self.assertNotIn('case',row)

    def test_current_month_and_unconfirmed_absence_are_provisional(self):
        client=self.make_client()
        self.purchase(client,date(2026,10,1))
        response=self.get(month='2026-11')
        self.assertTrue(response.data['period']['is_current_month'])
        self.assertTrue(response.data['period']['is_provisional'])
        self.assertTrue(response.data['results'][0]['is_provisional'])
        self.assertFalse(response.data['data_freshness']['coverage_confirmed'])

    def test_multiple_studios_deduplicate_and_scope_filters_exclude_siblings(self):
        client=self.make_client()
        self.purchase(client,date(2026,9,1),studio=self.b)
        self.visit(client,date(2026,10,1),studio=self.a)
        self.assertEqual(self.rows()[client.pk]['non_member']['status'],'returning_other_non_member')
        self.profile.allowed_studios.add(self.b)
        row=self.rows()[client.pk]
        self.assertEqual(row['non_member']['status'],'retained_non_member')
        self.assertEqual(len(self.rows()),1)
        self.assertEqual(self.rows(studio=self.a.pk)[client.pk]['non_member']['status'],'returning_other_non_member')
        self.profile.allowed_studios.remove(self.b)
        self.assertEqual(self.get(studio=self.b.pk).status_code,404)

    def test_no_activity_clients_remain_searchable_only_when_authorized(self):
        client=self.make_client('Never imported activity',email='find-me@example.test')
        self.assertEqual(self.get(search='find-me').data['count'],0)
        self.profile.allowed_sites.add(self.site)
        row=self.rows(search='find-me')[client.pk]
        self.assertEqual(row['category'],'other')
        self.assertIsNone(row['latest_imported_facts']['last_attended_date'])

    def test_hidden_source_snapshot_exposes_no_purchase_details_or_money(self):
        client=self.make_client()
        source=self.purchase(client,date(2026,9,1),option=self.member,studio=self.b,expiration_date=date(2026,9,30),total_amount=9876)
        MembershipMonthStatus.objects.create(site=self.site,studio=self.a,client=client,month=date(2026,10,1),
            status='not_renewed',source_purchase=source)
        row=self.rows()[client.pk]
        self.assertIsNone(row['membership']['source_purchase'])
        self.assertEqual(row['membership']['not_renewed_activity']['status'],'unknown')
        self.assertNotIn('9876',str(row))
        self.assertIn('membership_source_outside_selected_scope',row['evidence_warnings'])

    def test_scoped_coverage_fallback_uses_its_visible_expiry_for_activity(self):
        client=self.make_client()
        self.purchase(client,date(2026,9,1),option=self.member,expiration_date=date(2026,9,30))
        self.visit(client,date(2026,10,1),revenue=0)
        row=self.rows()[client.pk]
        self.assertEqual(row['membership_status'],'not_renewed')
        self.assertEqual(row['membership']['source'],'scoped_purchase_coverage')
        self.assertEqual(row['membership']['not_renewed_activity']['status'],'attending_unpaid')
        self.assertEqual(row['membership']['source_purchase']['expiration_date'],'2026-09-30')

    def test_trial_membership_purchase_is_visible_before_monthly_retention_threshold(self):
        for label,trial_day,sale_day,activation in [('Partial',16,24,date(2026,10,24)),('November start A',31,31,date(2026,11,1)),('November start B',31,31,date(2026,11,1))]:
            client=self.make_client(label)
            self.visit(client,date(2026,10,trial_day),option=self.trial)
            purchase=self.purchase(client,date(2026,10,sale_day),option=self.member,activation_date=activation,expiration_date=date(2026,11,30))
            october=self.rows()[client.pk]
            self.assertEqual(october['category'],'trial')
            self.assertIsNone(october['membership_status'])
            self.assertTrue(october['trial']['converted_to_member_within_30_days'])
            self.assertEqual(october['trial']['membership_conversion_purchase']['id'],purchase.pk)
            self.assertEqual(october['membership']['latest_purchase_in_month']['id'],purchase.pk)
            self.assertIsNone(october['membership']['latest_purchase_in_month']['amount'])
            november=self.rows(month='2026-11')[client.pk]
            self.assertEqual(november['category'],'new_member')
            self.assertEqual(november['trial']['attended_count'],0)
            self.assertEqual(november['trial_history']['first_attended_date'],f'2026-10-{trial_day:02}')
            self.assertTrue(november['trial_history']['converted_to_member_within_30_days'])

    def test_trial_membership_evidence_does_not_include_hidden_studio_or_future_sales(self):
        client=self.make_client()
        self.visit(client,date(2026,10,31),option=self.trial)
        self.purchase(client,date(2026,10,31),option=self.member,studio=self.b,activation_date=date(2026,11,1),expiration_date=date(2026,11,30))
        row=self.rows()[client.pk]
        self.assertFalse(row['trial']['converted_to_member_within_30_days'])
        self.assertIsNone(row['membership']['latest_purchase_in_month'])
        self.purchase(client,date(2026,11,25),option=self.member,activation_date=date(2026,11,25),expiration_date=date(2026,12,24))
        self.assertFalse(self.rows(month='2026-11')[client.pk]['trial_history']['converted_to_member_within_30_days'])

    def test_future_activation_is_visible_without_inventing_current_membership(self):
        client=self.make_client()
        self.purchase(client,date(2026,10,10),option=self.member,activation_date=date(2026,11,1),expiration_date=date(2026,11,30))
        row=self.rows()[client.pk]
        self.assertIsNone(row['membership_status'])
        self.assertEqual(row['membership']['positive_tracked_purchases_in_month'],1)
        self.assertIn('members',row['segments'])
        self.assertEqual(row['membership']['scoped_coverage_days'],0)

    def test_conflicting_pricing_flags_and_inconsistent_snapshot_do_not_guess_membership(self):
        client=self.make_client()
        ambiguous=PricingOption.objects.create(site=self.site,name='Conflicting setup',track_retention=True,is_trial_class=True)
        source=self.purchase(client,date(2026,10,1),option=ambiguous,expiration_date=date(2026,10,31))
        self.visit(client,date(2026,10,1),option=ambiguous)
        MembershipMonthStatus.objects.create(site=self.site,studio=self.a,client=client,month=date(2026,10,1),status='new',source_purchase=source)
        row=self.rows()[client.pk]
        self.assertIsNone(row['membership_status'])
        self.assertIsNone(row['membership']['source_purchase'])
        self.assertIn('inconsistent_membership_snapshot_source',row['evidence_warnings'])
        self.assertIn('conflicting_trial_and_membership_flags',row['evidence_warnings'])
        self.assertEqual(row['membership']['recorded_snapshot_status'],'new')

    def test_cross_site_malformed_records_are_not_studio_evidence(self):
        other_site=Site.objects.create(name='Other Site QA',country_code='DO')
        other_studio=Studio.objects.create(site=other_site,name='Other Site Studio')
        self.profile.allowed_sites.add(self.site)
        client=self.make_client()
        self.purchase(client,date(2026,10,1),studio=other_studio)
        row=self.rows()[client.pk]
        self.assertIsNone(row['non_member']['status'])
        self.assertEqual(row['selected_month']['service_purchase_rows'],0)
        self.assertNotIn(other_studio.pk,row['studio_ids'])

    def test_snapshot_disagreement_uses_current_scoped_coverage_without_rewriting_history(self):
        client=self.make_client()
        source=self.purchase(client,date(2026,10,1),option=self.member,expiration_date=date(2026,10,31))
        MembershipMonthStatus.objects.create(site=self.site,studio=self.a,client=client,month=date(2026,10,1),status='not_renewed',source_purchase=source)
        row=self.rows()[client.pk]
        self.assertEqual(row['membership_status'],'new')
        self.assertEqual(MembershipMonthStatus.objects.get(client=client).status,'not_renewed')
        self.assertEqual(row['membership']['scoped_coverage_days'],31)
        self.assertIn('snapshot_membership_may_need_refresh',row['evidence_warnings'])
        self.assertTrue(row['is_provisional'])

    def test_snapshot_source_must_belong_to_the_same_client(self):
        client=self.make_client('Snapshot owner')
        another=self.make_client('Other source owner')
        source=self.purchase(another,date(2026,10,1),option=self.member,expiration_date=date(2026,10,31))
        MembershipMonthStatus.objects.create(site=self.site,studio=self.a,client=client,month=date(2026,10,1),status='new',source_purchase=source)
        row=self.rows()[client.pk]
        self.assertIsNone(row['membership']['source_purchase'])
        self.assertIsNone(row['membership_status'])
        self.assertIn('inconsistent_membership_snapshot_source',row['evidence_warnings'])

    def test_profile_without_metrics_reuses_scoped_monthly_classification_with_profile_only_grant(self):
        client=self.make_client()
        self.purchase(client,date(2026,10,1),option=self.member,expiration_date=date(2026,10,31))
        self.purchase(client,date(2026,10,2),studio=self.b)
        expected=self.rows()[client.pk]
        self.profile.can_view_client_dashboard=False
        self.profile.can_view_client_profiles=True
        self.profile.save()
        response=self.api.get(reverse('analytics-client-profile',args=[client.pk]),{'month':'2026-10','period':'month','studio':self.a.pk})
        self.assertEqual(response.status_code,200,response.data)
        self.assertFalse(response.data['metrics_available'])
        self.assertEqual(response.data['monthly_detail']['category'],expected['category'])
        self.assertIsNone(response.data['monthly_detail']['membership']['source_purchase']['amount'])
        self.assertEqual(len(response.data['monthly_detail']['latest_imported_facts']['recent_purchases']),1)
        self.assertEqual(self.api.get(reverse('analytics-client-profile',args=[client.pk]),{'studio':self.b.pk}).status_code,404)
        self.profile.can_view_client_profiles=False
        self.profile.save()
        self.assertEqual(self.api.get(reverse('analytics-client-profile',args=[client.pk])).status_code,403)

    def test_profile_current_situation_is_independent_of_historical_month(self):
        client=self.make_client('Current profile')
        self.purchase(client,date(2026,10,1),option=self.member,activation_date=date(2026,10,1),expiration_date=date(2026,10,31))
        self.purchase(client,date(2026,11,1),option=self.member,activation_date=date(2026,11,1),expiration_date=date(2026,11,30))
        self.profile.can_view_client_profiles=True;self.profile.save()
        url=reverse('analytics-client-profile',args=[client.pk])
        old=self.api.get(url,{'month':'2026-09','studio':self.a.pk}).data
        recent=self.api.get(url,{'month':'2026-10','studio':self.a.pk}).data
        self.assertEqual(old['current_situation'],recent['current_situation'])
        current=recent['current_situation']
        self.assertEqual(current['as_of_date'],'2026-11-21')
        self.assertEqual(current['month'],'2026-11')
        self.assertEqual(current['detail']['membership']['source_purchase']['date'],'2026-11-01')
        self.assertIsNone(current['detail']['membership']['source_purchase']['amount'])
        self.assertIsNone(recent['current_follow_up']['case'])
        self.assertEqual(recent['monthly_detail']['membership']['source_purchase']['date'],'2026-10-01')

    def test_profile_current_followup_obeys_case_permission(self):
        from uuid import uuid4
        from crm.services import create_case
        client=self.make_client('Profile follow-up')
        self.purchase(client,date(2026,10,1))
        for flag in ['can_view_client_profiles','can_view_followup_cases','can_create_followup_cases']:setattr(self.profile,flag,True)
        self.profile.save()
        case=create_case(request_id=uuid4(),actor=self.user,client_id=client.pk,studio_id=self.a.pk,opening_month='2026-10-01',contact_date='2026-11-22',note='Private opening note')
        url=reverse('analytics-client-profile',args=[client.pk])
        response=self.api.get(url,{'studio':self.a.pk,'month':'2026-09'})
        self.assertEqual(response.status_code,200,response.data)
        self.assertEqual(response.data['current_follow_up']['case']['id'],case.pk)
        self.assertNotIn('opening_note',response.data['current_follow_up']['case'])
        self.profile.can_view_followup_cases=False;self.profile.save()
        response=self.api.get(url,{'studio':self.a.pk})
        self.assertEqual(response.data['current_follow_up']['availability'],'not_permitted')
        self.assertIsNone(response.data['current_follow_up']['case'])

    def test_recent_attendance_includes_ten_class_records_with_outcomes_in_scope(self):
        client=self.make_client()
        visits=[self.visit(client,date(2026,8,day)) for day in range(1,13)]
        self.visit(client,date(2026,11,10),studio=self.b)
        missed=self.visit(client,date(2026,11,11),no_show=True)
        cancelled=self.visit(client,date(2026,11,12),late_cancel=True)
        inactive=self.visit(client,date(2026,11,13))
        inactive.is_active=False
        inactive.save()
        history=self.rows()[client.pk]['latest_imported_facts']['recent_attendance']
        self.assertEqual([v['id'] for v in history],[cancelled.pk,missed.pk,*[v.pk for v in reversed(visits[-8:])]])
        self.assertEqual([v['outcome'] for v in history],['late_cancel','no_show',*['attended']*8])
        self.assertEqual(history[0]['time'],'08:00')
        self.assertEqual(history[0]['service'],self.pack.name)
        self.assertEqual(history[0]['studio_id'],self.a.pk)
        other=self.make_client()
        self.visit(other,date(2026,11,14),option=None)
        self.assertIsNone(self.rows()[other.pk]['latest_imported_facts']['recent_attendance'][0]['service'])

    def test_recent_purchase_history_is_latest_six_scoped_and_money_masked(self):
        client=self.make_client()
        visible=[]
        for day in range(1,9):
            visible.append(self.purchase(client,date(2026,11,day)))
        self.purchase(client,date(2026,11,20),studio=self.b)
        history=self.rows()[client.pk]['latest_imported_facts']['recent_purchases']
        self.assertEqual([p['id'] for p in history],[p.pk for p in reversed(visible[-6:])])
        self.assertTrue(all(p['amount'] is None for p in history))
        self.profile.can_view_money=True
        self.profile.save()
        history=self.rows()[client.pk]['latest_imported_facts']['recent_purchases']
        self.assertEqual([p['amount'] for p in history],[100.0]*6)

    def test_money_masking_and_ordering_permission(self):
        client=self.make_client()
        self.purchase(client,date(2026,10,1),total_amount=100)
        SaleLine.objects.create(site=self.site,studio=self.a,client=client,natural_key='sale-qa',current_row_hash='sale-qa',
            sale_date=date(2026,10,1),paid_total=40,item_name='Pack')
        row=self.rows()[client.pk]
        self.assertIsNone(row['selected_month']['general_sales_spending'])
        self.assertIsNone(row['latest_imported_facts']['last_qualifying_non_trial_purchase']['amount'])
        self.assertEqual(self.get(ordering='-selected_month_spending').status_code,403)
        self.profile.can_view_money=True
        self.profile.save()
        row=self.rows()[client.pk]
        self.assertEqual(row['selected_month']['general_sales_spending'],40)
        self.assertEqual(row['selected_month']['service_purchase_amount'],100)
        self.assertEqual(row['selected_month']['currency'],'EUR')
        self.assertEqual(self.get(ordering='-selected_month_spending').status_code,200)

    def test_counts_partition_but_indicators_overlap_and_filters_combine(self):
        client=self.make_client()
        self.purchase(client,date(2026,10,1))
        self.visit(client,date(2026,10,1),option=self.trial)
        self.purchase(client,date(2026,10,2),option=self.member,expiration_date=date(2026,10,31))
        response=self.get()
        counts=response.data['counts']
        self.assertEqual(sum(counts['primary_categories'].values()),response.data['total_clients'])
        self.assertEqual(sum(counts['segments'].values()),2)
        self.assertEqual(self.get(segment='trials',category='new_member').data['count'],1)
        self.assertEqual(self.get(segment='non_members',category='retained_member').data['count'],0)
        self.assertEqual(self.get(category='retained_member').data['counts'],counts)
        self.assertEqual(self.get(category='retained_member').data['filtered_counts']['unique_clients'],0)

    def test_category_summary_follows_segment_search_and_activity_not_category_or_page(self):
        member=self.make_client('Member summary')
        self.purchase(member,date(2026,10,1),option=self.member,expiration_date=date(2026,10,31))
        pack=self.make_client('Pack summary')
        self.purchase(pack,date(2026,10,1))
        all_summary=self.get().data['category_summary']
        self.assertEqual(all_summary['total'],2)
        self.assertEqual(sum(all_summary['categories'].values()),2)
        narrowed=self.get(category='new_member',page=2,page_size=1)
        self.assertEqual(narrowed.data['category_summary'],all_summary)
        members=self.get(segment='members').data['category_summary']
        self.assertEqual(members['total'],1)
        self.assertEqual(members['categories']['new_non_member'],0)
        searched=self.get(search='Pack').data['category_summary']
        self.assertEqual(searched['categories']['new_non_member'],1)
        self.assertEqual(searched['categories']['new_member'],0)
        self.assertEqual(self.get(activity='inactive').data['category_summary']['total'],0)

    def test_membership_summary_retains_nonrenewal_breakdown_when_activity_selected(self):
        for label,revenue in [('Paid',10),('Unpaid',0),('Inactive',None)]:
            client=self.make_client(label)
            self.purchase(client,date(2026,9,1),option=self.member,activation_date=date(2026,9,1),expiration_date=date(2026,9,30))
            if revenue is not None:self.visit(client,date(2026,10,10),revenue=revenue)
        base=self.get(segment='members').data
        split=base['category_summary']['not_renewed_activity']
        self.assertEqual(split,{'attending_paid':1,'attending_unpaid':1,'inactive':1,'unknown':0})
        selected=self.get(segment='members',category='not_renewed',activity='attending_unpaid').data
        self.assertEqual(selected['count'],1)
        self.assertEqual(selected['category_summary'],base['category_summary'])
        self.assertEqual(self.get(segment='members',search='Unpaid').data['category_summary']['not_renewed_activity']['attending_paid'],0)

    def test_trials_use_conversion_categories_without_changing_retention_status(self):
        for label,option in [('Member',self.member),('Bonus',self.pack),('Trial only',None)]:
            client=self.make_client(label);self.visit(client,date(2026,10,31),option=self.trial)
            if option:self.purchase(client,date(2026,10,31),option=option,activation_date=date(2026,11,1),expiration_date=date(2026,11,30))
        data=self.get(segment='trials').data
        self.assertEqual(data['category_summary']['categories'],{'new_member':1,'new_non_member':1,'trial':1})
        members=self.get(segment='trials',category='new_member').data
        self.assertEqual(members['count'],1)
        self.assertEqual(members['results'][0]['trial_category'],'new_member')
        self.assertIsNone(members['results'][0]['membership_status'])
        self.assertEqual(self.get(segment='trials',category='new_non_member').data['count'],1)
        self.assertEqual(self.get(segment='trials',category='trial').data['count'],1)

    def test_strict_parameters_and_stable_pagination(self):
        for name in ['Beta','Alpha','Gamma']:
            client=self.make_client(name)
            self.visit(client,date(2026,10,1))
        response=self.get(page_size=1,ordering='client')
        self.assertEqual((response.data['count'],response.data['pages'],response.data['next_page']),(3,3,2))
        self.assertEqual(response.data['results'][0]['client'],'Alpha')
        self.assertEqual(self.get(page_size=1,page=2).data['results'][0]['client'],'Beta')
        self.assertEqual(self.get(page_size=1,page=5).data['results'],[])
        for params in [{'month':'2026-13'},{'month':'bad'},{'month':'2026-1'},{'page':0},{'page_size':101},
                       {'category':'bad'},{'segment':'bad'},{'activity':'bad'},{'ordering':'-secret'},{'trial':'bad'}]:
            self.assertEqual(self.get(**params).status_code,400,params)

    def test_permissions_revocation_empty_scope_and_post_denial(self):
        client=self.make_client()
        self.visit(client,date(2026,10,1))
        self.assertEqual(self.get().status_code,200)
        self.assertEqual(self.api.post(reverse('analytics-client-monthly-overview'),{}).status_code,405)
        self.profile.allowed_studios.clear()
        self.assertEqual(self.get().data['count'],0)
        self.profile.can_view_client_dashboard=False
        self.profile.save()
        self.assertEqual(self.get().status_code,403)
        self.api.force_authenticate(None)
        self.assertIn(self.get().status_code,(401,403))

    def test_read_only_and_no_per_client_query_growth(self):
        client=self.make_client()
        self.visit(client,date(2026,10,1))
        with CaptureQueriesContext(connection) as first:
            self.assertEqual(self.get().status_code,200)
        for i in range(20):
            client=self.make_client(f'Bulk {i}')
            self.visit(client,date(2026,10,1))
        with CaptureQueriesContext(connection) as second:
            self.assertEqual(self.get().data['count'],21)
        writes=('INSERT','UPDATE','DELETE','CREATE','ALTER')
        self.assertFalse(any(q['sql'].lstrip().upper().startswith(writes) for q in second))
        self.assertLessEqual(len(second),len(first)+2)


class NonMemberTransitionTests(SimpleTestCase):
    def test_all_four_activity_transitions(self):
        self.assertEqual(non_member_transition(True,True,False),'retained_non_member')
        self.assertEqual(non_member_transition(True,False,False),'abandoned_non_member')
        self.assertEqual(non_member_transition(False,True,True),'new_non_member')
        self.assertEqual(non_member_transition(False,True,False),'returning_other_non_member')
        self.assertIsNone(non_member_transition(False,False,False))
