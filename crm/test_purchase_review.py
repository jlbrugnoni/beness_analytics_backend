from datetime import date
from uuid import uuid4
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient
from . import services
from .models import FollowUpCase
from .test_services import WorkflowFixtures


class PurchaseReviewTests(WorkflowFixtures,TestCase):
    def setUp(self):
        super().setUp();self.case=self.make_case();self.api=APIClient()
        services.report_purchase(request_id=uuid4(),actor=self.owner,case_id=self.case.pk,expected_revision=self.case.revision,review_date=date(2026,11,21),note='Client reports buying a pack in Mindbody.')
        self.case.refresh_from_db()

    def context(self,actor=None,**params):
        self.api.force_authenticate(actor or self.owner)
        return self.api.get(reverse('crm-contact-context',args=[self.case.pk]),params)

    def payload(self,**changes):
        return {'request_id':str(uuid4()),'expected_revision':self.case.revision,'action':'postpone','note':'Waiting for the next import.','review_date':'2026-11-23',**changes}

    def post(self,payload,actor=None,**params):
        from urllib.parse import urlencode
        self.api.force_authenticate(actor or self.owner)
        return self.api.post(reverse('crm-purchase-review',args=[self.case.pk])+('?' + urlencode(params) if params else ''),payload,format='json')

    def test_report_details_and_due_date_do_not_restart_contact_or_write(self):
        before=self.counts();data=self.context(studio=self.a.pk).data
        self.assertTrue(data['purchase_review']['due']);self.assertTrue(data['purchase_review']['can_manage'])
        self.assertEqual(data['purchase_review']['report']['reported_by']['id'],self.owner.pk)
        self.assertEqual(data['purchase_review']['report']['note'],'Client reports buying a pack in Mindbody.')
        self.assertFalse(data['purchase_review']['automatic_resume']);self.assertFalse(data['permissions']['can_outbound'])
        self.assertEqual(self.counts(),before);self.assertFalse(self.case.activities.filter(status='planned').exists())

    def test_postponing_preserves_pause_and_original_report(self):
        response=self.post(self.payload());self.assertEqual(response.status_code,200,response.data)
        self.case.refresh_from_db();self.assertEqual(self.case.status,'awaiting_confirmation');self.assertEqual(self.case.review_date,date(2026,11,23))
        self.assertEqual(self.case.purchase_reported_by_id,self.owner.pk);self.assertIn('Client reports',self.case.purchase_report_note)
        self.assertFalse(self.case.activities.filter(status__in=['planned','completed']).exists())
        self.assertEqual(self.case.audit_entries.filter(event='review_changed',note='Waiting for the next import.').count(),1)
        self.assertFalse(self.context().data['purchase_review']['due'])

    def test_resuming_requires_explicit_plan_and_explanation_without_fake_contact(self):
        p=self.payload(action='resume',review_date=None,contact_date='2026-11-24',contact_time='10:30',note='Checked Mindbody: no purchase; resume follow-up.')
        response=self.post(p);self.assertEqual(response.status_code,200,response.data)
        self.case.refresh_from_db();self.assertEqual(self.case.status,'open');self.assertIsNone(self.case.review_date)
        plan=self.case.activities.get(status='planned');self.assertEqual(plan.scheduled_date,date(2026,11,24));self.assertEqual(str(plan.scheduled_time),'10:30:00')
        self.assertFalse(self.case.activities.filter(status='completed').exists());self.assertEqual(self.case.audit_entries.filter(event='outreach_resumed').count(),1)
        self.assertTrue(self.context().data['permissions']['can_outbound']);self.assertFalse(self.context().data['purchase_review']['awaiting_confirmation'])

    def test_manager_can_manage_without_contact_or_history_permission_but_cannot_read_note(self):
        data=self.context(self.manager).data['purchase_review'];self.assertTrue(data['can_manage']);self.assertIsNone(data['report'])
        response=self.post(self.payload(),self.manager);self.assertEqual(response.status_code,200,response.data)

    def test_reader_and_coverage_permissions_do_not_grant_schedule_authority(self):
        for actor in [self.viewer,self.cover]:
            self.assertFalse(self.context(actor).data['purchase_review']['can_manage'])
            before=self.counts();self.assertEqual(self.post(self.payload(),actor).status_code,403);self.assertEqual(self.counts(),before)
        self.assertIsNotNone(self.context(self.cover).data['purchase_review']['report'])
        self.assertIsNone(self.context(self.viewer).data['purchase_review']['report'])

    def test_history_permission_does_not_grant_review_authority(self):
        self.grant(self.viewer,'can_view_client_interactions');data=self.context(self.viewer).data['purchase_review']
        self.assertIsNotNone(data['report']);self.assertFalse(data['can_manage'])
        self.assertEqual(self.post(self.payload(),self.viewer).status_code,403)

    def test_report_remains_scoped_to_historical_studio_after_transfer(self):
        services.transfer_case(request_id=uuid4(),actor=self.manager,case_id=self.case.pk,expected_revision=self.case.revision,studio_id=self.b.pk,assigned_to_id=None,note='Transferred review')
        self.case.refresh_from_db();self.grant(self.manager,'can_view_client_interactions')
        selected=self.context(self.manager,studio=self.b.pk).data['purchase_review'];self.assertIsNone(selected['report']);self.assertTrue(selected['can_manage'])
        both=self.context(self.manager).data['purchase_review'];self.assertEqual(both['report']['studio']['id'],self.a.pk)
        self.assertEqual(self.context(self.owner,studio=self.a.pk).status_code,404)

    def test_unmatched_historical_report_does_not_reconstruct_scope(self):
        FollowUpCase.objects.filter(pk=self.case.pk).update(purchase_report_note='Legacy report without matching historical provenance.')
        data=self.context().data['purchase_review'];self.assertIsNone(data['report']);self.assertFalse(data['report_details_available'])

    def test_replay_after_resume_is_exactly_once_and_recoverable(self):
        p=self.payload(action='resume',review_date=None,contact_date='2026-11-24')
        first=self.post(p);self.assertEqual(first.status_code,200,first.data);before=self.counts()
        replay=self.post(p);self.assertEqual(replay.status_code,200,replay.data);self.assertTrue(replay.data['replayed']);self.assertEqual(self.counts(),before)
        ack=self.api.get(reverse('crm-purchase-review-request',args=[self.case.pk,p['request_id']]))
        self.assertEqual(ack.status_code,200);self.assertEqual(ack.data['state'],'reviewed');self.assertIn('no-store',ack['Cache-Control'])
        changed=self.post({**p,'note':'Different decision'});self.assertEqual(changed.status_code,409)
        self.assertEqual(self.counts(),before)

    def test_stale_revision_and_revoked_authority_fail_without_writes(self):
        p=self.payload();self.post(self.payload());before=self.counts()
        self.assertEqual(self.post(p).status_code,409);self.assertEqual(self.counts(),before)
        self.revoke(self.owner,'can_contact_clients');self.case.refresh_from_db()
        self.assertFalse(self.context().data['purchase_review']['can_manage'])
        self.assertEqual(self.post(self.payload()).status_code,403)

    def test_receipts_are_actor_scoped_and_current_permission_is_required(self):
        p=self.payload();self.assertEqual(self.post(p).status_code,200)
        self.api.force_authenticate(self.manager)
        self.assertEqual(self.api.get(reverse('crm-purchase-review-request',args=[self.case.pk,p['request_id']])).status_code,202)
        self.revoke(self.owner,'can_contact_clients');self.api.force_authenticate(self.owner)
        self.assertEqual(self.api.get(reverse('crm-purchase-review-request',args=[self.case.pk,p['request_id']])).status_code,403)
        self.assertEqual(self.post(p).status_code,403)

    def test_invalid_dates_fields_and_blank_explanation_are_rejected(self):
        for changes in [{'review_date':'2026-11-20'},{'review_date':None},{'contact_date':'2026-11-23'},{'note':''},{'action':'close'},{'purchase_id':42},{'action':'resume','review_date':None},{'action':'resume','review_date':None,'contact_date':'2026-11-20'}]:
            before=self.counts();response=self.post(self.payload(**changes));self.assertEqual(response.status_code,400,(changes,response.data));self.assertEqual(self.counts(),before)

    def test_open_closed_and_restricted_cases_cannot_use_internal_purchase_review(self):
        services.resume_outreach(request_id=uuid4(),actor=self.owner,case_id=self.case.pk,expected_revision=self.case.revision,contact_date=date(2026,11,22),note='Checked')
        self.case.refresh_from_db();self.assertEqual(self.post(self.payload()).status_code,400)
        services.set_do_not_contact(request_id=uuid4(),actor=self.owner,client_id=self.client.pk,studio_id=self.a.pk,note='Do not call')
        self.case.refresh_from_db();self.assertFalse(self.context().data['purchase_review']['can_manage']);self.assertEqual(self.post(self.payload()).status_code,400)
        services.close_case(request_id=uuid4(),actor=self.manager,case_id=self.case.pk,expected_revision=self.case.revision,outcome='do_not_contact',note='Restriction preserved')
        self.case.refresh_from_db();self.assertEqual(self.post(self.payload(),self.manager).status_code,400)

    def test_selected_scope_and_case_visibility_apply_to_mutations_and_acknowledgements(self):
        p=self.payload();before=self.counts()
        self.assertEqual(self.post(p,studio=self.b.pk).status_code,404);self.assertEqual(self.counts(),before)
        self.assertEqual(self.post(p).status_code,200)
        self.api.force_authenticate(self.owner)
        self.assertEqual(self.api.get(reverse('crm-purchase-review-request',args=[self.case.pk,p['request_id']]),{'studio':self.b.pk}).status_code,404)

    def test_imported_evidence_offers_closure_without_resuming_paused_outreach(self):
        purchase=self.purchase();before=self.counts();data=self.context().data
        self.assertEqual(data['resolution']['state'],'supported');self.assertTrue(data['resolution']['can_review_closure']);self.assertFalse(data['permissions']['can_outbound'])
        self.assertEqual(self.counts(),before)
        self.api.force_authenticate(self.owner)
        result=self.api.post(reverse('crm-case-close',args=[self.case.pk]),{'request_id':str(uuid4()),'expected_revision':self.case.revision,'outcome':'purchased_renewed','purchase_id':purchase.pk},format='json')
        self.assertEqual(result.status_code,200,result.data);self.case.refresh_from_db();self.assertEqual(self.case.status,'closed');self.assertFalse(self.case.activities.filter(status='completed').exists())
