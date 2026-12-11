from datetime import date
from uuid import uuid4
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient
from core_data.models import AttendanceVisit
from .models import FollowUpCase,FollowUpAuditEntry,StudioFollowUpWorkflow
from .test_services import WorkflowFixtures,work,CONTACT
from . import services


class ReasonUpdateTests(WorkflowFixtures,TestCase):
    def setUp(self):
        super().setUp();self.grant(self.owner,'can_update_followup_reason');self.grant(self.manager,'can_update_followup_reason');self.case=self.make_case();self.api=APIClient();self.api.force_authenticate(self.owner)
        old=self.purchase(option=self.member,day=date(2026,10,1),activation_date=date(2026,10,1),expiration_date=date(2026,10,31))
        self.opening={'schema_version':1,'origin_studio_id':self.a.pk,'source_membership_purchase_id':old.pk,
            'membership_expiration_date':'2026-10-31','latest_non_trial_purchase_id':old.pk,'latest_non_trial_purchase_date':'2026-10-01'}
        FollowUpCase.objects.filter(pk=self.case.pk).update(primary_reason='not_renewed_attending_unpaid',opening_month=date(2026,11,1),opening_snapshot=self.opening)
        self.case.refresh_from_db()

    def context(self,actor=None):
        self.api.force_authenticate(actor or self.owner)
        response=self.api.get(reverse('crm-contact-context',args=[self.case.pk]),{'studio':self.a.pk})
        self.assertEqual(response.status_code,200,response.data)
        return response.data

    def payload(self,actor=None,**patch):
        data=self.context(actor)
        return {'request_id':str(uuid4()),'expected_revision':data['case']['revision'],'target_reason':data['reason_update']['target_reason'],
            'source_version':data['reason_update']['source_version'],**patch}

    def post(self,payload,actor=None,studio=None):
        self.api.force_authenticate(actor or self.owner)
        return self.api.post(reverse('crm-reason-update',args=[self.case.pk])+f'?studio={studio or self.a.pk}',payload,format='json')

    def test_update_preserves_original_history_and_next_contact_and_clears_badge(self):
        context=self.context();self.assertTrue(context['reason_update']['eligible']);self.assertTrue(context['reason_update']['can_update'])
        self.assertEqual(context['reason_update']['target_reason'],'not_renewed_inactive')
        activities=list(self.case.activities.order_by('pk').values());opening=self.case.opening_snapshot.copy()
        result=self.post(self.payload());self.assertEqual(result.status_code,200,result.data)
        self.case.refresh_from_db();self.assertEqual(self.case.primary_reason,'not_renewed_attending_unpaid')
        self.assertEqual(self.case.working_reason,'not_renewed_inactive');self.assertEqual(self.case.opening_snapshot,opening)
        self.assertEqual(self.case.reason_updated_by,self.owner);self.assertEqual(self.case.status,'open')
        self.assertEqual(list(self.case.activities.order_by('pk').values()),activities)
        current=self.context();self.assertFalse(current['comparison']['changes']['classification_changed'])
        self.assertTrue(current['comparison']['changes']['opening_classification_changed'])
        self.assertEqual(current['comparison']['opening']['reason'],'not_renewed_attending_unpaid')
        self.assertFalse(current['reason_update']['eligible'])
        board=self.api.get(reverse('crm-board'),{'column':'upcoming'}).data
        self.assertFalse(board['results'][0]['status_change']['changed']);self.assertEqual(board['status_changed']['count'],0)
        self.assertEqual(board['results'][0]['followup_reason'],'not_renewed_inactive')
        self.assertEqual(self.api.get(reverse('crm-board'),{'column':'upcoming','reason':'not_renewed_inactive'}).data['count'],1)
        self.assertEqual(self.api.get(reverse('crm-board'),{'column':'upcoming','reason':'not_renewed_attending_unpaid'}).data['count'],0)
        event=self.case.audit_entries.get(event='reason_updated')
        self.assertEqual(event.before,{'reason':'not_renewed_attending_unpaid'});self.assertEqual(event.after['reason'],'not_renewed_inactive')
        history=self.api.get(reverse('crm-contact-history',args=[self.case.pk]),{'studio':self.a.pk,'kind':'events'}).data
        row=next(row for row in history['results'] if row['event']=='reason_updated')
        self.assertEqual(row['reason_change'],{'from':'not_renewed_attending_unpaid','to':'not_renewed_inactive'})

    def test_future_changes_are_compared_with_the_last_reviewed_reason(self):
        self.assertEqual(self.post(self.payload()).status_code,200)
        AttendanceVisit.objects.create(site=self.site,visit_studio=self.a,client=self.client,pricing_option=self.pack,
            visit_date=date(2026,11,20),revenue=0,natural_key='reason-unpaid',current_row_hash='reason-unpaid')
        board=self.api.get(reverse('crm-board'),{'column':'upcoming','status_changed':'1'}).data
        self.assertEqual(board['count'],1)
        self.assertEqual(board['results'][0]['status_change']['baseline_reason'],'not_renewed_inactive')
        self.assertEqual(board['results'][0]['status_change']['current_reason'],'not_renewed_attending_unpaid')
        self.assertEqual(self.post(self.payload()).status_code,200)
        self.case.refresh_from_db();self.assertEqual(self.case.primary_reason,'not_renewed_attending_unpaid')
        self.assertEqual(self.case.working_reason,'not_renewed_attending_unpaid')
        self.assertEqual(self.case.audit_entries.filter(event='reason_updated').count(),2)

    def test_new_qualifying_purchase_uses_purchase_review_instead(self):
        payload=self.payload()
        self.purchase(option=self.member,day=date(2026,11,1),activation_date=date(2026,11,1),expiration_date=date(2026,12,31))
        context=self.context();self.assertFalse(context['reason_update']['eligible'])
        self.assertEqual(context['resolution']['state'],'supported')
        self.assertEqual(self.post(payload).status_code,409)
        self.case.refresh_from_db();self.assertEqual(self.case.working_reason,'')

    def test_read_only_cannot_update_and_dedicated_manager_can_with_note(self):
        payload=self.payload()
        self.assertFalse(self.context(self.viewer)['reason_update']['can_update'])
        self.assertEqual(self.post(payload,self.viewer).status_code,403)
        self.assertTrue(self.context(self.manager)['reason_update']['requires_note'])
        self.assertEqual(self.post(self.payload(self.manager),self.manager).status_code,400)
        result=self.post(self.payload(self.manager,note='Reviewed while covering this case'),self.manager)
        self.assertEqual(result.status_code,200,result.data)

    def test_shared_contact_staff_can_update_without_assignment_permission(self):
        StudioFollowUpWorkflow.objects.create(studio=self.a,shared_mode=True)
        staff=self.user('shared-reason-staff',CONTACT+['can_update_followup_reason'],[self.a])
        preview=self.context(staff)['reason_update'];self.assertTrue(preview['can_update']);self.assertFalse(preview['requires_note'])
        result=self.post(self.payload(staff),staff);self.assertEqual(result.status_code,200,result.data)

    def test_retry_and_recovery_are_actor_scoped_and_do_not_duplicate_history(self):
        payload=self.payload();self.assertEqual(self.post(payload).status_code,200)
        again=self.post(payload);self.assertEqual(again.status_code,200,again.data);self.assertTrue(again.data['replayed'])
        self.assertEqual(self.case.audit_entries.filter(event='reason_updated').count(),1)
        url=reverse('crm-reason-update-request',args=[self.case.pk,payload['request_id']])
        self.assertEqual(self.api.get(url).status_code,200)
        self.api.force_authenticate(self.manager);self.assertEqual(self.api.get(url).status_code,202)

    def test_contact_and_scheduling_do_not_grant_reason_updates(self):
        payload=self.payload()
        self.revoke(self.owner,'can_update_followup_reason')
        self.revoke(self.manager,'can_update_followup_reason')
        for actor in [self.owner,self.manager]:
            self.assertFalse(self.context(actor)['reason_update']['can_update'])
            self.assertEqual(self.post(payload,actor).status_code,403)

    def test_dedicated_permission_does_not_require_contact_or_scheduling(self):
        self.revoke(self.owner,'can_contact_clients')
        self.assertTrue(self.context()['reason_update']['can_update'])
        result=self.post(self.payload());self.assertEqual(result.status_code,200,result.data)

    def test_group_grant_and_revocation_protect_replay_and_receipt(self):
        from django.contrib.auth.models import Group
        from core_data.models import GroupAccessProfile
        self.revoke(self.owner,'can_update_followup_reason')
        group=Group.objects.create(name='Reason reviewers')
        grant=GroupAccessProfile.objects.create(group=group,can_update_followup_reason=True)
        self.owner.groups.add(group)
        payload=self.payload();result=self.post(payload);self.assertEqual(result.status_code,200,result.data)
        grant.can_update_followup_reason=False;grant.save()
        self.assertFalse(self.context()['reason_update']['can_update'])
        self.assertEqual(self.post(payload).status_code,403)
        url=reverse('crm-reason-update-request',args=[self.case.pk,payload['request_id']])
        self.assertEqual(self.api.get(url).status_code,403)
        from rest_framework.exceptions import PermissionDenied
        service_payload={key:value for key,value in payload.items() if key!='request_id'}
        with self.assertRaises(PermissionDenied):
            services.update_followup_reason(actor=self.owner,case_id=self.case.pk,request_id=payload['request_id'],**service_payload)
        self.assertEqual(self.case.audit_entries.filter(event='reason_updated').count(),1)

    def test_other_case_update_uses_dedicated_permission_and_explanation(self):
        self.revoke(self.manager,'can_manage_other_case_activities')
        self.assertEqual(self.post(self.payload(self.manager),self.manager).status_code,400)
        result=self.post(self.payload(self.manager,note='Covering a colleague'),self.manager)
        self.assertEqual(result.status_code,200,result.data)

    def test_stale_revision_source_and_wrong_target_are_rejected(self):
        payload=self.payload()
        self.assertEqual(self.post({**payload,'target_reason':'other'}).status_code,409)
        self.assertEqual(self.post({**payload,'source_version':'0'*64}).status_code,409)
        work.schedule_contact(actor=self.owner,case_id=self.case.pk,contact_date='2026-11-26')
        self.assertEqual(self.post(payload).status_code,409)
        self.assertEqual(self.case.audit_entries.filter(event='reason_updated').count(),0)

    def test_closed_restricted_and_transferred_cases_do_not_offer_update(self):
        payload=self.payload()
        work.close_case(actor=self.owner,case_id=self.case.pk,outcome='followup_completed',note='Done')
        self.assertFalse(self.context()['reason_update']['eligible']);self.assertEqual(self.post(payload).status_code,409)

    def test_scope_and_revoked_management_permission_are_checked(self):
        payload=self.payload();self.assertIn(self.post(payload,studio=self.b.pk).status_code,[403,404])
        self.revoke(self.owner,'can_update_followup_reason')
        self.assertEqual(self.post(payload).status_code,403)


