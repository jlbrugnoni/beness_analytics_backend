from datetime import date, datetime, timezone as dt_timezone
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from core_data.models import AttendanceVisit, ServicePurchase
from .models import FollowUpCase
from .test_services import WorkflowFixtures


class TrialFollowupStatusTests(WorkflowFixtures, TestCase):
    def setUp(self):
        super().setUp()
        self.case = self.make_case()
        self.api = APIClient()
        self.api.force_authenticate(self.manager)

    def board(self, **params):
        response = self.api.get(reverse('crm-board'), {'ownership': 'all', 'column': 'upcoming', **params})
        self.assertEqual(response.status_code, 200, response.data)
        return response.data

    def detail(self):
        response = self.api.get(reverse('crm-contact-context', args=[self.case.pk]), {'studio': self.a.pk})
        self.assertEqual(response.status_code, 200, response.data)
        return response.data

    def assert_consistent(self, changed, reason):
        board = self.board()['results'][0]['status_change']
        detail = self.detail()
        self.assertEqual(board['changed'], changed)
        self.assertEqual(board['current_reason'], reason)
        self.assertEqual(detail['comparison']['changes']['classification_changed'], changed)
        self.assertEqual(detail['comparison']['latest']['reason'], reason)
        return detail

    def test_unconverted_trial_remains_relevant_after_multiple_months_without_writes(self):
        before = list(FollowUpCase.objects.filter(pk=self.case.pk).values())
        activities = list(self.case.activities.order_by('pk').values())
        for day in [date(2026, 12, 21), date(2027, 1, 21)]:
            now = datetime(day.year, day.month, day.day, 12, tzinfo=dt_timezone.utc)
            with patch('crm.services.timezone.now', return_value=now), patch('crm.contacts.local_date', return_value=now.date()):
                data = self.board(column='overdue')
                self.assertEqual(data['status_changed']['count'], 0)
                self.assertEqual(data['results'][0]['status_change']['current_reason'], 'trial')
                detail = self.detail()
                self.assertFalse(detail['reason_update']['eligible'])
                self.assertEqual(detail['comparison']['latest']['reason_context'], 'trial_pending_purchase')
                self.assertEqual(detail['comparison']['latest']['monthly_reason'], 'other')
        self.assertEqual(list(FollowUpCase.objects.filter(pk=self.case.pk).values()), before)
        self.assertEqual(list(self.case.activities.order_by('pk').values()), activities)

    def test_trial_fee_is_not_a_followup_conversion(self):
        self.purchase(option=self.trial, day=date(2026, 11, 4))
        self.assert_consistent(False, 'trial')

    def test_actual_non_trial_attendance_without_purchase_does_not_convert_trial(self):
        AttendanceVisit.objects.create(site=self.site, visit_studio=self.a, client=self.client, pricing_option=self.pack,
            visit_date=date(2026, 11, 10), natural_key='trial-extra-visit', current_row_hash='trial-extra-visit')
        detail = self.assert_consistent(False, 'trial')
        self.assertEqual(detail['comparison']['latest']['monthly_reason'], 'returning_other_non_member')

    def test_old_purchase_before_trial_does_not_resolve_trial(self):
        self.purchase(option=self.pack, day=date(2026, 9, 1))
        self.assert_consistent(False, 'trial')

    def test_genuine_purchase_more_than_30_days_after_trial_is_still_flagged(self):
        self.purchase(option=self.pack, day=date(2026, 11, 18))
        detail = self.assert_consistent(True, 'new_non_member')
        self.assertFalse(detail['reason_update']['eligible'])
        self.assertEqual(self.board(status_changed='1')['count'], 1)
        self.case.refresh_from_db()
        self.assertEqual(self.case.status, 'open')
        self.assertEqual(self.case.primary_reason, 'trial')

    def test_purchase_after_trial_is_not_forgotten_when_monthly_category_becomes_other(self):
        self.purchase(option=self.pack, day=date(2026, 10, 4))
        now = datetime(2027, 1, 21, 12, tzinfo=dt_timezone.utc)
        with patch('crm.services.timezone.now', return_value=now), patch('crm.contacts.local_date', return_value=now.date()):
            data = self.board(column='overdue')
            self.assertEqual(data['results'][0]['status_change']['current_reason'], 'abandoned_non_member')
            detail = self.detail()
            self.assertEqual(detail['comparison']['latest']['monthly_reason'], 'other')
            self.assertEqual(detail['comparison']['latest']['reason_context'], 'last_meaningful_status')
            self.assertTrue(detail['comparison']['changes']['classification_changed'])

    def test_other_studio_purchase_does_not_convert_this_studio_trial(self):
        self.purchase(studio=self.b, option=self.member, day=date(2026, 11, 4),
                      activation_date=date(2026, 11, 4), expiration_date=date(2026, 12, 31))
        self.assert_consistent(False, 'trial')
        self.assertEqual(self.board(studio=self.a.pk)['status_changed']['count'], 0)

    def test_future_purchase_is_not_a_current_conversion_even_with_backdated_activation(self):
        self.purchase(option=self.member, day=date(2026, 11, 22),
                      activation_date=date(2026, 11, 1), expiration_date=date(2026, 12, 31))
        detail = self.assert_consistent(False, 'trial')
        self.assertEqual(detail['comparison']['latest']['monthly_reason'], 'new_member')

    def test_membership_activation_is_a_real_change_even_if_purchased_before_trial(self):
        self.purchase(option=self.member, day=date(2026, 10, 1),
                      activation_date=date(2026, 11, 1), expiration_date=date(2026, 12, 31))
        self.assert_consistent(True, 'new_member')

    def test_refunds_and_nonpositive_records_are_not_trial_conversions(self):
        for index, (quantity, amount) in enumerate([(-1, -100), (1, -100), (0, 0)]):
            ServicePurchase.objects.create(site=self.site, studio=self.a, client=self.client,
                pricing_option=self.pack, sale_date=date(2026, 11, 4), quantity=quantity,
                total_amount=amount, natural_key=f'trial-invalid-{index}', current_row_hash=f'trial-invalid-{index}')
        self.assert_consistent(False, 'trial')

    def test_hidden_or_transferred_opening_does_not_reveal_a_trial_reason(self):
        FollowUpCase.objects.filter(pk=self.case.pk).update(opening_snapshot={'origin_studio_id': self.hidden.pk})
        data = self.detail()['comparison']
        self.assertFalse(data['opening_available'])
        self.assertEqual(data['latest']['reason'], 'other')
        self.assertEqual(data['latest']['reason_context'], 'monthly_classification')

    def test_deliberately_reviewed_reason_is_not_silently_rewritten(self):
        from django.utils import timezone
        FollowUpCase.objects.filter(pk=self.case.pk).update(working_reason='other', reason_updated_at=timezone.now(),
            reason_updated_by=self.manager, reason_updated_studio=self.a)
        detail = self.assert_consistent(False, 'other')
        self.assertEqual(detail['comparison']['opening']['reason'], 'trial')


