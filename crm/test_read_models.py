from datetime import date
from types import SimpleNamespace
from uuid import uuid4

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from rest_framework.test import APIClient

from core_data.models import AttendanceVisit, Client
from . import services
from .models import ClientContactRestriction, ContactRestrictionAssertion, FollowUpActivity, FollowUpAuditEntry, FollowUpCase, WorkflowReceipt
from .read_models import client_followups
from .test_services import WorkflowFixtures


class FollowupReadTests(WorkflowFixtures,TestCase):
    def setUp(self):
        super().setUp()
        self.api=APIClient();self.api.force_authenticate(self.manager)

    def overview(self,actor=None,**params):
        self.api.force_authenticate(actor or self.manager)
        return self.api.get(reverse('analytics-client-monthly-overview'),{'month':'2026-10','studio':self.a.pk,'page_size':100,**params})

    def detail(self,case,actor=None,**params):
        self.api.force_authenticate(actor or self.manager)
        return self.api.get(reverse('crm-case-summary',args=[case.pk]),params)

    def test_authorized_owner_and_next_contact_are_explicit_and_contain_no_raw_history(self):
        case=self.make_case()
        case.opening_snapshot['secret']='DO NOT EXPOSE'  # Deliberately bypass immutability to verify DTO whitelisting.
        FollowUpCase.objects.filter(pk=case.pk).update(opening_snapshot=case.opening_snapshot,opening_note='PRIVATE OPENING NOTE')
        response=self.overview();self.assertEqual(response.status_code,200,response.data)
        info=response.data['results'][0]['follow_up'];self.assertEqual(info['availability'],'visible')
        self.assertEqual(info['case']['id'],case.pk);self.assertEqual(info['case']['assigned_to']['id'],self.owner.pk)
        self.assertEqual(info['case']['next_contact'],{'date':'2026-11-22','time':None})
        self.assertFalse(info['creation_allowed']);self.assertFalse(info['creation_enabled'])
        text=str(info);self.assertNotIn('DO NOT EXPOSE',text);self.assertNotIn('PRIVATE OPENING NOTE',text)
        self.assertNotIn('opening_snapshot',text);self.assertNotIn('amount',text);self.assertNotIn('purchase_id',text)

    def test_other_employee_case_is_generic_without_other_case_visibility(self):
        case=self.make_case();self.grant(self.cover,'can_view_client_dashboard');self.revoke(self.cover,'can_view_other_cases')
        response=self.overview(self.cover);info=response.data['results'][0]['follow_up']
        self.assertEqual(info['availability'],'restricted');self.assertIsNone(info['case']);self.assertFalse(info['creation_allowed'])
        self.assertNotIn(self.owner.email,str(info));self.assertNotIn('2026-11-22',str(info))
        self.assertEqual(self.detail(case,self.cover).status_code,404)

    def test_case_outside_selected_studio_is_generic_even_if_user_has_both_studios(self):
        case=self.make_case()
        services.transfer_case(request_id=uuid4(),actor=self.manager,case_id=case.pk,expected_revision=case.revision,
            studio_id=self.b.pk,assigned_to_id=None,note='Transfer')
        info=self.overview().data['results'][0]['follow_up']
        self.assertEqual(info['availability'],'restricted');self.assertIsNone(info['case'])
        self.assertEqual(self.detail(case,studio=self.a.pk).status_code,404)
        detail=self.detail(case,studio=self.b.pk)
        self.assertEqual(detail.status_code,200,detail.data);self.assertFalse(detail.data['opening_context_available'])
        self.assertIsNone(detail.data['primary_reason']);self.assertIsNone(detail.data['opening_month'])
        self.assertTrue(self.detail(case).data['opening_context_available'])

    def test_dashboard_permission_does_not_imply_case_read_but_optout_flag_remains_visible(self):
        case=self.make_case()
        services.set_do_not_contact(request_id=uuid4(),actor=self.owner,client_id=self.client.pk,studio_id=self.a.pk,note='PRIVATE OPT OUT')
        reader=self.user('dashboard-only',['can_view_client_dashboard'],[self.a])
        info=self.overview(reader).data['results'][0]['follow_up']
        self.assertEqual(info['availability'],'not_permitted');self.assertIsNone(info['case']);self.assertTrue(info['restriction_active'])
        self.assertNotIn('PRIVATE OPT OUT',str(info));self.assertEqual(self.detail(case,reader).status_code,403)

    def test_case_read_is_independent_of_dashboard_and_contact_permissions(self):
        case=self.make_case();response=self.detail(case,self.viewer,studio=self.a.pk)
        self.assertEqual(response.status_code,200,response.data)
        self.assertEqual(response.data['primary_reason'],'trial');self.assertEqual(response['Cache-Control'],'private, no-store')
        self.assertEqual(self.overview(self.viewer).status_code,403)

    def test_closed_episode_does_not_appear_as_active_and_detail_stays_read_only(self):
        case=self.make_case()
        services.close_case(request_id=uuid4(),actor=self.owner,case_id=case.pk,expected_revision=case.revision,outcome='not_interested',note='Private closing note')
        info=self.overview().data['results'][0]['follow_up']
        self.assertEqual(info['availability'],'none');self.assertTrue(info['creation_allowed']);self.assertIsNone(info['case'])
        response=self.detail(case);self.assertEqual(response.data['status'],'closed');self.assertEqual(response.data['closure_outcome'],'not_interested')
        self.assertNotIn('Private closing note',str(response.data))
        self.api.force_authenticate(self.manager)
        self.assertEqual(self.api.post(reverse('crm-case-summary',args=[case.pk]),{}).status_code,405)

    def test_current_case_summary_does_not_change_with_selected_analytics_month(self):
        case=self.make_case()
        october=self.overview().data['results'][0]['follow_up']
        september=self.overview(month='2026-09').data['results'][0]['follow_up']
        self.assertEqual(october,september);self.assertEqual(october['case']['id'],case.pk)

    def test_review_states_have_internal_review_dates_without_contact_dates(self):
        case=self.make_case()
        case=services.report_purchase(request_id=uuid4(),actor=self.owner,case_id=case.pk,expected_revision=case.revision,review_date='2026-11-27',note='Private purchase report')
        response=self.detail(case)
        self.assertEqual(response.data['review_date'],'2026-11-27');self.assertIsNone(response.data['next_contact'])
        self.assertNotIn('Private purchase report',str(response.data))

    def test_lost_scope_and_malformed_location_ids_fail_closed(self):
        case=self.make_case()
        self.manager.access_profile.allowed_studios.clear()
        self.assertEqual(self.detail(case).status_code,404)
        self.assertEqual(self.detail(case,studio='bad').status_code,400)
        self.assertEqual(self.detail(case,studio=self.hidden.pk).status_code,404)

    def test_unassigned_case_visible_to_default_owner_scope(self):
        case=self.make_case(assigned=False);self.grant(self.owner,'can_view_client_dashboard')
        info=self.overview(self.owner).data['results'][0]['follow_up']
        self.assertEqual(info['availability'],'visible');self.assertIsNone(info['case']['assigned_to'])

    def test_bulk_summary_query_count_does_not_grow_per_client_and_reads_never_write(self):
        case=self.make_case()
        models=(FollowUpCase,FollowUpActivity,FollowUpAuditEntry,ClientContactRestriction,WorkflowReceipt,ContactRestrictionAssertion)
        before=[model.objects.count() for model in models]
        request=SimpleNamespace(user=self.manager,query_params={'studio':str(self.a.pk)})
        with CaptureQueriesContext(connection) as small:
            client_followups(request,[{'client_id':self.client.pk}])
        rows=[{'client_id':self.client.pk}]
        for index in range(8):
            client=Client.objects.create(site=self.site,name=f'Read QA {index}',mindbody_id=f'read-{index}')
            rows.append({'client_id':client.pk})
        with CaptureQueriesContext(connection) as large:
            client_followups(request,rows)
        self.assertEqual(len(small),len(large))
        self.overview();self.detail(case)
        self.assertEqual(before,[model.objects.count() for model in models])

    def test_legitimate_profile_reader_sees_only_site_wide_optout_flag_without_case_grants(self):
        self.make_case()
        services.set_do_not_contact(request_id=uuid4(),actor=self.owner,client_id=self.client.pk,studio_id=self.a.pk,note='PRIVATE RESTRICTION NOTE')
        reader=self.user('profile-only',['can_view_client_profiles'],[self.a])
        self.api.force_authenticate(reader)
        response=self.api.get(reverse('analytics-client-profile',args=[self.client.pk]),{'studio':self.a.pk,'month':'2026-10'})
        self.assertEqual(response.status_code,200,response.data);self.assertTrue(response.data['contact_restriction_active'])
        self.assertNotIn('PRIVATE RESTRICTION NOTE',str(response.data))
