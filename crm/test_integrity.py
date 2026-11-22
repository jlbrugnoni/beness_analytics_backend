from datetime import date
from uuid import uuid4
from unittest.mock import patch

from django.core.exceptions import ValidationError as ModelValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from . import services
from .models import ClientContactRestriction, FollowUpActivity, FollowUpAuditEntry, FollowUpCase, WorkflowReceipt
from .test_services import WorkflowFixtures


class RequestIntegrityTests(WorkflowFixtures,TestCase):
    def create_payload(self):
        return dict(actor=self.manager,client_id=self.client.pk,studio_id=self.a.pk,opening_month='2026-10-01',
            contact_date='2026-11-22',assigned_to_id=self.owner.pk)

    def contact_payload(self,case):
        return dict(actor=self.owner,case_id=case.pk,expected_revision=case.revision,activity_id=case.activities.get(status='planned').pk,
            channel='call',direction='outbound',outcome='no_answer',next_step='schedule',contact_date='2026-11-25')

    def test_request_uuid_and_positive_revision_are_mandatory(self):
        for key in (None,'bad',True,123):
            with self.subTest(key=key),self.assertRaises(ValidationError):services.create_case(request_id=key,**self.create_payload())
        case=self.make_case();before=self.counts()
        for revision in (None,True,0,-1,'2'):
            with self.subTest(revision=revision),self.assertRaises(ValidationError):services.schedule_contact(request_id=uuid4(),actor=self.owner,
                case_id=case.pk,expected_revision=revision,contact_date='2026-11-25')
        self.assertEqual(self.counts(),before)

    def test_create_retry_returns_existing_result_without_duplicate_effects(self):
        key=uuid4();payload=self.create_payload()
        first=services.create_case(request_id=key,**payload)
        second=services.create_case(request_id=str(key),**payload)
        self.assertEqual(first.pk,second.pk);self.assertTrue(second._crm_replayed)
        self.assertFalse(first._crm_replayed);self.assertEqual(first.revision,second._crm_applied_revision)
        self.assertEqual(FollowUpCase.objects.count(),1);self.assertEqual(FollowUpActivity.objects.count(),1)
        self.assertEqual(FollowUpAuditEntry.objects.count(),2);self.assertEqual(WorkflowReceipt.objects.count(),1)
        self.assertEqual(len(WorkflowReceipt.objects.get().fingerprint),64)

    def test_reusing_a_key_with_a_different_payload_or_action_conflicts(self):
        key=uuid4();payload=self.create_payload();case=services.create_case(request_id=key,**payload);before=self.counts()
        with self.assertRaises(services.Conflict):services.create_case(request_id=key,**{**payload,'contact_date':'2026-11-29'})
        with self.assertRaises(services.Conflict):services.assign_case(request_id=key,actor=self.manager,case_id=case.pk,
            expected_revision=case.revision,assigned_to_id=None)
        self.assertEqual(self.counts(),before)

    def test_contact_retry_records_one_attempt_and_one_next_plan(self):
        case=self.make_case();key=uuid4();payload=self.contact_payload(case)
        first=services.record_contact(request_id=key,**payload);before=self.counts()
        second=services.record_contact(request_id=key,**payload)
        self.assertEqual(first.pk,second.pk);self.assertEqual(before,self.counts())
        self.assertEqual(case.activities.filter(status='completed').count(),1)
        self.assertEqual(case.activities.filter(status='planned').count(),1)
        self.assertTrue(second._crm_replayed)

    def test_replay_after_newer_work_returns_current_state_and_original_applied_revision(self):
        case=self.make_case();key=uuid4();payload=self.contact_payload(case)
        saved=services.record_contact(request_id=key,**payload)
        changed=services.schedule_contact(request_id=uuid4(),actor=self.owner,case_id=case.pk,
            expected_revision=saved.revision,contact_date='2026-11-28')
        before=self.counts();replay=services.record_contact(request_id=key,**payload)
        self.assertEqual(replay.revision,changed.revision);self.assertEqual(replay._crm_applied_revision,saved.revision)
        self.assertEqual(replay.activities.get(status='planned').scheduled_date,date(2026,11,28));self.assertEqual(before,self.counts())

    def test_distinct_key_does_not_bypass_an_outdated_screen(self):
        case=self.make_case();payload=self.contact_payload(case)
        services.record_contact(request_id=uuid4(),**payload);before=self.counts()
        with self.assertRaises(services.Conflict):services.record_contact(request_id=uuid4(),**payload)
        self.assertEqual(before,self.counts())

    def test_replay_rechecks_current_permissions_and_current_case_scope(self):
        case=self.make_case();key=uuid4();payload=self.contact_payload(case)
        saved=services.record_contact(request_id=key,**payload)
        self.revoke(self.owner,'can_contact_clients')
        with self.assertRaises(PermissionDenied):services.record_contact(request_id=key,**payload)
        self.grant(self.owner,'can_contact_clients')
        services.transfer_case(request_id=uuid4(),actor=self.manager,case_id=case.pk,expected_revision=saved.revision,
            studio_id=self.b.pk,assigned_to_id=None,note='Transfer')
        with self.assertRaises(NotFound):services.record_contact(request_id=key,**payload)

    def test_same_uuid_is_scoped_to_actor(self):
        key=uuid4();payload={**self.create_payload(),'assigned_to_id':None}
        case=services.create_case(request_id=key,**payload)
        claimed=services.claim_case(request_id=key,actor=self.owner,case_id=case.pk,expected_revision=case.revision)
        self.assertEqual(claimed.assigned_to_id,self.owner.pk)
        self.assertEqual(WorkflowReceipt.objects.filter(request_id=key).count(),2)

    def test_failure_rolls_back_receipt_contact_plan_and_audit_and_can_be_retried(self):
        case=self.make_case();before=self.counts();key=uuid4();payload=self.contact_payload(case)
        with patch('crm.services._finish',side_effect=ModelValidationError('Simulated final invariant failure')):
            with self.assertRaises(ValidationError):services.record_contact(request_id=key,**payload)
        self.assertEqual(before,self.counts());self.assertFalse(WorkflowReceipt.objects.filter(request_id=key).exists())
        saved=services.record_contact(request_id=key,**payload);self.assertFalse(saved._crm_replayed)
        self.assertEqual(case.activities.filter(status='completed').count(),1)

    def test_receipt_save_failure_rolls_back_all_business_writes(self):
        case=self.make_case();before=self.counts();key=uuid4()
        with patch.object(WorkflowReceipt,'save',side_effect=RuntimeError('Simulated storage failure')):
            with self.assertRaises(RuntimeError):services.record_contact(request_id=key,**self.contact_payload(case))
        self.assertEqual(before,self.counts())
        self.assertFalse(WorkflowReceipt.objects.filter(request_id=key).exists())

    def test_old_removal_retry_cannot_remove_a_new_do_not_contact_request(self):
        case=self.make_case()
        old=services.set_do_not_contact(request_id=uuid4(),actor=self.owner,client_id=self.client.pk,studio_id=self.a.pk,note='First opt-out')
        key=uuid4();payload=dict(actor=self.manager,client_id=self.client.pk,studio_id=self.a.pk,restriction_id=old.pk,expected_revision=old.revision,note='Client withdraws first opt-out')
        services.remove_do_not_contact(request_id=key,**payload)
        new=services.set_do_not_contact(request_id=uuid4(),actor=self.owner,client_id=self.client.pk,studio_id=self.a.pk,note='Second explicit opt-out')
        replay=services.remove_do_not_contact(request_id=key,**payload);self.assertTrue(replay._crm_replayed)
        self.assertEqual(replay.pk,old.pk);new.refresh_from_db();self.assertIsNone(new.removed_at)
        with self.assertRaises(NotFound):services.remove_do_not_contact(request_id=uuid4(),**payload)
        with self.assertRaises(services.Conflict):services.remove_do_not_contact(request_id=uuid4(),**{**payload,'restriction_id':new.pk,'expected_revision':2})
        case.refresh_from_db();self.assertEqual(case.status,'restricted_review');self.assertFalse(case.activities.filter(status='planned').exists())

    def test_completed_receipt_is_immutable_and_result_constraint_rejects_partial_success(self):
        case=self.make_case();receipt=WorkflowReceipt.objects.get(case=case)
        receipt.fingerprint='x'*64
        with self.assertRaises(ModelValidationError):receipt.save()
        with self.assertRaises(ModelValidationError):WorkflowReceipt.objects.filter(pk=receipt.pk).update(action='changed')
        with self.assertRaises(IntegrityError),transaction.atomic():
            WorkflowReceipt.objects.bulk_create([WorkflowReceipt(actor=self.owner,request_id=uuid4(),action='claim_case',fingerprint='x'*64,
                completed_at=services.timezone.now(),applied_revision=1)])

    def test_compare_and_swap_prevents_an_unexpected_version_change(self):
        case=self.make_case();payload=self.contact_payload(case);before=self.counts()
        original=services._finish
        def competing_version(instance):
            FollowUpCase.objects.filter(pk=instance.pk).update(revision=instance.revision+1)
            return original(instance)
        with patch('crm.services._finish',side_effect=competing_version):
            with self.assertRaises(services.Conflict):services.record_contact(request_id=uuid4(),**payload)
        self.assertEqual(before,self.counts());case.refresh_from_db();self.assertEqual(case.revision,payload['expected_revision'])

    def test_fresh_optout_supersedes_a_stale_removal_and_retains_each_private_request(self):
        from .access import visible_restriction_assertions
        from .models import ContactRestrictionAssertion
        case=self.make_case()
        first=services.set_do_not_contact(request_id=uuid4(),actor=self.owner,client_id=self.client.pk,studio_id=self.a.pk,note='First request at A')
        services.reschedule_review(request_id=uuid4(),actor=self.manager,case_id=case.pk,expected_revision=FollowUpCase.objects.get(pk=case.pk).revision,
            review_date='2026-11-29',note='Manager reviewing next week')
        payload=dict(actor=self.owner,case_id=case.pk,expected_revision=FollowUpCase.objects.get(pk=case.pk).revision,
            channel='call',direction='inbound',outcome='do_not_contact',next_step='preserve',notes='Client repeats stop request')
        services.record_contact(request_id=uuid4(),**payload)
        with self.assertRaises(services.Conflict):services.remove_do_not_contact(request_id=uuid4(),actor=self.manager,client_id=self.client.pk,
            studio_id=self.a.pk,restriction_id=first.pk,expected_revision=first.revision,note='Stale withdrawal')
        first.refresh_from_db();self.assertIsNone(first.removed_at);self.assertEqual(first.revision,2)
        self.assertEqual(ContactRestrictionAssertion.objects.filter(restriction=first).count(),2)
        case.refresh_from_db();self.assertEqual(case.review_date,date(2026,11,29))
        self.assertEqual(visible_restriction_assertions(self.owner).count(),2)

    def test_transient_storage_failure_rolls_back_and_requires_safe_retry(self):
        from django.db import OperationalError
        case=self.make_case();before=self.counts();payload=self.contact_payload(case);key=uuid4()
        cause=Exception('synthetic busy error');cause.sqlite_errorname='SQLITE_BUSY'
        failure=OperationalError('synthetic busy error');failure.__cause__=cause
        with patch('crm.services._finish',side_effect=failure):
            with self.assertRaises(services.Conflict):services.record_contact(request_id=key,**payload)
        self.assertEqual(before,self.counts())
        saved=services.record_contact(request_id=key,**payload);self.assertFalse(saved._crm_replayed)

    def test_private_reassertions_remain_studio_scoped(self):
        from .access import visible_restriction_assertions
        from .models import ContactRestrictionAssertion
        case=self.make_case()
        first=services.set_do_not_contact(request_id=uuid4(),actor=self.owner,client_id=self.client.pk,studio_id=self.a.pk,note='Private at A')
        # B has authorized client evidence, independently of whether it owns a case.
        from core_data.models import AttendanceVisit
        AttendanceVisit.objects.create(site=self.site,visit_studio=self.b,client=self.client,pricing_option=self.trial,
            visit_date=date(2026,10,4),visit_time_raw='10:00',natural_key='assertion-b',current_row_hash='assertion-b')
        self.grant(self.manager,'can_view_client_interactions','can_contact_clients')
        services.set_do_not_contact(request_id=uuid4(),actor=self.manager,client_id=self.client.pk,studio_id=self.b.pk,note='Private at B')
        self.assertEqual(ContactRestrictionAssertion.objects.count(),2)
        self.assertEqual(list(visible_restriction_assertions(self.owner).values_list('note',flat=True)),['Private at A'])
        self.assertEqual(first.assertions.count(),2)

    def test_local_integrity_walkthrough_is_guarded_and_rollback_only(self):
        from io import StringIO
        from django.core.management import call_command
        from django.core.management.base import CommandError
        from crm.management.commands.verify_crm_integrity import Command
        from core_data.models import Client,CustomUser,Site
        models=(Client,CustomUser,Site,WorkflowReceipt,FollowUpCase,FollowUpActivity,FollowUpAuditEntry,ClientContactRestriction)
        counts=lambda:[model.objects.count() for model in models]
        with self.assertRaises(CommandError):call_command('verify_crm_integrity',stdout=StringIO())
        before=counts();output=StringIO()
        with patch.object(Command,'assert_local_working_copy'):call_command('verify_crm_integrity',stdout=output)
        self.assertEqual(before,counts());self.assertIn('PASS: all synthetic integrity examples rolled back',output.getvalue())
