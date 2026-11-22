from datetime import date,datetime,timezone as utc
from uuid import uuid4
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient
from .test_services import WorkflowFixtures,work,READ
from .models import FollowUpActivity,FollowUpAuditEntry,FollowUpCase,WorkflowReceipt
from . import services


class CompletedTests(WorkflowFixtures,TestCase):
    def setUp(self):
        super().setUp();self.api=APIClient()

    def closed(self,assigned=True):
        case=self.make_case(assigned=assigned)
        return work.close_case(actor=self.manager,case_id=case.pk,outcome='followup_completed',note='Completed after review')

    def get(self,actor=None,**params):
        self.api.force_authenticate(actor or self.manager)
        return self.api.get(reverse('crm-completed'),params)

    def post(self,case,actor=None,**patch):
        self.api.force_authenticate(actor or self.manager)
        payload={'request_id':str(uuid4()),'expected_revision':case.revision,'note':'Continue same follow-up','contact_date':'2026-11-23',**patch}
        return self.api.post(reverse('crm-reopen',args=[case.pk]),payload,format='json')

    def test_closed_listing_excludes_active_and_respects_ownership(self):
        case=self.closed();response=self.get(ownership='all')
        self.assertEqual(response.status_code,200);self.assertEqual(response.data['count'],1)
        row=response.data['results'][0];self.assertEqual(row['id'],case.pk);self.assertEqual(row['closed_by']['id'],self.manager.pk)
        self.assertNotIn('closure_note',row);self.assertNotIn('closing_evidence',row)
        self.assertEqual(self.get(self.owner).data['count'],1)
        self.assertEqual(self.get(self.cover).data['count'],0)
        self.assertEqual(self.get(self.owner,ownership='all').status_code,403)
        self.assertEqual(self.get(studio=self.hidden.pk).status_code,404)
        work.reopen_case(actor=self.manager,case_id=case.pk,contact_date='2026-11-23',note='Continue')
        self.assertEqual(self.get(ownership='all').data['count'],0)

    def test_filters_employee_outcome_search_dates_and_pagination(self):
        case=self.closed()
        for params in [{'employee':str(self.owner.pk)},{'outcome':'followup_completed'},{'search':'service-client'},{'closed_from':'2026-11-21','closed_to':'2026-11-21'}]:
            self.assertEqual(self.get(ownership='all',**params).data['count'],1)
        for params in [{'employee':'9999999'},{'outcome':'not_interested'},{'search':'unrelated'},{'closed_from':'2026-11-22'},{'closed_to':'2026-11-20'}]:
            self.assertEqual(self.get(ownership='all',**params).data['count'],0)
        response=self.get(ownership='all',page=2,page_size=1);self.assertEqual(response.data['count'],1);self.assertEqual(response.data['results'],[])
        self.assertEqual(self.get(ownership='all').data['employees'][0]['id'],self.owner.pk)

    def test_strict_filter_validation_and_studio_local_date(self):
        case=self.closed()
        FollowUpCase.objects.filter(pk=case.pk).update(closed_at=datetime(2026,11,20,23,30,tzinfo=utc.utc))
        self.assertEqual(self.get(ownership='all',closed_from='2026-11-21',closed_to='2026-11-21').data['count'],1)
        for params in [{'column':'today'},{'outcome':'bad'},{'closed_from':'bad'},{'closed_to':'9999-12-31'},{'closed_from':'2026-11-22','closed_to':'2026-11-21'},{'employee':'-1'},{'page':'0'},{'month':'2026-11'}]:
            self.assertEqual(self.get(ownership='all',**params).status_code,400,params)
        self.api.force_authenticate(self.manager)
        self.assertEqual(self.api.get(reverse('crm-completed')+'?outcome=not_interested&outcome=followup_completed').status_code,400)

    def test_reopen_preserves_history_and_retries_are_idempotent(self):
        case=self.closed();old_audits=FollowUpAuditEntry.objects.filter(case=case).count();key=str(uuid4())
        first=self.post(case,request_id=key);self.assertEqual(first.status_code,200,first.data)
        second=self.post(case,request_id=key);self.assertEqual(second.status_code,200);self.assertTrue(second.data['replayed'])
        case.refresh_from_db();self.assertEqual(case.status,'open');self.assertIsNone(case.closed_at)
        self.assertEqual(FollowUpActivity.objects.filter(case=case,status='planned').count(),1)
        self.assertGreater(FollowUpAuditEntry.objects.filter(case=case).count(),old_audits)
        event=FollowUpAuditEntry.objects.get(case=case,event='reopened')
        self.assertEqual(event.before['outcome'],'followup_completed')
        mismatch=self.post(case,request_id=key,note='Different intent');self.assertEqual(mismatch.status_code,409)
        self.api.force_authenticate(self.manager)
        ack=self.api.get(reverse('crm-reopen-request',args=[case.pk,key]));self.assertEqual(ack.status_code,200)

    def test_reopening_requires_permission_revision_explanation_and_date(self):
        case=self.closed()
        self.assertEqual(self.post(case,actor=self.owner).status_code,403)
        for patch in [{'note':''},{'note':'  '},{'contact_date':None},{'unexpected':True}]:self.assertEqual(self.post(case,**patch).status_code,400)
        self.assertEqual(self.post(case,expected_revision=case.revision-1).status_code,409)
        self.assertEqual(FollowUpActivity.objects.filter(case=case,status='planned').count(),0)

    def test_reopening_blocks_active_duplicate_and_restriction(self):
        case=self.closed();other=self.make_case()
        self.assertEqual(self.post(case).status_code,409)
        work.close_case(actor=self.manager,case_id=other.pk,outcome='followup_completed',note='Done')
        work.set_do_not_contact(actor=self.owner,client_id=self.client.pk,studio_id=self.a.pk,note='Client request')
        self.assertEqual(self.post(case).status_code,400)

    def test_ineligible_owner_needs_explicit_authorized_change(self):
        case=self.closed();self.owner.is_active=False;self.owner.save()
        self.assertEqual(self.post(case).status_code,400)
        self.assertEqual(self.post(case,assigned_to_id=None).status_code,200)
        case.refresh_from_db();self.assertIsNone(case.assigned_to_id)

    def test_no_assignment_permission_cannot_clear_owner(self):
        case=self.closed();self.grant(self.viewer,'can_reopen_followup_cases')
        self.assertEqual(self.post(case,actor=self.viewer,assigned_to_id=None).status_code,403)
        self.assertEqual(self.post(case,actor=self.viewer).status_code,200)

    def test_context_closure_notes_require_history_and_reading_does_not_write(self):
        case=self.closed();before=(FollowUpActivity.objects.count(),FollowUpAuditEntry.objects.count(),WorkflowReceipt.objects.count())
        self.api.force_authenticate(self.manager)
        response=self.api.get(reverse('crm-contact-context',args=[case.pk]));self.assertEqual(response.status_code,200)
        self.assertIsNone(response.data['completion']['note']);self.assertTrue(response.data['reopening']['can_reopen'])
        self.api.force_authenticate(self.owner)
        response=self.api.get(reverse('crm-contact-context',args=[case.pk]));self.assertEqual(response.data['completion']['note'],'Completed after review');self.assertFalse(response.data['reopening']['can_reopen'])
        self.get(ownership='all')
        self.assertEqual(before,(FollowUpActivity.objects.count(),FollowUpAuditEntry.objects.count(),WorkflowReceipt.objects.count()))

    def test_reopening_receipt_recovers_assignment_away_without_case_disclosure(self):
        case=self.closed();self.grant(self.owner,'can_reopen_followup_cases','can_assign_followup_cases')
        key=str(uuid4());first=self.post(case,actor=self.owner,request_id=key,assigned_to_id=self.cover.pk)
        self.assertEqual(first.status_code,200,first.data);self.assertFalse(first.data['can_open']);self.assertIsNone(first.data['case_id'])
        again=self.post(case,actor=self.owner,request_id=key,assigned_to_id=self.cover.pk)
        self.assertEqual(again.status_code,200);self.assertTrue(again.data['replayed'])
        self.api.force_authenticate(self.owner)
        ack=self.api.get(reverse('crm-reopen-request',args=[case.pk,key]));self.assertEqual(ack.status_code,200);self.assertFalse(ack.data['can_open'])
        self.revoke(self.owner,'can_reopen_followup_cases')
        self.assertEqual(self.api.get(reverse('crm-reopen-request',args=[case.pk,key])).status_code,403)

    def test_selected_studio_applies_to_reopen_and_receipt_and_hidden_owner_lookup(self):
        case=self.closed();key=str(uuid4());self.api.force_authenticate(self.manager)
        payload={'request_id':key,'expected_revision':case.revision,'note':'Resume','contact_date':'2026-11-23'}
        response=self.api.post(reverse('crm-reopen',args=[case.pk])+f'?studio={self.b.pk}',payload,format='json')
        self.assertEqual(response.status_code,404)
        self.assertEqual(self.post(case,request_id=key).status_code,200)
        self.assertEqual(self.api.get(reverse('crm-reopen-request',args=[case.pk,key])+f'?studio={self.b.pk}').status_code,404)
        self.assertEqual(self.get(ownership='all',employee=str(self.cover.pk)).data['count'],0)

    def test_outcome_summary_ignores_selected_outcome_and_pagination_only(self):
        first=self.closed()
        second=self.make_case()
        work.close_case(actor=self.manager,case_id=second.pk,outcome='not_interested',note='Declined')
        response=self.get(ownership='all',outcome='not_interested',page=2,page_size=1)
        summary=response.data['outcome_summary'];counts={row['key']:row['count'] for row in summary['outcomes']}
        self.assertEqual(response.data['count'],1);self.assertEqual(response.data['results'],[])
        self.assertEqual(summary['total'],2);self.assertEqual(counts['not_interested'],1);self.assertEqual(counts['followup_completed'],1)
        self.assertEqual(counts['purchased_renewed'],0);self.assertEqual(sum(counts.values()),2)
        work.reopen_case(actor=self.manager,case_id=first.pk,contact_date='2026-11-23',note='Continue')
        self.assertEqual(self.get(ownership='all').data['outcome_summary']['total'],1)

    def test_outcome_summary_respects_employee_search_dates_and_visibility(self):
        self.closed()
        for params in [{'employee':str(self.cover.pk)},{'search':'no match'},{'closed_from':'2026-11-22'}]:
            self.assertEqual(self.get(ownership='all',**params).data['outcome_summary']['total'],0)
        self.assertEqual(self.get(self.owner).data['outcome_summary']['total'],1)
        self.assertEqual(self.get(self.cover).data['outcome_summary']['total'],0)
        self.assertEqual(self.get(ownership='all',studio=self.b.pk).data['outcome_summary']['total'],0)
        empty=self.get(ownership='all',outcome='purchased_renewed').data
        self.assertEqual(empty['count'],0);self.assertEqual(empty['outcome_summary']['total'],1)
