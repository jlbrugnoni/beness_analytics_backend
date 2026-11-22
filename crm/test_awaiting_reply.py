from uuid import uuid4
from datetime import timedelta
from django.test import TestCase
from django.core.exceptions import ValidationError as ModelValidationError
from django.db import IntegrityError, transaction
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from .test_services import WorkflowFixtures, work, CONTACT
from .models import FollowUpActivity, ContactReplyResolution, StudioFollowUpWorkflow, WorkflowReceipt
from . import services


class AwaitingReplyTests(WorkflowFixtures, TestCase):
    def pending(self, case=None, **changes):
        case = case or self.make_case()
        work.record_contact(**{**dict(actor=self.owner,case_id=case.pk,channel='whatsapp',direction='outbound',
                                  outcome='awaiting_reply',next_step='preserve',notes='Sent information'),**changes})
        return case.activities.filter(outcome='awaiting_reply').latest('pk')

    def resolve(self, activity, **changes):
        return work.resolve_contact_reply(**{**dict(actor=self.owner,case_id=activity.case_id,activity_id=activity.pk,
                                                outcome='interested',response_notes='Would like to return'),**changes})

    def test_message_has_pending_state_and_preserves_existing_plan_without_new_date(self):
        case=self.make_case();plan=case.activities.get(status='planned')
        activity=self.pending(case)
        self.assertEqual(activity.interaction_state,'awaiting_reply')
        self.assertEqual(activity.performed_by,self.owner)
        self.assertIsNotNone(activity.recorded_at);self.assertIsNotNone(activity.completed_at)
        self.assertEqual(case.activities.get(status='planned').pk,plan.pk)
        self.assertEqual(case.activities.get(status='planned').scheduled_date,plan.scheduled_date)
        self.assertEqual(ContactReplyResolution.objects.count(),0)

    def test_existing_interactions_remain_completed_and_immutable(self):
        case=self.make_case();self.record(case)
        activity=case.activities.get(status='completed')
        self.assertEqual(activity.interaction_state,'completed')
        activity.notes='Changed original'
        with self.assertRaises(ModelValidationError):activity.save()
        with self.assertRaises(NotFound):self.resolve(activity)

    def test_only_outbound_messages_can_await_reply(self):
        case=self.make_case()
        for channel,direction in [('call','outbound'),('in_person','outbound'),('other','outbound'),('whatsapp','inbound')]:
            with self.subTest(channel=channel,direction=direction),self.assertRaises(ValidationError):
                work.record_contact(actor=self.owner,case_id=case.pk,channel=channel,direction=direction,outcome='awaiting_reply',next_step='preserve')
        for channel in ['whatsapp','email','sms']:
            self.pending(case,channel=channel)
            # Multiple sent messages are independent; a new contact never resolves an older message.
            self.assertEqual(case.activities.filter(outcome='awaiting_reply').count(),['whatsapp','email','sms'].index(channel)+1)

    def test_completion_preserves_original_and_records_colleague_and_audit(self):
        activity=self.pending();original={f:getattr(activity,f) for f in ['notes','completed_at','recorded_at','performed_by_id','outcome']}
        StudioFollowUpWorkflow.objects.create(studio=self.a,shared_mode=True)
        colleague=self.user('reply-colleague',CONTACT,[self.a])
        self.resolve(activity,actor=colleague)
        activity=FollowUpActivity.objects.select_related('reply_resolution').get(pk=activity.pk)
        self.assertEqual(activity.interaction_state,'completed')
        self.assertEqual({f:getattr(activity,f) for f in original},original)
        completion=activity.reply_resolution
        self.assertEqual(completion.completed_by,colleague);self.assertEqual(completion.response_notes,'Would like to return')
        self.assertEqual(completion.outcome,'interested')
        event=activity.audit_entries.get(event='reply_completed')
        self.assertEqual(event.actor,colleague);self.assertEqual(event.after['resolution_id'],completion.pk)
        completion.response_notes='Rewrite'
        with self.assertRaises(ModelValidationError):completion.save()
        with self.assertRaises(ModelValidationError):ContactReplyResolution.objects.filter(pk=completion.pk).update(outcome='other')
        with self.assertRaises(ModelValidationError):completion.delete()

    def test_completion_is_idempotent_and_competing_completion_conflicts(self):
        activity=self.pending();case=activity.case;case.refresh_from_db();key=uuid4()
        payload=dict(actor=self.owner,case_id=case.pk,activity_id=activity.pk,outcome='no_answer',expected_revision=case.revision)
        saved=services.resolve_contact_reply(request_id=key,**payload)
        replay=services.resolve_contact_reply(request_id=key,**payload)
        self.assertTrue(replay._crm_replayed);self.assertEqual(saved.revision,replay.revision)
        self.assertEqual(ContactReplyResolution.objects.count(),1)
        with self.assertRaises(services.Conflict):services.resolve_contact_reply(request_id=uuid4(),**payload)
        with self.assertRaises(services.Conflict):self.resolve(activity)
        with self.assertRaises(services.Conflict):services.resolve_contact_reply(request_id=key,**{**payload,'outcome':'interested'})

    def test_history_access_and_contact_permission_are_both_required(self):
        activity=self.pending()
        with self.assertRaises(PermissionDenied):self.resolve(activity,actor=self.viewer)
        self.revoke(self.owner,'can_contact_clients')
        with self.assertRaises(PermissionDenied):self.resolve(activity)
        self.grant(self.owner,'can_contact_clients');self.revoke(self.owner,'can_view_client_interactions')
        with self.assertRaises(PermissionDenied):self.resolve(activity)
        self.assertEqual(ContactReplyResolution.objects.count(),0)

    def test_assignment_mode_requires_other_contact_permission_and_explanation(self):
        activity=self.pending()
        self.grant(self.viewer,'can_contact_clients','can_view_client_interactions')
        with self.assertRaises(PermissionDenied):self.resolve(activity,actor=self.viewer,change_note='Shift coverage')
        with self.assertRaises(ValidationError):self.resolve(activity,actor=self.cover)
        self.resolve(activity,actor=self.cover,change_note='Client called during my shift')

    def test_scope_and_case_activity_matching_are_enforced(self):
        activity=self.pending()
        outsider=self.user('reply-outsider',CONTACT+['can_view_other_cases'],[self.b])
        with self.assertRaises(NotFound):self.resolve(activity,actor=outsider)
        with self.assertRaises(NotFound):self.resolve(activity,activity_id=999999)
        # A later transfer does not expose the original studio's private message.
        work.transfer_case(actor=self.manager,case_id=activity.case_id,studio_id=self.b.pk,note='Moved',assigned_to_id=None)
        with self.assertRaises(NotFound):self.resolve(activity,actor=outsider,change_note='Coverage')

    def test_stale_form_and_revoked_access_replay_are_rejected(self):
        activity=self.pending();case=activity.case;case.refresh_from_db();revision=case.revision
        work.schedule_contact(actor=self.owner,case_id=case.pk,contact_date='2026-11-26')
        with self.assertRaises(services.Conflict):services.resolve_contact_reply(request_id=uuid4(),actor=self.owner,case_id=case.pk,activity_id=activity.pk,outcome='no_answer',expected_revision=revision)
        case.refresh_from_db();key=uuid4();payload=dict(actor=self.owner,case_id=case.pk,activity_id=activity.pk,outcome='no_answer',expected_revision=case.revision)
        services.resolve_contact_reply(request_id=key,**payload)
        self.revoke(self.owner,'can_contact_clients')
        with self.assertRaises(PermissionDenied):services.resolve_contact_reply(request_id=key,**payload)

    def test_invalid_final_outcome_or_note_rolls_back_everything(self):
        activity=self.pending();before=WorkflowReceipt.objects.count()
        for values in [{'outcome':'awaiting_reply'},{'outcome':'other','response_notes':' '},{'outcome':'do_not_contact'},{'outcome':'already_bought'}]:
            with self.subTest(values=values),self.assertRaises(ValidationError):self.resolve(activity,**values)
        self.assertEqual(ContactReplyResolution.objects.count(),0);self.assertEqual(WorkflowReceipt.objects.count(),before)

    def test_purchase_and_optout_reuse_existing_workflow_safeguards(self):
        activity=self.pending()
        self.resolve(activity,outcome='already_bought',next_step='await_confirmation',review_date='2026-11-25',purchase_note='Client reports membership purchase')
        activity.case.refresh_from_db();self.assertEqual(activity.case.status,'awaiting_confirmation')
        # A second pending message remains independent and an opt-out restricts the client site-wide.
        other=FollowUpActivity.objects.create(case=activity.case,studio=self.a,created_by=self.owner,status='completed',channel='email',direction='outbound',outcome='awaiting_reply',performed_by=self.owner,completed_at=activity.completed_at,recorded_at=activity.recorded_at)
        self.resolve(other,outcome='do_not_contact',next_step='restrict',response_notes='Please stop contacting me')
        activity.case.refresh_from_db();self.assertEqual(activity.case.status,'restricted_review')

    def test_closing_case_does_not_silently_resolve_message_and_history_can_be_completed(self):
        activity=self.pending()
        work.close_case(actor=self.owner,case_id=activity.case_id,outcome='followup_completed',note='End case')
        activity.refresh_from_db();self.assertEqual(activity.interaction_state,'awaiting_reply')
        self.resolve(activity,outcome='no_answer')
        activity=FollowUpActivity.objects.get(pk=activity.pk);self.assertEqual(activity.interaction_state,'completed')
        self.assertEqual(activity.case.status,'closed')

    def test_history_exposes_pending_then_response_without_replacing_original(self):
        from rest_framework.test import APIClient
        from django.urls import reverse
        activity=self.pending();api=APIClient();api.force_authenticate(self.owner)
        url=reverse('crm-contact-history',args=[activity.case_id])
        pending=api.get(url,{'kind':'contacts'})
        self.assertEqual(pending.status_code,200)
        self.assertEqual(pending.data['results'][0]['interaction_state'],'awaiting_reply')
        self.assertIsNone(pending.data['results'][0]['response'])
        self.resolve(activity)
        finished=api.get(url,{'kind':'contacts'}).data['results'][0]
        self.assertEqual(finished['interaction_state'],'completed')
        self.assertEqual(finished['notes'],'Sent information')
        self.assertEqual(finished['outcome'],'awaiting_reply')
        self.assertEqual(finished['response']['outcome'],'interested')
        self.assertEqual(finished['response']['completed_by']['id'],self.owner.pk)

    def test_pending_interaction_cannot_be_completed_through_another_case(self):
        activity=self.pending()
        work.close_case(actor=self.owner,case_id=activity.case_id,outcome='followup_completed',note='End old case')
        another=self.make_case()
        with self.assertRaises(NotFound):self.resolve(activity,case_id=another.pk)
        self.assertEqual(ContactReplyResolution.objects.count(),0)

    def test_database_rejects_pending_call_and_resolution_has_unique_parent(self):
        activity=self.pending()
        with self.assertRaises(IntegrityError),transaction.atomic():
            FollowUpActivity.objects.filter(pk=activity.pk).update(channel='call')
        self.resolve(activity)
        with self.assertRaises(IntegrityError),transaction.atomic():
            ContactReplyResolution.objects.bulk_create([ContactReplyResolution(activity=activity,outcome='no_answer',completed_by=self.owner)])
        with self.assertRaises(ModelValidationError):
            ContactReplyResolution(activity=activity,outcome='no_answer',completed_by=self.owner,completed_at=activity.completed_at-timedelta(days=1)).full_clean()


