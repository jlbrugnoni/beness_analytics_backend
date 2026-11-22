from uuid import uuid4
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient
from core_data.models import UserAccessProfile
from . import services
from .models import FollowUpCase,FollowUpActivity,FollowUpAuditEntry,WorkflowReceipt
from .test_services import WorkflowFixtures


class ContactApiTests(WorkflowFixtures,TestCase):
    def setUp(self):
        super().setUp();self.case=self.make_case();self.api=APIClient()

    def context(self,actor=None,**params):
        self.api.force_authenticate(actor or self.owner)
        return self.api.get(reverse('crm-contact-context',args=[self.case.pk]),params)

    def payload(self,**changes):
        return {'request_id':str(uuid4()),'expected_revision':self.case.revision,'channel':'call','direction':'outbound',
            'outcome':'no_answer','next_step':'schedule','activity_id':self.case.activities.get(status='planned').pk,
            'occurred_at':'2026-11-21T11:00:00Z','notes':'Called, no response','contact_date':'2026-11-25',**changes}

    def post(self,payload,actor=None,**params):
        self.api.force_authenticate(actor or self.owner)
        url=reverse('crm-contact-record',args=[self.case.pk])+'?'+'&'.join(f'{k}={v}' for k,v in params.items())
        return self.api.post(url,payload,format='json')

    def history(self,actor=None,**params):
        self.api.force_authenticate(actor or self.owner)
        return self.api.get(reverse('crm-contact-history',args=[self.case.pk]),params)

    def test_context_is_explicit_money_masked_and_permissions_separate(self):
        self.purchase();response=self.context();self.assertEqual(response.status_code,200,response.data)
        self.assertTrue(response.data['permissions']['can_record']);self.assertTrue(response.data['permissions']['can_schedule'])
        self.assertEqual(len(response.data['current']['attendance']),1);self.assertIsNone(response.data['current']['purchases'][0]['amount'])
        self.assertFalse(self.context(self.viewer).data['permissions']['can_record'])
        self.assertFalse(self.context(self.manager).data['can_view_history']);self.assertIsNone(self.context(self.manager).data['opening_note'])
        self.assertEqual(response['Cache-Control'],'private, no-store')

    def test_no_answer_completes_attempt_and_schedules_atomically_and_retries_once(self):
        payload=self.payload();response=self.post(payload);self.assertEqual(response.status_code,200,response.data)
        self.assertEqual(self.case.activities.filter(status='completed').count(),1);self.assertEqual(self.case.activities.filter(status='planned').count(),1)
        self.assertEqual(self.case.activities.get(status='planned').scheduled_date.isoformat(),'2026-11-25')
        retry=self.post(payload);self.assertEqual(retry.status_code,200,retry.data);self.assertTrue(retry.data['replayed'])
        self.assertEqual(self.case.activities.filter(status='completed').count(),1)
        history=self.history();self.assertEqual(history.data['results'][0]['actor']['id'],self.owner.pk)
        self.assertEqual(history.data['results'][0]['outcome'],'no_answer');self.assertEqual(history.data['results'][0]['notes'],'Called, no response')

    def test_unscheduled_incoming_contact_does_not_complete_the_planned_outbound_attempt(self):
        response=self.post(self.payload(direction='inbound',activity_id=None,outcome='contacted'))
        self.assertEqual(response.status_code,200,response.data)
        complete=self.case.activities.get(status='completed');self.assertIsNone(complete.scheduled_date)
        self.assertEqual(self.case.activities.filter(status='planned').count(),1)
        self.assertEqual(self.case.activities.get(status='planned').scheduled_date.isoformat(),'2026-11-25')

    def test_coverage_can_record_without_permission_to_change_next_work(self):
        context=self.context(self.cover).data;self.assertTrue(context['permissions']['can_record']);self.assertFalse(context['permissions']['can_schedule'])
        response=self.post(self.payload(direction='inbound',activity_id=None,next_step='preserve'),self.cover)
        self.assertEqual(response.status_code,200,response.data);self.assertEqual(self.case.activities.get(status='planned').scheduled_date.isoformat(),'2026-11-22')
        self.case.refresh_from_db();self.assertEqual(self.post(self.payload(activity_id=None),self.cover).status_code,403)

    def test_view_others_does_not_grant_recording(self):
        self.assertFalse(self.context(self.viewer).data['permissions']['can_record'])
        self.assertEqual(self.post(self.payload(),self.viewer).status_code,403)
        self.revoke(self.cover,'can_record_other_case_interactions');self.assertEqual(self.post(self.payload(),self.cover).status_code,403)

    def test_already_bought_requires_review_not_another_outbound_plan(self):
        response=self.post(self.payload(outcome='already_bought'));self.assertEqual(response.status_code,400)
        response=self.post(self.payload(outcome='already_bought',next_step='await_confirmation',review_date='2026-11-24',purchase_note='Client reports a purchase'))
        self.assertEqual(response.status_code,200,response.data);self.case.refresh_from_db();self.assertEqual(self.case.status,'awaiting_confirmation')
        self.assertFalse(self.case.activities.filter(status='planned').exists())

    def test_optout_records_attempt_and_persistent_flag_and_never_schedules_contact(self):
        response=self.post(self.payload(outcome='do_not_contact',next_step='restrict',notes='Client asks us to stop'))
        self.assertEqual(response.status_code,200,response.data);self.case.refresh_from_db();self.assertEqual(self.case.status,'restricted_review')
        self.assertTrue(self.context().data['case']['restriction_active']);self.assertFalse(self.case.activities.filter(status='planned').exists())

    def test_paused_incoming_preserves_review_but_outgoing_is_blocked(self):
        case=services.report_purchase(request_id=uuid4(),actor=self.owner,case_id=self.case.pk,expected_revision=self.case.revision,review_date='2026-11-26',note='Reported')
        self.case=case
        payload={'request_id':str(uuid4()),'expected_revision':case.revision,'channel':'call','direction':'inbound','outcome':'contacted','next_step':'preserve','activity_id':None,'occurred_at':'2026-11-21T11:00:00Z'}
        response=self.post(payload);self.assertEqual(response.status_code,200,response.data)
        self.case.refresh_from_db();self.assertEqual(self.case.review_date.isoformat(),'2026-11-26')
        self.assertEqual(self.post({**payload,'request_id':str(uuid4()),'expected_revision':self.case.revision,'direction':'outbound'}).status_code,400)

    def test_invalid_next_action_rolls_back_actual_attempt_and_receipt(self):
        before=self.counts();response=self.post(self.payload(contact_date='bad'));self.assertEqual(response.status_code,400)
        self.assertEqual(self.counts(),before)
        self.assertEqual(self.post(self.payload(outcome='other',notes='')).status_code,400)
        self.assertEqual(self.counts(),before)

    def test_future_naive_and_forged_actor_rejected(self):
        for changes in [{'occurred_at':'2026-11-21T13:00:00Z'},{'occurred_at':'2026-11-21T11:00:00'},{'actor_id':self.cover.pk},{'next_step':'close'}]:
            self.assertEqual(self.post(self.payload(**changes)).status_code,400,changes)
        self.assertFalse(self.case.activities.filter(status='completed').exists())

    def test_stale_revision_and_revoked_scope_do_not_write(self):
        payload=self.payload();services.assign_case(request_id=uuid4(),actor=self.manager,case_id=self.case.pk,expected_revision=self.case.revision,assigned_to_id=self.owner.pk)
        self.assertEqual(self.post(payload).status_code,409)
        self.assertEqual(self.context(studio=self.b.pk).status_code,404)
        UserAccessProfile.objects.get(user=self.owner).allowed_studios.clear()
        self.assertEqual(self.post(payload).status_code,404)

    def test_history_permission_is_separate_and_notes_are_studio_scoped(self):
        self.post(self.payload());self.assertEqual(self.history(self.manager).status_code,403)
        self.assertEqual(self.history(studio=self.b.pk).status_code,404)
        self.grant(self.manager,'can_view_client_interactions')
        self.case.refresh_from_db()
        services.transfer_case(request_id=uuid4(),actor=self.manager,case_id=self.case.pk,expected_revision=self.case.revision,studio_id=self.b.pk,assigned_to_id=None,note='Private origin transfer')
        response=self.history(self.manager,studio=self.b.pk);self.assertEqual(response.status_code,200);self.assertEqual(response.data['count'],0)
        self.assertEqual(self.history(self.manager).data['count'],1)
        events=self.history(self.manager,studio=self.b.pk,kind='events');self.assertIn('Private origin transfer',str(events.data));self.assertNotIn('Called, no response',str(events.data))

    def test_receipt_is_actor_specific_and_changed_payload_cannot_replay(self):
        payload=self.payload();self.post(payload)
        self.assertEqual(self.post({**payload,'notes':'Different'}).status_code,409)
        url=reverse('crm-contact-request',args=[self.case.pk,payload['request_id']]);self.assertEqual(self.api.get(url).data['state'],'recorded')
        self.api.force_authenticate(self.cover);self.assertEqual(self.api.get(url).status_code,202)
        self.revoke(self.owner,'can_contact_clients');self.api.force_authenticate(self.owner);self.assertEqual(self.api.get(url).status_code,403)

    def test_admin_history_is_whitelisted_and_read_only(self):
        FollowUpAuditEntry.objects.create(case=self.case,studio=self.a,actor=self.manager,event='assigned',after={'secret':'HIDDEN RAW PAYLOAD'})
        response=self.history(kind='events');self.assertEqual(response.status_code,200);self.assertNotIn('HIDDEN RAW PAYLOAD',str(response.data))
        self.assertNotIn('after',str(response.data));self.assertEqual(self.history(kind='bad').status_code,400);self.assertEqual(self.history(page='bad').status_code,400)
        self.assertEqual(self.api.post(reverse('crm-contact-history',args=[self.case.pk]),{}).status_code,405)

    def test_client_history_survives_a_new_case_and_pages_admin_changes(self):
        self.post(self.payload());self.case.refresh_from_db()
        services.close_case(request_id=uuid4(),actor=self.manager,case_id=self.case.pk,expected_revision=self.case.revision,outcome='followup_completed',note='Finished previous case')
        self.case=self.make_case()
        response=self.history();self.assertEqual(response.data['count'],1);self.assertEqual(response.data['results'][0]['outcome'],'no_answer')
        for index in range(21):FollowUpAuditEntry.objects.create(case=self.case,studio=self.a,actor=self.manager,event='assigned',note=f'Change {index}')
        first=self.history(kind='events');second=self.history(kind='events',page='2')
        self.assertEqual(len(first.data['results']),20);self.assertTrue(first.data['has_next']);self.assertGreater(len(second.data['results']),0)

    def test_contact_and_profile_attendance_show_no_shows_and_late_cancellations(self):
        from datetime import date
        from core_data.models import AttendanceVisit
        for index,flags in enumerate([{'no_show':True},{'late_cancel':True}]):
            AttendanceVisit.objects.create(site=self.site,visit_studio=self.a,client=self.client,pricing_option=self.pack,
                visit_date=date(2026,11,18+index),visit_time_raw='10:00',natural_key=f'contact-missed-{index}',
                current_row_hash=f'contact-missed-{index}',**flags)
        self.api.force_authenticate(self.owner)
        response=self.api.get(reverse('crm-contact-context',args=[self.case.pk]),{'studio':self.a.pk})
        self.assertEqual(response.status_code,200,response.data)
        self.assertEqual([row['outcome'] for row in response.data['current']['attendance'][:2]],['late_cancel','no_show'])
        response=self.api.get(reverse('analytics-client-history',args=[self.client.pk]),{'type':'attendance','studio':self.a.pk})
        self.assertEqual(response.status_code,200,response.data)
        self.assertEqual([row['outcome'] for row in response.data['results'][:2]],['late_cancel','no_show'])