class HistoricalFollowupStatusTests(WorkflowFixtures, TestCase):
    """Same API contracts for historical membership and pack follow-ups."""
    def setUp(self):
        super().setUp()
        self.case = self.make_case()
        self.api = APIClient()
        self.api.force_authenticate(self.manager)
        AttendanceVisit.objects.all().delete()
        self.old = self.purchase(option=self.member, day=date(2026, 9, 1),
            activation_date=date(2026, 9, 1), expiration_date=date(2026, 9, 30))
        FollowUpCase.objects.filter(pk=self.case.pk).update(primary_reason='not_renewed_inactive',
            opening_snapshot={'schema_version': 1, 'origin_studio_id': self.a.pk,
                'source_membership_purchase_id': self.old.pk, 'membership_expiration_date': '2026-09-30'})
        self.case.refresh_from_db()

    board = TrialFollowupStatusTests.board
    detail = TrialFollowupStatusTests.detail
    assert_consistent = TrialFollowupStatusTests.assert_consistent
    def test_inactive_membership_survives_empty_month_without_writes(self):
        before = list(FollowUpCase.objects.filter(pk=self.case.pk).values())
        detail = self.assert_consistent(False, 'not_renewed_inactive')
        self.assertEqual(detail['comparison']['latest']['monthly_reason'], 'other')
        self.assertEqual(detail['comparison']['latest']['reason_context'], 'last_meaningful_status')
        self.assertFalse(detail['reason_update']['eligible'])
        self.assertEqual(self.board(status_changed='1')['count'], 0)
        self.assertEqual(list(FollowUpCase.objects.filter(pk=self.case.pk).values()), before)

    def test_return_without_payment_is_a_real_change(self):
        AttendanceVisit.objects.create(site=self.site, visit_studio=self.a, client=self.client,
            pricing_option=self.pack, visit_date=date(2026, 11, 10), revenue=0,
            natural_key='historical-return', current_row_hash='historical-return')
        self.assert_consistent(True, 'not_renewed_attending_unpaid')

    def test_return_with_payment_is_a_real_change(self):
        AttendanceVisit.objects.create(site=self.site, visit_studio=self.a, client=self.client,
            pricing_option=self.pack, visit_date=date(2026, 11, 10), revenue=15,
            natural_key='historical-paid', current_row_hash='historical-paid')
        self.assert_consistent(True, 'not_renewed_attending_paid')

    def test_no_show_late_cancel_and_other_studio_do_not_change_inactivity(self):
        for n, kwargs in enumerate([{'no_show': True}, {'late_cancel': True}, {'visit_studio': self.b}]):
            AttendanceVisit.objects.create(**{'site': self.site, 'visit_studio': self.a,
                'client': self.client, 'pricing_option': self.pack, 'visit_date': date(2026, 11, 10),
                'natural_key': f'historical-missed-{n}', 'current_row_hash': f'historical-missed-{n}', **kwargs})
        self.assert_consistent(False, 'not_renewed_inactive')

    def test_new_membership_is_not_hidden_by_historical_inactivity(self):
        self.purchase(option=self.member, day=date(2026, 11, 1),
            activation_date=date(2026, 11, 1), expiration_date=date(2026, 12, 31))
        self.assert_consistent(True, 'reactivated_member')

    def test_pack_purchase_replaces_historical_membership_situation(self):
        self.purchase(day=date(2026, 11, 1))
        self.assert_consistent(True, 'returning_other_non_member')

    def test_abandoned_pack_survives_empty_month(self):
        self.old.delete()
        self.purchase(day=date(2026, 9, 1))
        FollowUpCase.objects.filter(pk=self.case.pk).update(primary_reason='abandoned_non_member')
        self.case.refresh_from_db()
        self.assert_consistent(False, 'abandoned_non_member')

    def test_working_reason_baseline_is_preserved(self):
        FollowUpCase.objects.filter(pk=self.case.pk).update(primary_reason='not_renewed_attending_unpaid',
            working_reason='not_renewed_inactive', reason_updated_studio=self.a,
            reason_updated_by=self.manager, reason_updated_at=datetime(2026, 11, 1, tzinfo=dt_timezone.utc))
        self.case.refresh_from_db()
        self.assert_consistent(False, 'not_renewed_inactive')

    def test_hidden_opening_does_not_use_historical_reason(self):
        FollowUpCase.objects.filter(pk=self.case.pk).update(opening_snapshot={'origin_studio_id': self.hidden.pk})
        detail = self.detail()['comparison']
        self.assertFalse(detail['opening_available'])
        self.assertEqual(detail['latest']['reason'], 'other')

    def test_repeated_unpaid_attendance_does_not_turn_expired_member_into_pack_client(self):
        for month in (10, 11):
            AttendanceVisit.objects.create(site=self.site, visit_studio=self.a, client=self.client,
                pricing_option=self.pack, visit_date=date(2026, month, 10), revenue=0,
                natural_key=f'repeat-return-{month}', current_row_hash=f'repeat-return-{month}')
        self.assert_consistent(True, 'not_renewed_attending_unpaid')

    def test_reason_update_uses_historical_situation_and_clears_changed_badge(self):
        from uuid import uuid4
        self.grant(self.manager, 'can_update_followup_reason')
        AttendanceVisit.objects.create(site=self.site, visit_studio=self.a, client=self.client,
            pricing_option=self.pack, visit_date=date(2026, 11, 10), revenue=0,
            natural_key='history-reason-refresh', current_row_hash='history-reason-refresh')
        context = self.detail()
        update = context['reason_update']
        self.assertTrue(update['eligible'])
        response = self.api.post(reverse('crm-reason-update', args=[self.case.pk]) + f'?studio={self.a.pk}', {
            'request_id': str(uuid4()), 'expected_revision': context['case']['revision'],
            'target_reason': update['target_reason'], 'source_version': update['source_version'],
            'note': 'Reviewed returning client'}, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        self.case.refresh_from_db()
        self.assertEqual(self.case.primary_reason, 'not_renewed_inactive')
        self.assertEqual(self.case.working_reason, 'not_renewed_attending_unpaid')
        self.assert_consistent(False, 'not_renewed_attending_unpaid')

    def test_attendance_with_unknown_service_still_counts_as_unpaid_return(self):
        AttendanceVisit.objects.create(site=self.site, visit_studio=self.a, client=self.client,
            visit_date=date(2026, 11, 10), revenue=0,
            natural_key='history-unknown-service', current_row_hash='history-unknown-service')
        self.assert_consistent(True, 'not_renewed_attending_unpaid')