from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import skipUnless
from django.db import connection,connections,close_old_connections
from django.test import TransactionTestCase
from rest_framework.exceptions import APIException


@skipUnless(connection.vendor=='postgresql','Requires the disposable PostgreSQL test database.')
class AwaitingReplyRaces(WorkflowFixtures,TransactionTestCase):
    def race(self,*calls):
        gate=Barrier(len(calls))
        def run(call):
            close_old_connections()
            try:
                gate.wait(timeout=10)
                result=call()
                return ('ok',getattr(result,'_crm_replayed',False))
            except APIException as error:return (type(error).__name__,error.status_code)
            finally:connections['default'].close()
        with ThreadPoolExecutor(max_workers=len(calls)) as pool:
            jobs=[pool.submit(run,call) for call in calls]
            return [job.result(timeout=30) for job in jobs]

    def prepare(self):
        case=self.make_case();StudioFollowUpWorkflow.objects.create(studio=self.a,shared_mode=True)
        work.record_contact(actor=self.owner,case_id=case.pk,channel='email',direction='outbound',outcome='awaiting_reply',next_step='preserve')
        activity=case.activities.get(outcome='awaiting_reply');case.refresh_from_db()
        return dict(actor=self.owner,case_id=case.pk,activity_id=activity.pk,outcome='interested',expected_revision=case.revision)

    def test_two_staff_cannot_complete_the_same_message(self):
        payload=self.prepare();colleague=self.user('reply-race-staff',CONTACT,[self.a])
        results=self.race(lambda:services.resolve_contact_reply(request_id=uuid4(),**payload),
                          lambda:services.resolve_contact_reply(request_id=uuid4(),**{**payload,'actor':colleague}))
        self.assertEqual(sorted(result[0] for result in results),['Conflict','ok'],results)
        self.assertEqual(ContactReplyResolution.objects.count(),1)

    def test_same_completion_request_replays_once(self):
        payload=self.prepare();key=uuid4()
        results=self.race(lambda:services.resolve_contact_reply(request_id=key,**payload),lambda:services.resolve_contact_reply(request_id=key,**payload))
        self.assertEqual(sorted(results),[('ok',False),('ok',True)],results)
        self.assertEqual(ContactReplyResolution.objects.count(),1)

    def test_resolution_and_closure_keep_case_consistent(self):
        payload=self.prepare()
        results=self.race(lambda:services.resolve_contact_reply(request_id=uuid4(),**payload),
            lambda:services.close_case(request_id=uuid4(),actor=self.owner,case_id=payload['case_id'],expected_revision=payload['expected_revision'],outcome='followup_completed',note='Done'))
        self.assertEqual(sorted(result[0] for result in results),['Conflict','ok'],results)
        case=FollowUpActivity.objects.get(pk=payload['activity_id']).case
        self.assertEqual(case.activities.filter(status='planned').count(),1 if case.status=='open' else 0)
