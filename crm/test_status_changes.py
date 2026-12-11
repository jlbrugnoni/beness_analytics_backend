from datetime import date
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient
from core_data.models import AttendanceVisit
from .models import FollowUpCase,StudioFollowUpWorkflow
from .test_services import WorkflowFixtures,work


class StatusChangeTests(WorkflowFixtures,TestCase):
    def setUp(self):
        super().setUp();self.case=self.make_case();self.api=APIClient();self.api.force_authenticate(self.manager)

    def board(self,**params):
        response=self.api.get(reverse('crm-board'),{'ownership':'all','column':'upcoming',**params})
        self.assertEqual(response.status_code,200,response.data)
        return response.data

    def test_month_rollover_does_not_flag_an_unconverted_trial_or_rewrite_the_case(self):
        before=list(FollowUpCase.objects.filter(pk=self.case.pk).values())
        original_activities=list(self.case.activities.order_by('pk').values())
        result=self.board(status_changed='1')
        self.assertEqual(result['status_changed']['count'],0);self.assertEqual(self.board()['active_total'],1)
        self.assertEqual(result['count'],0)
        change=self.board()['results'][0]['status_change']
        self.assertEqual(change['opening_reason'],'trial');self.assertEqual(change['current_reason'],'trial')
        self.assertEqual(change['monthly_reason'],'other')
        self.assertEqual(change['month'],'2026-11');self.assertFalse(change['changed'])
        self.assertEqual(list(FollowUpCase.objects.filter(pk=self.case.pk).values()),before)
        self.assertEqual(list(self.case.activities.order_by('pk').values()),original_activities)
        detail=self.api.get(reverse('crm-contact-context',args=[self.case.pk]),{'studio':self.a.pk})
        self.assertEqual(detail.data['comparison']['changes']['classification_changed'],change['changed'])
        self.assertEqual(detail.data['comparison']['latest']['reason'],change['current_reason'])
        self.assertFalse(detail.data['reason_update']['eligible'])

    def test_same_status_is_not_flagged_and_new_imported_purchase_is_reflected(self):
        # A November trial makes the original reason still applicable this month.
        AttendanceVisit.objects.filter(client=self.client).update(visit_date=date(2026,11,3))
        same=self.board();self.assertEqual(same['status_changed']['count'],0)
        self.assertFalse(same['results'][0]['status_change']['changed'])
        self.assertEqual(self.board(status_changed='1')['count'],0)
        self.purchase(option=self.member,day=date(2026,11,4),activation_date=date(2026,11,4),expiration_date=date(2026,12,31))
        changed=self.board(status_changed='1')
        self.assertEqual(changed['status_changed']['count'],1)
        self.assertEqual(changed['results'][0]['primary_reason'],'trial')
        self.assertEqual(changed['results'][0]['status_change']['current_reason'],'new_member')
        self.assertEqual(changed['results'][0]['status'],'open')

    def test_other_studios_purchases_do_not_change_the_responsible_studio_status(self):
        AttendanceVisit.objects.filter(client=self.client).update(visit_date=date(2026,11,3))
        self.purchase(studio=self.b,option=self.member,day=date(2026,11,1),activation_date=date(2026,11,1),expiration_date=date(2026,12,31))
        all_studios=self.board();one=self.board(studio=self.a.pk)
        self.assertEqual(all_studios['status_changed'],{'count':0})
        self.assertEqual(one['results'][0]['status_change'],all_studios['results'][0]['status_change'])

    def test_hidden_malformed_or_transferred_opening_status_is_not_comparable(self):
        for origin in [self.hidden.pk,str(self.a.pk),float(self.a.pk),True,None]:
            FollowUpCase.objects.filter(pk=self.case.pk).update(opening_snapshot={'origin_studio_id':origin})
            result=self.board()
            self.assertEqual(result['status_changed']['count'],0)
            self.assertIsNone(result['results'][0]['status_change']['changed'])
            self.assertNotIn('opening_reason',result['results'][0]['status_change'])
        FollowUpCase.objects.filter(pk=self.case.pk).update(opening_snapshot={'origin_studio_id':self.b.pk})
        result=self.board();self.assertIsNone(result['results'][0]['status_change']['changed'])
        self.assertEqual(result['results'][0]['status_change']['state'],'different_studios')

    def test_missing_current_evidence_is_unknown_instead_of_changed(self):
        AttendanceVisit.objects.filter(client=self.client).update(is_active=False)
        result=self.board();self.assertEqual(result['status_changed']['count'],0)
        self.assertIsNone(result['results'][0]['status_change']['changed'])
        self.assertEqual(result['results'][0]['status_change']['state'],'current_unavailable')

    def test_filter_composes_with_reasons_search_and_shared_or_assignment_visibility(self):
        self.purchase(option=self.pack,day=date(2026,11,4))
        StudioFollowUpWorkflow.objects.create(studio=self.a,shared_mode=True)
        self.api.force_authenticate(self.owner)
        params={'ownership':'shared','column':'upcoming','reason':'trial','status_changed':'1'}
        result=self.api.get(reverse('crm-board'),params)
        self.assertEqual(result.status_code,200,result.data);self.assertEqual(result.data['count'],1)
        self.assertEqual(result.data['reason_summary']['total'],1)
        empty=self.api.get(reverse('crm-board'),{**params,'search':'not a matching client'})
        self.assertEqual(empty.data['status_changed']['count'],0)
        self.assertEqual(empty.data['count'],0)
        result=self.api.get(reverse('crm-board'),{**params,'reason':'new_member'})
        self.assertEqual(result.data['count'],0);self.assertEqual(result.data['status_changed']['count'],0)
        # Own/unassigned visibility remains enforced when returning to assignment mode.
        StudioFollowUpWorkflow.objects.filter(studio=self.a).update(shared_mode=False)
        self.api.force_authenticate(self.viewer)
        self.assertEqual(self.api.get(reverse('crm-board'),{'status_changed':'1'}).data['active_total'],0)

    def test_status_filter_is_strict_and_only_applies_to_active_cases(self):
        for value in ['true','0','yes']:
            self.assertEqual(self.api.get(reverse('crm-board'),{'status_changed':value}).status_code,400)
        self.assertEqual(self.api.get(reverse('crm-board')+'?status_changed=1&status_changed=1').status_code,400)
        work.close_case(actor=self.manager,case_id=self.case.pk,outcome='followup_completed',note='Done')
        self.assertEqual(self.board(status_changed='1')['active_total'],0)
        self.assertEqual(self.api.get(reverse('crm-completed'),{'status_changed':'1'}).status_code,400)

    def test_count_and_badges_do_not_depend_on_the_current_page(self):
        from core_data.models import Client
        other=Client.objects.create(site=self.site,name='Another client',mindbody_id='status-paging')
        AttendanceVisit.objects.create(site=self.site,visit_studio=self.a,client=other,pricing_option=self.trial,
            visit_date=date(2026,10,3),natural_key='status-paging-visit',current_row_hash='status-paging-visit')
        case=work.create_case(actor=self.manager,client_id=other.pk,studio_id=self.a.pk,opening_month='2026-10-01',
            contact_date='2026-11-22',assigned_to_id=self.owner.pk)
        for client in [self.client,other]:
            purchase=self.purchase(option=self.pack,day=date(2026,11,4))
            type(purchase).objects.filter(pk=purchase.pk).update(client=client)
        first=self.board(status_changed='1',page_size=1)
        second=self.board(status_changed='1',page_size=1,page=2)
        self.assertEqual(first['status_changed']['count'],2);self.assertEqual(second['status_changed']['count'],2)
        self.assertEqual(first['count'],2);self.assertNotEqual(first['results'][0]['id'],second['results'][0]['id'])

    def test_not_renewed_attendance_substatus_uses_the_existing_comparison_reason(self):
        self.purchase(option=self.member,day=date(2026,10,1),activation_date=date(2026,10,1),expiration_date=date(2026,10,31))
        FollowUpCase.objects.filter(pk=self.case.pk).update(primary_reason='not_renewed_inactive')
        AttendanceVisit.objects.create(site=self.site,visit_studio=self.a,client=self.client,pricing_option=self.pack,
            visit_date=date(2026,11,11),revenue=0,natural_key='status-unpaid',current_row_hash='status-unpaid')
        result=self.board(status_changed='1');change=result['results'][0]['status_change']
        self.assertEqual(change['opening_reason'],'not_renewed_inactive')
        self.assertEqual(change['current_reason'],'not_renewed_attending_unpaid')
        detail=self.api.get(reverse('crm-contact-context',args=[self.case.pk]),{'studio':self.a.pk})
        self.assertEqual(detail.data['comparison']['latest']['reason'],change['current_reason'])
