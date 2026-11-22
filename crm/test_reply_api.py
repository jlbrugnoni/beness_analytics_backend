from uuid import uuid4
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient
from .test_services import WorkflowFixtures,work,CONTACT
from .models import ContactReplyResolution,FollowUpActivity,StudioFollowUpWorkflow


class ReplyApiTests(WorkflowFixtures,TestCase):
    def setUp(self):
        super().setUp();self.api=APIClient();self.case=self.make_case()
        StudioFollowUpWorkflow.objects.create(studio=self.a,shared_mode=True)
        self.staff=self.user('reply-api-staff',CONTACT,[self.a])
        self.api.force_authenticate(self.staff)

    def send(self,channel='whatsapp',note='Message sent'):
        self.case.refresh_from_db()
        payload={'request_id':str(uuid4()),'expected_revision':self.case.revision,'channel':channel,
            'direction':'outbound','outcome':'awaiting_reply','next_step':'preserve',
            'occurred_at':'2026-11-21T11:00:00Z','notes':note}
        response=self.api.post(reverse('crm-contact-record',args=[self.case.pk]),payload,format='json')
        self.assertEqual(response.status_code,200,response.data)
        return self.case.activities.filter(outcome='awaiting_reply').latest('pk')

    def payload(self,activity,**extra):
        self.case.refresh_from_db()
        return {'request_id':str(uuid4()),'activity_id':activity.pk,'expected_revision':self.case.revision,
            'outcome':'interested','response_notes':'Wants to renew',**extra}

    def submit(self,payload,**filters):
        url=reverse('crm-contact-reply',args=[self.case.pk])
        if filters:
            from urllib.parse import urlencode
            url+='?'+urlencode(filters)
        return self.api.post(url,payload,format='json')

    def context(self,**filters):
        return self.api.get(reverse('crm-contact-context',args=[self.case.pk]),filters)

    def board(self):
        return self.api.get(reverse('crm-board'),{'column':'upcoming','studio':self.a.pk})

    def test_send_without_date_badge_context_response_and_history(self):
        plan=self.case.activities.get(status='planned');activity=self.send()
        board=self.board();self.assertEqual(board.status_code,200,board.data)
        pending=board.data['results'][0]['pending_reply']
        self.assertEqual(pending['count'],1);self.assertEqual(pending['latest']['actor']['id'],self.staff.pk)
        self.assertEqual(pending['latest']['channel'],'whatsapp');self.assertNotIn('notes',pending['latest'])
        context=self.context();self.assertTrue(context.data['permissions']['can_resolve_reply'])
        self.assertEqual(context.data['pending_replies'][0]['notes'],'Message sent')
        self.assertTrue(context.data['pending_replies'][0]['can_resolve'])
        self.assertEqual(self.case.activities.get(status='planned').pk,plan.pk)
        response=self.submit(self.payload(activity))
        self.assertEqual(response.status_code,200,response.data);self.assertEqual(response.data['state'],'reply_completed')
        self.assertIn('no-store',response['Cache-Control'])
        self.assertIsNone(self.board().data['results'][0]['pending_reply'])
        self.assertEqual(self.context().data['pending_replies'],[])
        history=self.api.get(reverse('crm-contact-history',args=[self.case.pk]),{'kind':'contacts'})
        self.assertEqual(history.data['results'][0]['response']['outcome'],'interested')
        self.assertEqual(history.data['results'][0]['notes'],'Message sent')

    def test_two_pending_messages_resolve_independently(self):
        first=self.send();second=self.send('email','Different message')
        pending=self.board().data['results'][0]['pending_reply']
        self.assertEqual(pending['count'],2);self.assertEqual(pending['latest']['id'],second.pk)
        self.assertEqual(self.submit(self.payload(second,outcome='no_answer')).status_code,200)
        pending=self.board().data['results'][0]['pending_reply']
        self.assertEqual(pending['count'],1);self.assertEqual(pending['latest']['id'],first.pk)

    def test_idempotent_post_and_actor_scoped_recovery(self):
        activity=self.send();payload=self.payload(activity)
        self.assertEqual(self.submit(payload).status_code,200)
        replay=self.submit(payload);self.assertEqual(replay.status_code,200,replay.data);self.assertTrue(replay.data['replayed'])
        url=reverse('crm-contact-reply-request',args=[self.case.pk,payload['request_id']])
        recovery=self.api.get(url);self.assertEqual(recovery.status_code,200,recovery.data)
        self.assertEqual(recovery.data['state'],'reply_completed')
        self.assertEqual(ContactReplyResolution.objects.count(),1)
        self.api.force_authenticate(self.owner);self.assertEqual(self.api.get(url).status_code,202)
        self.api.force_authenticate(self.staff)
        self.assertEqual(self.submit({**payload,'response_notes':'Changed'}).status_code,409)

    def test_read_only_and_no_history_do_not_get_contact_details_or_complete(self):
        activity=self.send();payload=self.payload(activity)
        self.api.force_authenticate(self.viewer)
        self.assertEqual(self.board().data['results'][0]['pending_reply'],None)
        self.assertEqual(self.context().data['pending_replies'],[])
        self.assertFalse(self.context().data['permissions']['can_resolve_reply'])
        self.assertEqual(self.submit(payload).status_code,403)
        self.grant(self.viewer,'can_view_client_interactions')
        self.assertEqual(len(self.context().data['pending_replies']),1)
        self.assertFalse(self.context().data['pending_replies'][0]['can_resolve'])
        self.assertEqual(self.submit(payload).status_code,403)

    def test_studio_scope_applies_to_read_post_and_recovery(self):
        activity=self.send();payload=self.payload(activity)
        self.assertEqual(self.submit(payload,studio=self.b.pk).status_code,404)
        self.assertEqual(ContactReplyResolution.objects.count(),0)
        work.transfer_case(actor=self.manager,case_id=self.case.pk,studio_id=self.b.pk,assigned_to_id=None,note='Moved')
        staff_b=self.user('reply-api-b',CONTACT,[self.b]);self.api.force_authenticate(staff_b)
        self.assertEqual(self.context(studio=self.b.pk).data['pending_replies'],[])
        response=self.submit(self.payload(activity),studio=self.b.pk)
        self.assertEqual(response.status_code,404,response.data)

    def test_revoked_permissions_and_stale_revision_block_completion(self):
        activity=self.send();payload=self.payload(activity)
        self.send('sms')
        self.assertEqual(self.submit(payload).status_code,409)
        self.revoke(self.staff,'can_contact_clients')
        self.assertEqual(self.submit(self.payload(activity)).status_code,403)
        self.assertEqual(ContactReplyResolution.objects.count(),0)

    def test_wrong_activity_and_extra_fields_are_rejected(self):
        activity=self.send();payload=self.payload(activity)
        self.assertEqual(self.submit({**payload,'activity_id':999999}).status_code,404)
        self.assertEqual(self.submit({**payload,'completed_by':self.owner.pk}).status_code,400)
        self.assertEqual(self.submit({**payload,'outcome':'awaiting_reply'}).status_code,400)
        self.assertEqual(ContactReplyResolution.objects.count(),0)

    def test_assignment_mode_still_needs_colleague_permission_and_explanation(self):
        activity=self.send();StudioFollowUpWorkflow.objects.filter(studio=self.a).update(shared_mode=False)
        self.grant(self.staff,'can_view_other_cases')
        payload=self.payload(activity)
        self.assertEqual(self.submit(payload).status_code,403)
        self.grant(self.staff,'can_record_other_case_interactions')
        self.assertEqual(self.submit(payload).status_code,400)
        self.assertEqual(self.submit({**payload,'change_note':'Shift handover'}).status_code,200)

    def test_closed_case_response_does_not_reopen_case(self):
        activity=self.send()
        work.close_case(actor=self.owner,case_id=self.case.pk,outcome='followup_completed',note='Done')
        context=self.context().data
        self.assertFalse(context['permissions']['can_record']);self.assertTrue(context['permissions']['can_resolve_reply'])
        response=self.submit(self.payload(activity,outcome='no_answer'))
        self.assertEqual(response.status_code,200,response.data)
        self.case.refresh_from_db();self.assertEqual(self.case.status,'closed')

    def test_response_can_reschedule_the_existing_plan_with_optional_time(self):
        from datetime import date,time
        activity=self.send();plan=self.case.activities.get(status='planned')
        payload=self.payload(activity,next_step='schedule',contact_date='2026-11-27',contact_time='14:30')
        response=self.submit(payload);self.assertEqual(response.status_code,200,response.data)
        plan.refresh_from_db();self.assertEqual(plan.scheduled_date,date(2026,11,27));self.assertEqual(plan.scheduled_time,time(14,30))
        self.assertEqual(self.case.activities.filter(status='planned').count(),1)
        self.assertEqual(self.case.audit_entries.filter(event='rescheduled',activity=plan).count(),1)
        self.assertEqual(self.submit(payload).status_code,200)
        self.assertEqual(self.case.audit_entries.filter(event='rescheduled',activity=plan).count(),1)
        self.assertEqual(ContactReplyResolution.objects.count(),1)
        self.assertEqual(self.context().data['case']['next_contact'],{'date':'2026-11-27','time':'14:30'})

    def test_default_response_preserves_both_existing_date_and_time(self):
        activity=self.send()
        work.schedule_contact(actor=self.staff,case_id=self.case.pk,contact_date='2026-11-26',contact_time='10:15')
        plan=self.case.activities.get(status='planned');before=(plan.pk,plan.scheduled_date,plan.scheduled_time)
        response=self.submit(self.payload(activity));self.assertEqual(response.status_code,200,response.data)
        plan=self.case.activities.get(status='planned')
        self.assertEqual((plan.pk,plan.scheduled_date,plan.scheduled_time),before)

    def test_schedule_without_date_or_invalid_time_does_not_complete_message(self):
        activity=self.send();plan=self.case.activities.get(status='planned');before=(plan.scheduled_date,plan.scheduled_time)
        for fields in [{'contact_date':None},{'contact_date':'2026-02-31'},{'contact_date':'2026-11-26','contact_time':'25:00'}]:
            response=self.submit(self.payload(activity,next_step='schedule',**fields))
            self.assertEqual(response.status_code,400,response.data)
        self.assertEqual(ContactReplyResolution.objects.count(),0)
        plan.refresh_from_db();self.assertEqual((plan.scheduled_date,plan.scheduled_time),before)

    def test_coverage_without_schedule_permission_can_complete_but_cannot_reschedule(self):
        activity=self.send();StudioFollowUpWorkflow.objects.filter(studio=self.a).update(shared_mode=False)
        self.grant(self.staff,'can_view_other_cases','can_record_other_case_interactions')
        context=self.context().data;self.assertTrue(context['permissions']['can_resolve_reply']);self.assertFalse(context['permissions']['can_schedule'])
        payload=self.payload(activity,next_step='schedule',contact_date='2026-11-27',change_note='Covering colleague')
        response=self.submit(payload);self.assertEqual(response.status_code,403,response.data)
        self.assertEqual(ContactReplyResolution.objects.count(),0)
        self.assertEqual(self.submit(self.payload(activity,change_note='Covering colleague')).status_code,200)

    def test_schedule_permission_revocation_blocks_post_replay(self):
        activity=self.send();StudioFollowUpWorkflow.objects.filter(studio=self.a).update(shared_mode=False)
        self.grant(self.staff,'can_view_other_cases','can_record_other_case_interactions','can_manage_other_case_activities')
        payload=self.payload(activity,next_step='schedule',contact_date='2026-11-27',change_note='Covering colleague')
        self.assertEqual(self.submit(payload).status_code,200)
        self.revoke(self.staff,'can_manage_other_case_activities')
        self.assertEqual(self.submit(payload).status_code,403)
        self.assertEqual(ContactReplyResolution.objects.count(),1)

    def test_paused_or_closed_cases_cannot_be_rescheduled_through_a_response(self):
        activity=self.send()
        work.report_purchase(actor=self.owner,case_id=self.case.pk,review_date='2026-11-25',note='Reported purchase')
        response=self.submit(self.payload(activity,next_step='schedule',contact_date='2026-11-27'))
        self.assertEqual(response.status_code,400,response.data)
        self.assertEqual(ContactReplyResolution.objects.count(),0)
        self.case.refresh_from_db();self.assertEqual(self.case.status,'awaiting_confirmation')
        work.close_case(actor=self.owner,case_id=self.case.pk,outcome='followup_completed',note='End follow-up')
        response=self.submit(self.payload(activity,next_step='schedule',contact_date='2026-11-27'))
        self.assertEqual(response.status_code,400,response.data)
        self.assertEqual(ContactReplyResolution.objects.count(),0)

    def test_pre_scheduling_reply_receipts_remain_replayable(self):
        import hashlib,json
        from .models import WorkflowReceipt
        from django.utils import timezone
        activity=self.send();payload=self.payload(activity)
        # Reproduce the exact pre-scheduling default-bound payload fingerprint.
        self.case.refresh_from_db()
        old=dict(actor=self.staff.pk,case_id=self.case.pk,activity_id=activity.pk,outcome=payload['outcome'],
            response_notes=payload['response_notes'],change_note='',next_step='preserve',review_date=None,purchase_note='',expected_revision=self.case.revision)
        fingerprint=hashlib.sha256(json.dumps(old,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        WorkflowReceipt.objects.create(actor=self.staff,request_id=payload['request_id'],action='resolve_contact_reply',fingerprint=fingerprint,
            case=self.case,applied_revision=self.case.revision,completed_at=timezone.now())
        replay=self.submit(payload);self.assertEqual(replay.status_code,200,replay.data);self.assertTrue(replay.data['replayed'])
