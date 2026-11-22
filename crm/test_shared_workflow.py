from uuid import uuid4
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient
from rest_framework.exceptions import NotFound,PermissionDenied,ValidationError
from core_data.models import Studio,UserAccessProfile
from .test_services import WorkflowFixtures,work,CONTACT,READ
from .models import StudioFollowUpWorkflow,StudioFollowUpWorkflowAudit,FollowUpCase,FollowUpAuditEntry,FollowUpActivity
from .workflow import change_workflow
from . import services


class SharedWorkflowTests(WorkflowFixtures,TestCase):
    def setUp(self):
        super().setUp();self.api=APIClient()
        self.staff=self.user('shared-staff',CONTACT,[self.a])
        self.settings=self.user('workflow-manager',['can_manage_followup_settings'],[self.a])

    def enable(self):
        return StudioFollowUpWorkflow.objects.create(studio=self.a,shared_mode=True)

    def request(self,name,actor=None,args=(),data=None):
        self.api.force_authenticate(actor or self.staff)
        return self.api.get(reverse(name,args=args),data or {})

    def test_shared_staff_records_another_owner_without_coverage_permission_or_note(self):
        case=self.make_case();self.enable()
        response=self.request('crm-contact-context',args=[case.pk])
        self.assertEqual(response.status_code,200,response.data)
        self.assertTrue(response.data['case']['shared_mode']);self.assertIsNone(response.data['case']['assigned_to'])
        self.assertTrue(response.data['permissions']['can_record']);self.assertTrue(response.data['permissions']['can_schedule'])
        self.assertFalse(response.data['permissions']['requires_change_note'])
        saved=work.record_contact(actor=self.staff,case_id=case.pk,channel='call',direction='outbound',outcome='contacted',next_step='schedule',contact_date='2026-11-25')
        self.assertEqual(saved.assigned_to_id,self.owner.pk)
        contact=FollowUpActivity.objects.get(case=case,status='completed');self.assertEqual(contact.performed_by_id,self.staff.pk)
        self.assertEqual(FollowUpActivity.objects.get(case=case,status='planned').assigned_to_id,self.owner.pk)

    def test_shared_visibility_board_completed_and_unassigned_creation(self):
        self.enable()
        case=work.create_case(actor=self.manager,client_id=self.client.pk,studio_id=self.a.pk,opening_month='2026-10-01',contact_date='2026-11-21')
        board=self.request('crm-board',data={'studio':self.a.pk});self.assertEqual(board.status_code,200)
        self.assertEqual(board.data['ownership_options'],['shared']);self.assertEqual(board.data['active_total'],1)
        self.assertEqual(board.data['filters']['ownership'],'shared')
        self.assertEqual(self.request('crm-assignment-context',args=[case.pk]).data['can_claim'],False)
        with self.assertRaises(ValidationError):work.assign_case(actor=self.manager,case_id=case.pk,assigned_to_id=self.owner.pk)
        self.grant(self.staff,'can_claim_followup_cases')
        with self.assertRaises(ValidationError):work.claim_case(actor=self.staff,case_id=case.pk)
        with self.assertRaises(PermissionDenied):work.close_case(actor=self.staff,case_id=case.pk,outcome='followup_completed',note='Done')
        self.grant(self.staff,'can_close_own_followup_cases')
        work.close_case(actor=self.staff,case_id=case.pk,outcome='followup_completed',note='Shared studio task completed')
        closed=self.request('crm-completed',data={'studio':self.a.pk,'ownership':'shared'})
        self.assertEqual(closed.data['count'],1);self.assertTrue(closed.data['workflow']['all_shared'])

    def test_switch_back_preserves_assignments_history_and_rejects_stale_forms(self):
        case=self.make_case();policy=self.enable();before=FollowUpAuditEntry.objects.filter(case=case).count();old_revision=case.revision
        key=uuid4();result=change_workflow(self.settings,self.a.pk,False,policy.revision,key)
        self.assertFalse(result['replayed']);case.refresh_from_db()
        self.assertEqual(case.assigned_to_id,self.owner.pk);self.assertEqual(case.revision,old_revision+1)
        self.assertEqual(FollowUpAuditEntry.objects.filter(case=case).count(),before)
        self.assertEqual(self.request('crm-case-summary',args=[case.pk]).status_code,404)
        with self.assertRaises(services.Conflict):services.schedule_contact(request_id=uuid4(),actor=self.owner,case_id=case.pk,expected_revision=old_revision,contact_date='2026-11-25')
        self.assertTrue(change_workflow(self.settings,self.a.pk,False,policy.revision,key)['replayed'])
        self.assertEqual(StudioFollowUpWorkflowAudit.objects.count(),1)
        self.assertEqual(StudioFollowUpWorkflowAudit.objects.get().actor_id,self.settings.pk)
        with self.assertRaises(services.Conflict):change_workflow(self.settings,self.a.pk,True,policy.revision,uuid4())
        with self.assertRaises(services.Conflict):change_workflow(self.settings,self.a.pk,True,policy.revision,key)
        policy.refresh_from_db();change_workflow(self.settings,self.a.pk,True,policy.revision,uuid4())
        self.assertEqual(self.request('crm-case-summary',args=[case.pk]).status_code,200)

    def test_settings_require_independent_permission_and_studio_scope(self):
        self.enable()
        self.assertEqual(self.request('crm-workflow-settings').status_code,403)
        result=self.request('crm-workflow-settings',self.settings);self.assertEqual([s['id'] for s in result.data['studios']],[self.a.pk])
        with self.assertRaises(NotFound):change_workflow(self.settings,self.b.pk,True,0,uuid4())
        self.api.force_authenticate(self.settings)
        bad=self.api.post(reverse('crm-workflow-change',args=[self.a.pk]),{'shared_mode':True,'expected_revision':1,'request_id':str(uuid4()),'extra':1},format='json')
        self.assertEqual(bad.status_code,400)

    def test_assignment_mode_still_requires_colleague_permissions_and_explanation(self):
        case=self.make_case()
        self.assertEqual(self.request('crm-case-summary',args=[case.pk]).status_code,404)
        self.grant(self.staff,'can_view_other_cases','can_record_other_case_interactions','can_manage_other_case_activities')
        with self.assertRaises(ValidationError):work.record_contact(actor=self.staff,case_id=case.pk,channel='call',direction='outbound',outcome='contacted',next_step='schedule',contact_date='2026-11-25')
        work.record_contact(actor=self.staff,case_id=case.pk,channel='call',direction='outbound',outcome='contacted',next_step='schedule',contact_date='2026-11-25',change_note='Covering the assigned colleague')

    def test_shared_mode_keeps_restrictions_and_eligibility_and_reopening_rights(self):
        case=self.make_case();self.enable()
        self.owner.is_active=False;self.owner.save()
        work.schedule_contact(actor=self.staff,case_id=case.pk,contact_date='2026-11-25')
        work.close_case(actor=self.manager,case_id=case.pk,outcome='followup_completed',note='Done')
        with self.assertRaises(PermissionDenied):work.reopen_case(actor=self.staff,case_id=case.pk,contact_date='2026-11-25',note='Resume')
        work.reopen_case(actor=self.manager,case_id=case.pk,contact_date='2026-11-25',note='Resume in shared mode')
        work.set_do_not_contact(actor=self.staff,client_id=self.client.pk,studio_id=self.a.pk,note='Client request')
        self.grant(self.staff,'can_close_own_followup_cases')
        with self.assertRaises(ValidationError):work.record_contact(actor=self.staff,case_id=case.pk,channel='call',direction='outbound',outcome='contacted',next_step='preserve')
        with self.assertRaises(PermissionDenied):work.close_case(actor=self.staff,case_id=case.pk,outcome='followup_completed',note='Stop')

    def test_shared_settings_do_not_grant_other_studios_or_contact_permission(self):
        case=self.make_case();self.enable()
        viewer=self.user('shared-read-only',READ,[self.a])
        self.assertEqual(self.request('crm-contact-context',viewer,args=[case.pk]).data['permissions']['can_record'],False)
        with self.assertRaises(PermissionDenied):work.record_contact(actor=viewer,case_id=case.pk,channel='call',direction='outbound',outcome='contacted',next_step='preserve')
        self.assertEqual(self.request('crm-board',data={'studio':self.b.pk,'ownership':'shared'}).status_code,404)

    def test_mixed_studio_board_includes_shared_work_but_not_colleague_assignment_work(self):
        case=self.make_case();self.enable();UserAccessProfile.objects.get(user=self.staff).allowed_studios.add(self.b)
        response=self.request('crm-board');self.assertEqual(response.status_code,200)
        self.assertTrue(response.data['workflow']['mixed']);self.assertEqual(response.data['active_total'],1)
        self.assertIn('mine',response.data['ownership_options'])
        self.assertEqual(self.request('crm-board',data={'ownership':'unassigned'}).data['active_total'],0)


