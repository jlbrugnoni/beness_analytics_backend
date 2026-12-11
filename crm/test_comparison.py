from datetime import date
from uuid import uuid4
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient
from core_data.models import AttendanceVisit,ServicePurchase
from . import services
from .comparison import membership_validity
from .models import FollowUpCase
from .test_services import WorkflowFixtures


class ComparisonTests(WorkflowFixtures,TestCase):
    def setUp(self):
        super().setUp();self.case=self.make_case();self.api=APIClient()

    def get(self,actor=None,**params):
        self.api.force_authenticate(actor or self.manager)
        return self.api.get(reverse('crm-contact-context',args=[self.case.pk]),params)

    def test_opening_uses_saved_facts_and_does_not_rebuild_historical_month(self):
        saved=dict(self.case.opening_snapshot)
        AttendanceVisit.objects.filter(client=self.client).update(visit_date=date(2026,10,15))
        data=self.get(studio=self.a.pk).data['comparison']
        self.assertEqual(data['opening']['trial_attendance_date'],'2026-10-03')
        self.assertEqual(data['latest']['trial_attendance_date'],'2026-10-15')
        self.assertEqual(data['opening']['reason'],'trial');self.assertEqual(data['opening']['month'],'2026-10')
        self.case.refresh_from_db();self.assertEqual(self.case.opening_snapshot,saved)

    def test_month_rollover_keeps_an_unconverted_trial_relevant(self):
        data=self.get(studio=self.a.pk).data['comparison']
        self.assertEqual(data['state'],'same_category');self.assertTrue(data['different_months'])
        self.assertEqual(data['latest']['reason'],'trial');self.assertTrue(data['does_not_resolve_case'])
        self.assertEqual(data['latest']['monthly_reason'],'other')
        self.assertFalse(data['changes']['purchase_reference_changed']);self.assertEqual(self.case.status,'open')

    def test_same_category_and_new_purchase_are_independent(self):
        purchase=self.purchase(day=date(2026,10,10));FollowUpCase.objects.filter(pk=self.case.pk).update(opening_month=date(2026,11,1),primary_reason='abandoned_non_member')
        # Prior-month pack activity without current-month activity is abandoned.
        data=self.get(studio=self.a.pk).data['comparison'];self.assertEqual(data['state'],'same_category')
        self.assertTrue(data['changes']['purchase_reference_changed']);self.assertEqual(data['latest']['latest_purchase']['id'],purchase.pk)

    def test_membership_expiry_is_saved_while_current_source_is_scoped_and_money_masked(self):
        old=self.purchase(option=self.member,day=date(2026,10,1),activation_date=date(2026,10,1),expiration_date=date(2026,10,31))
        FollowUpCase.objects.filter(pk=self.case.pk).update(primary_reason='not_renewed_inactive',opening_month=date(2026,11,1),opening_snapshot={
            'schema_version':1,'origin_studio_id':self.a.pk,'source_membership_purchase_id':old.pk,'membership_expiration_date':'2026-10-31','latest_non_trial_purchase_id':old.pk})
        current=self.purchase(option=self.member,day=date(2026,11,1),activation_date=date(2026,11,1),expiration_date=date(2026,11,30))
        data=self.get(studio=self.a.pk).data['comparison'];self.assertEqual(data['opening']['membership_expiration_date'],'2026-10-31')
        self.assertEqual(data['latest']['membership']['id'],current.pk);self.assertEqual(data['latest']['membership_validity'],'valid')
        self.assertTrue(data['changes']['membership_reference_changed']);self.assertIsNone(data['latest']['membership']['amount'])
        self.grant(self.manager,'can_view_money');self.assertEqual(self.get(studio=self.a.pk).data['comparison']['latest']['membership']['amount'],100)

    def test_all_studios_does_not_merge_another_studios_membership_into_comparison(self):
        self.purchase(studio=self.b,option=self.member,activation_date=date(2026,11,1),expiration_date=date(2026,11,30))
        all_data=self.get().data;one=self.get(studio=self.a.pk).data
        self.assertEqual(all_data['comparison'],one['comparison'])
        self.assertIsNotNone(all_data['current']['membership'])
        self.assertIsNone(all_data['comparison']['latest']['membership'])

    def test_transfer_does_not_turn_a_scope_change_into_a_client_status_change(self):
        services.transfer_case(request_id=uuid4(),actor=self.manager,case_id=self.case.pk,expected_revision=self.case.revision,studio_id=self.b.pk,assigned_to_id=None,note='Transfer')
        AttendanceVisit.objects.create(site=self.site,client=self.client,visit_studio=self.b,pricing_option=self.trial,visit_date='2026-11-20',natural_key='comparison-b',current_row_hash='comparison-b')
        data=self.get().data['comparison'];self.assertEqual(data['state'],'different_studios')
        self.assertEqual(data['opening']['studio']['id'],self.a.pk);self.assertEqual(data['latest']['studio']['id'],self.b.pk)
        self.assertTrue(all(v is None for v in data['changes'].values()))
        masked=self.get(studio=self.b.pk).data['comparison'];self.assertEqual(masked['state'],'opening_unavailable')
        self.assertIsNone(masked['opening']);self.assertTrue(all(v is None for v in masked['changes'].values()))
        self.assertNotIn('2026-10-03',str(masked))

    def test_current_without_evidence_is_unavailable_not_a_departure(self):
        AttendanceVisit.objects.filter(client=self.client).update(is_active=False)
        data=self.get(studio=self.a.pk).data['comparison'];self.assertEqual(data['state'],'current_unavailable');self.assertIsNone(data['latest']);self.assertTrue(data['same_studio'])
        self.assertTrue(all(v is None for v in data['changes'].values()));self.case.refresh_from_db();self.assertEqual(self.case.status,'open')

    def test_future_no_show_cancelled_inactive_and_hidden_attendance_do_not_become_latest_actual_attendance(self):
        for index,(day,flags,studio) in enumerate([('2026-11-22',{},self.a),('2026-11-20',{'no_show':True},self.a),('2026-11-19',{'late_cancel':True},self.a),('2026-11-18',{'is_active':False},self.a),('2026-11-21',{},self.b)]):
            AttendanceVisit.objects.create(site=self.site,client=self.client,visit_studio=studio,pricing_option=self.trial,visit_date=day,natural_key=f'cmp-visit-{index}',current_row_hash=f'cmp-{index}',**flags)
        data=self.get().data['comparison']['latest'];self.assertEqual(data['last_attendance']['date'],'2026-10-03')
        self.assertEqual(data['attended_this_month'],0)

    def test_latest_purchase_excludes_future_trial_refund_and_other_studio_rows(self):
        good=self.purchase(day=date(2026,11,10));self.purchase(day=date(2026,11,22));self.purchase(day=date(2026,11,20),option=self.trial)
        refund=self.purchase(day=date(2026,11,19));ServicePurchase.objects.filter(pk=refund.pk).update(quantity=-1,total_amount=-100)
        self.purchase(day=date(2026,11,21),studio=self.b)
        data=self.get().data['comparison']['latest'];self.assertEqual(data['latest_purchase']['id'],good.pk)

    def test_legacy_missing_and_invalid_snapshot_fields_are_not_invented_or_exposed(self):
        FollowUpCase.objects.filter(pk=self.case.pk).update(opening_snapshot={'origin_studio_id':self.a.pk,'private':'SECRET'})
        data=self.get(studio=self.a.pk).data['comparison'];self.assertFalse(data['opening']['facts_captured']);self.assertIsNone(data['opening']['trial_attendance_date'])
        self.assertIsNone(data['changes']['purchase_reference_changed']);self.assertNotIn('SECRET',str(data))
        FollowUpCase.objects.filter(pk=self.case.pk).update(opening_snapshot={'schema_version':1,'origin_studio_id':self.a.pk,'trial_attendance_date':'PRIVATE BAD DATE'})
        self.assertNotIn('PRIVATE BAD DATE',str(self.get(studio=self.a.pk).data['comparison']))
        FollowUpCase.objects.filter(pk=self.case.pk).update(opening_snapshot={'schema_version':1,'origin_studio_id':self.a.pk,'source_membership_purchase_id':{'private':'bad'},'membership_expiration_date':'bad','latest_non_trial_purchase_id':True})
        data=self.get(studio=self.a.pk).data['comparison'];self.assertIsNone(data['changes']['membership_reference_changed']);self.assertIsNone(data['changes']['purchase_reference_changed'])

    def test_reading_comparison_does_not_change_case_activity_audit_or_receipts_and_respects_scope(self):
        before=self.counts();response=self.get(studio=self.a.pk);self.assertEqual(response.status_code,200)
        self.assertEqual(self.counts(),before);self.case.refresh_from_db();self.assertEqual(self.case.revision,2)
        self.assertEqual(self.get(self.owner,studio=self.b.pk).status_code,404)
        services.close_case(request_id=uuid4(),actor=self.manager,case_id=self.case.pk,expected_revision=self.case.revision,outcome='followup_completed',note='Completed')
        before=self.counts();self.get(studio=self.a.pk);self.assertEqual(self.counts(),before)
        self.case.refresh_from_db();self.assertEqual(self.case.status,'closed')
        self.revoke(self.manager,'can_view_followup_cases');self.assertEqual(self.get().status_code,403)

    def test_membership_validity_distinguishes_monthly_category_from_validity_today(self):
        today=date(2026,11,21)
        for value,expected in [(None,'unavailable'),({'tracks_membership':False,'date':'2026-11-01','expiration_date':'2026-11-30'},'untracked_source'),({'date':'2026-11-01'},'unknown'),({'date':'2026-11-01','expiration_date':'2026-11-20'},'expired'),
                ({'date':'2026-11-01','activation_date':'2026-11-25','expiration_date':'2026-12-25'},'not_started'),
                ({'date':'2026-11-22','activation_date':'2026-11-01','expiration_date':'2026-11-30'},'future_record'),
                ({'date':'2026-11-01','expiration_date':'2026-10-31'},'invalid_dates')]:
            self.assertEqual(membership_validity(value,today),expected)
