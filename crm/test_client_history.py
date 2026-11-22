from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient
from core_data.models import AttendanceVisit
from .test_services import WorkflowFixtures,work,CONTACT
from .models import FollowUpActivity,FollowUpAuditEntry,WorkflowReceipt


class ClientHistoryTests(WorkflowFixtures,TestCase):
    def setUp(self):
        super().setUp();self.api=APIClient()

    def get(self,actor=None,**params):
        self.api.force_authenticate(actor or self.owner)
        return self.api.get(reverse('crm-client-history',args=[self.client.pk]),params)

    def closed_episode(self,note='Completed episode'):
        case=self.make_case()
        self.record(case,notes=note)
        return work.close_case(actor=self.manager,case_id=case.pk,outcome='followup_completed',note=note)

    def test_contacts_and_closed_cases_remain_visible_without_an_active_case(self):
        first=self.closed_episode('First episode');second=self.closed_episode('Second episode')
        before=self.counts()
        response=self.get();self.assertEqual(response.status_code,200,response.data)
        self.assertEqual(response.data['count'],2)
        self.assertEqual({row['notes'] for row in response.data['results']},{'First episode','Second episode'})
        cases=self.get(kind='cases').data
        self.assertEqual(cases['count'],2)
        self.assertTrue(all(row['status']=='closed' and row['closure_outcome']=='followup_completed' for row in cases['results']))
        self.assertEqual({row['id'] for row in cases['results']},{first.pk,second.pk})
        self.assertIn('no-store',response['Cache-Control'])
        self.assertEqual(self.counts(),before)

    def test_interaction_permission_and_case_visibility_are_independent(self):
        self.closed_episode()
        self.assertEqual(self.get(self.viewer).status_code,403)
        self.assertEqual(self.get(self.manager).status_code,403)
        cases=self.get(self.viewer,kind='cases');self.assertEqual(cases.status_code,200)
        self.assertIsNone(cases.data['results'][0]['closure_note'])
        # A colleague can read studio interactions but cannot list another owner's case.
        self.revoke(self.cover,'can_view_other_cases')
        self.assertEqual(self.get(self.cover).data['count'],1)
        self.assertEqual(self.get(self.cover,kind='cases').data['count'],0)
        self.revoke(self.owner,'can_view_client_profiles')
        self.assertEqual(self.get().status_code,403)

    def test_selected_studio_filters_contacts_events_and_case_notes(self):
        self.closed_episode('Allowed note')
        AttendanceVisit.objects.create(site=self.site,visit_studio=self.b,client=self.client,pricing_option=self.trial,visit_date='2026-10-05',visit_time_raw='09:00',natural_key='client-history-b',current_row_hash='client-history-b')
        employee=self.user('studio-b-contact',CONTACT,[self.b])
        case=work.create_case(actor=self.manager,client_id=self.client.pk,studio_id=self.b.pk,opening_month='2026-10-01',contact_date='2026-11-22',assigned_to_id=employee.pk)
        work.record_contact(actor=employee,case_id=case.pk,channel='call',direction='outbound',outcome='contacted',notes='Hidden contact',next_step='schedule',contact_date='2026-11-25')
        work.close_case(actor=self.manager,case_id=case.pk,outcome='followup_completed',note='Hidden closure')
        for kind in ['contacts','events','cases']:
            response=self.get(kind=kind,studio=self.a.pk)
            self.assertEqual(response.status_code,200,response.data)
            self.assertNotIn('Hidden',str(response.data))
            self.assertEqual(self.get(kind=kind,studio=self.b.pk).status_code,404)

    def test_history_pagination_validation_and_empty_client_history(self):
        response=self.get();self.assertEqual(response.status_code,200);self.assertEqual(response.data['count'],0)
        self.assertEqual(self.get(kind='bad').status_code,400)
        self.assertEqual(self.get(page='0').status_code,400)
        self.assertEqual(self.get(kind='cases',page='-1').status_code,400)
        self.closed_episode()
        page=self.get(page='2').data;self.assertEqual(page['count'],1);self.assertEqual(page['results'],[])