from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import skipUnless
from django.db import connection,connections,close_old_connections
from django.test import TransactionTestCase
from rest_framework.exceptions import APIException


@skipUnless(connection.vendor=='postgresql','Requires the disposable PostgreSQL test database.')
class SharedWorkflowRaces(WorkflowFixtures,TransactionTestCase):
    def race(self,*calls):
        gate=Barrier(len(calls))
        def run(call):
            close_old_connections()
            try:gate.wait(timeout=10);return ('ok',call())
            except APIException as error:return (type(error).__name__,error.status_code)
            finally:connections['default'].close()
        with ThreadPoolExecutor(max_workers=len(calls)) as pool:
            jobs=[pool.submit(run,call) for call in calls]
            return [job.result(timeout=30) for job in jobs]

    def prepare(self):
        case=self.make_case();policy=StudioFollowUpWorkflow.objects.create(studio=self.a,shared_mode=True)
        self.grant(self.manager,'can_manage_followup_settings')
        return case,policy

    def test_mode_switch_serializes_with_contact_save(self):
        case,policy=self.prepare();staff=self.user('shared-race-staff',CONTACT,[self.a])
        def contact():
            services.record_contact(request_id=uuid4(),actor=staff,case_id=case.pk,expected_revision=case.revision,channel='call',direction='outbound',outcome='contacted',next_step='schedule',contact_date='2026-11-25')
            return True
        results=self.race(lambda:change_workflow(self.manager,self.a.pk,False,policy.revision,uuid4()),contact)
        self.assertEqual(results[0][0],'ok',results)
        self.assertIn(results[1][0],['ok','Conflict','NotFound'],results)
        case.refresh_from_db();policy.refresh_from_db()
        self.assertFalse(policy.shared_mode);self.assertEqual(case.assigned_to_id,self.owner.pk)
        self.assertEqual(FollowUpActivity.objects.filter(case=case,status='completed').count(),1 if results[1][0]=='ok' else 0)
        self.assertEqual(FollowUpActivity.objects.filter(case=case,status='planned').count(),1)

    def test_identical_setting_requests_replay_one_change(self):
        case,policy=self.prepare();key=uuid4()
        results=self.race(lambda:change_workflow(self.manager,self.a.pk,False,policy.revision,key),lambda:change_workflow(self.manager,self.a.pk,False,policy.revision,key))
        self.assertTrue(all(result[0]=='ok' for result in results),results)
        self.assertEqual(sorted(result[1]['replayed'] for result in results),[False,True])
        self.assertEqual(StudioFollowUpWorkflowAudit.objects.count(),1)

    def test_competing_setting_changes_cannot_overwrite_one_another(self):
        case,policy=self.prepare()
        results=self.race(lambda:change_workflow(self.manager,self.a.pk,False,policy.revision,uuid4()),lambda:change_workflow(self.manager,self.a.pk,True,policy.revision,uuid4()))
        self.assertEqual(sorted(result[0] for result in results),['Conflict','ok'],results)
        self.assertEqual(StudioFollowUpWorkflowAudit.objects.count(),1)