from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import skipUnless
from django.db import connection,connections,close_old_connections,transaction
from django.test import TransactionTestCase
from rest_framework.exceptions import APIException


@skipUnless(connection.vendor=='postgresql','Requires the disposable PostgreSQL test database.')
class ReasonUpdateRaces(WorkflowFixtures,TransactionTestCase):
    def race(self,*calls):
        gate=Barrier(len(calls))
        def run(call):
            close_old_connections()
            try:
                gate.wait(timeout=10);result=call()
                return ('ok',getattr(result,'_crm_replayed',False))
            except APIException as error:return (type(error).__name__,error.status_code)
            finally:connections['default'].close()
        with ThreadPoolExecutor(max_workers=len(calls)) as pool:
            jobs=[pool.submit(run,call) for call in calls]
            return [job.result(timeout=30) for job in jobs]

    def prepare(self):
        self.grant(self.owner,'can_update_followup_reason')
        case=self.make_case();StudioFollowUpWorkflow.objects.create(studio=self.a,shared_mode=True)
        # A pack client can become abandoned without any later activity.
        self.purchase(day=date(2026, 9, 1))
        FollowUpCase.objects.filter(pk=case.pk).update(primary_reason='new_non_member')
        case.refresh_from_db()
        api=APIClient();api.force_authenticate(self.owner)
        context=api.get(reverse('crm-contact-context',args=[case.pk]),{'studio':self.a.pk}).data
        self.assertTrue(context['reason_update']['eligible'])
        return case,dict(actor=self.owner,case_id=case.pk,expected_revision=case.revision,
            target_reason=context['reason_update']['target_reason'],source_version=context['reason_update']['source_version'])

    def test_two_staff_cannot_overwrite_the_review_baseline(self):
        case,payload=self.prepare();colleague=self.user('reason-race-contact',CONTACT+['can_update_followup_reason'],[self.a])
        results=self.race(lambda:services.update_followup_reason(request_id=uuid4(),**payload),
            lambda:services.update_followup_reason(request_id=uuid4(),**{**payload,'actor':colleague}))
        self.assertEqual(sorted(r[0] for r in results),['Conflict','ok'],results)
        self.assertEqual(case.audit_entries.filter(event='reason_updated').count(),1)
        case.refresh_from_db();self.assertEqual(case.primary_reason,'new_non_member');self.assertEqual(case.working_reason,'abandoned_non_member')

    def test_identical_reason_requests_replay_one_audit_entry(self):
        case,payload=self.prepare();key=uuid4()
        results=self.race(lambda:services.update_followup_reason(request_id=key,**payload),lambda:services.update_followup_reason(request_id=key,**payload))
        self.assertEqual(sorted(results),[('ok',False),('ok',True)],results)
        self.assertEqual(case.audit_entries.filter(event='reason_updated').count(),1)

    def test_reason_update_and_contact_save_preserve_plan_and_history(self):
        case,payload=self.prepare()
        results=self.race(lambda:services.update_followup_reason(request_id=uuid4(),**payload),
            lambda:services.record_contact(request_id=uuid4(),actor=self.owner,case_id=case.pk,expected_revision=case.revision,
                channel='call',direction='outbound',outcome='contacted',next_step='schedule',contact_date='2026-11-28'))
        self.assertEqual(sorted(r[0] for r in results),['Conflict','ok'],results)
        case.refresh_from_db();self.assertEqual(case.status,'open');self.assertEqual(case.activities.filter(status='planned').count(),1)
        self.assertEqual(case.primary_reason,'new_non_member')

    def test_concurrent_purchase_never_resolves_case_or_loses_the_original_reason(self):
        case,payload=self.prepare()
        @transaction.atomic
        def purchase():return self.purchase(option=self.member,day=date(2026,11,1),activation_date=date(2026,11,1),expiration_date=date(2026,12,31))
        results=self.race(lambda:services.update_followup_reason(request_id=uuid4(),**payload),purchase)
        self.assertEqual(results[1][0],'ok',results)
        self.assertIn(results[0][0],['ok','Conflict','ValidationError'],results)
        case.refresh_from_db();self.assertEqual(case.primary_reason,'new_non_member');self.assertEqual(case.status,'open')
        self.assertEqual(case.activities.filter(status='planned').count(),1)
        self.assertEqual(case.working_reason,'abandoned_non_member' if results[0][0]=='ok' else '')
        api=APIClient();api.force_authenticate(self.owner)
        context=api.get(reverse('crm-contact-context',args=[case.pk]),{'studio':self.a.pk}).data
        self.assertTrue(context['comparison']['changes']['classification_changed'])
        self.assertFalse(context['reason_update']['eligible'])
