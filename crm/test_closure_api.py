from datetime import date
from uuid import uuid4
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient
from core_data.models import UserAccessProfile
from . import services
from .models import FollowUpActivity,FollowUpAuditEntry,FollowUpCase
from .test_services import WorkflowFixtures


class ClosureApiTests(WorkflowFixtures,TestCase):
    def setUp(self):
        super().setUp();self.case=self.make_case();self.api=APIClient()

    def context(self,actor=None,**params):
        self.api.force_authenticate(actor or self.owner)
        return self.api.get(reverse('crm-contact-context',args=[self.case.pk]),params)

    def payload(self,**changes):
        return {'request_id':str(uuid4()),'expected_revision':self.case.revision,'outcome':'not_interested','note':'Client declines renewal',**changes}

    def close(self,payload,actor=None,**params):
        self.api.force_authenticate(actor or self.owner)
        return self.api.post(reverse('crm-case-close',args=[self.case.pk])+'?'+'&'.join(f'{k}={v}' for k,v in params.items()),payload,format='json')

    def contact(self,actor=None,**changes):
        self.api.force_authenticate(actor or self.owner)
        payload={'request_id':str(uuid4()),'expected_revision':self.case.revision,'channel':'call','direction':'outbound','outcome':'contacted','next_step':'close',
            'activity_id':self.case.activities.get(status='planned').pk,'occurred_at':'2026-11-21T11:00:00Z','notes':'Contact completed',
            'closure_outcome':'not_interested','closure_note':'Client declines',**changes}
        self.last_contact_payload=payload
        return self.api.post(reverse('crm-contact-record',args=[self.case.pk]),payload,format='json')

    def test_close_without_contact_permission_creates_no_fake_interaction(self):
        response=self.close(self.payload(),self.manager);self.assertEqual(response.status_code,200,response.data)
        self.case.refresh_from_db();self.assertEqual(self.case.status,'closed');self.assertEqual(self.case.closure_outcome,'not_interested')
        self.assertFalse(self.case.activities.filter(status='completed').exists());self.assertFalse(self.case.activities.filter(status='planned').exists())
        self.assertFalse(self.context(self.manager).data['closure']['can_close'])

    def test_closure_has_separate_own_other_and_restricted_permissions(self):
        self.assertTrue(self.context().data['closure']['can_close'])
        self.assertFalse(self.context(self.cover).data['closure']['can_close']);self.assertEqual(self.close(self.payload(),self.cover).status_code,403)
        self.revoke(self.owner,'can_close_own_followup_cases');self.assertEqual(self.close(self.payload()).status_code,403)
        services.set_do_not_contact(request_id=uuid4(),actor=self.owner,client_id=self.client.pk,studio_id=self.a.pk,note='Stop')
        self.grant(self.owner,'can_close_own_followup_cases');self.case.refresh_from_db()
        self.assertFalse(self.context().data['closure']['can_close']);self.assertEqual(self.close(self.payload()).status_code,403)
        response=self.close(self.payload(outcome='do_not_contact'),self.manager);self.assertEqual(response.status_code,200,response.data)
        self.assertTrue(self.context(self.manager).data['case']['restriction_active'])

    def test_atomic_interaction_closure_preserves_history_and_removes_queue(self):
        response=self.contact();self.assertEqual(response.status_code,200,response.data)
        self.case.refresh_from_db();self.assertEqual(self.case.status,'closed');self.assertEqual(self.case.activities.filter(status='completed').count(),1)
        retry=self.api.post(reverse('crm-contact-record',args=[self.case.pk]),self.last_contact_payload,format='json')
        self.assertEqual(retry.status_code,200,retry.data);self.assertTrue(retry.data['replayed'])
        self.assertEqual(self.case.activities.filter(status='completed').count(),1);self.assertEqual(self.case.audit_entries.filter(event='closed').count(),1)
        self.api.force_authenticate(self.owner);self.assertEqual(self.api.get(reverse('crm-board')).data['active_total'],0)
        self.assertEqual(self.api.get(reverse('crm-contact-history',args=[self.case.pk])).data['count'],1)

    def test_denied_closure_rolls_back_completed_contact_and_receipt(self):
        self.revoke(self.owner,'can_close_own_followup_cases');before=self.counts()
        self.assertEqual(self.contact().status_code,403);self.assertEqual(self.counts(),before)
        self.grant(self.owner,'can_close_own_followup_cases');self.assertEqual(self.contact(closure_note='').status_code,400);self.assertEqual(self.counts(),before)

    def test_qualified_purchase_evidence_is_scoped_and_money_masked(self):
        good=self.purchase(day=date(2026,11,1));self.purchase(studio=self.b,day=date(2026,11,2))
        response=self.context(studio=self.a.pk);purchases=response.data['closure']['purchases']
        self.assertEqual([p['id'] for p in purchases],[good.pk]);self.assertIsNone(purchases[0]['amount'])
        self.assertEqual(self.close(self.payload(outcome='purchased_renewed',note='',purchase_id=good.pk)).status_code,200)

    def test_membership_followup_cannot_close_using_extra_classes(self):
        # Set up a membership objective; immutable opening context still controls qualification.
        FollowUpCase.objects.filter(pk=self.case.pk).update(primary_reason='not_renewed_inactive',opening_snapshot={'origin_studio_id':self.a.pk,'membership_expiration_date':'2026-10-31'})
        self.case.refresh_from_db();pack=self.purchase();member=self.purchase(option=self.member,activation_date=date(2026,11,1),expiration_date=date(2026,11,30))
        self.assertEqual([p['id'] for p in self.context().data['closure']['purchases']],[member.pk])
        self.assertEqual(self.close(self.payload(outcome='purchased_renewed',purchase_id=pack.pk)).status_code,400)
        self.assertEqual(self.close(self.payload(outcome='purchased_renewed',purchase_id=member.pk)).status_code,200)

    def test_reported_purchase_can_only_close_with_valid_imported_evidence(self):
        good=self.purchase();response=self.contact(outcome='already_bought',closure_outcome='purchased_renewed',closure_note='',purchase_id=good.pk)
        self.assertEqual(response.status_code,200,response.data);self.case.refresh_from_db();self.assertEqual(self.case.closing_purchase_id,good.pk)
        self.assertEqual(self.case.activities.get(status='completed').outcome,'already_bought')

    def test_invalid_purchase_or_unconfirmed_report_saves_neither_part(self):
        bad=self.purchase(option=self.trial);before=self.counts()
        self.assertEqual(self.contact(outcome='already_bought',closure_outcome='purchased_renewed',purchase_id=bad.pk).status_code,400)
        self.assertEqual(self.counts(),before)
        self.assertEqual(self.contact(outcome='already_bought',closure_outcome='not_interested').status_code,400)
        self.assertEqual(self.counts(),before)

    def test_hidden_or_unselected_purchase_cannot_be_injected_even_with_cross_confirmation(self):
        foreign=self.purchase(studio=self.b);self.grant(self.manager,'can_view_cross_studio_confirmation')
        response=self.close(self.payload(outcome='purchased_renewed',purchase_id=foreign.pk),self.manager,studio=self.a.pk)
        self.assertEqual(response.status_code,400);self.assertNotIn(str(foreign.total_amount),str(response.data))
        self.assertEqual(self.close(self.payload(outcome='purchased_renewed',purchase_id=999999),self.manager,studio=self.a.pk).data,response.data)

    def test_same_request_retry_and_recovery_do_not_duplicate_closure(self):
        payload=self.payload();self.close(payload);retry=self.close(payload)
        self.assertEqual(retry.status_code,200,retry.data);self.assertTrue(retry.data['replayed']);self.assertEqual(self.case.audit_entries.filter(event='closed').count(),1)
        receipt=self.api.get(reverse('crm-close-request',args=[self.case.pk,payload['request_id']]));self.assertEqual(receipt.status_code,200)
        self.assertEqual(self.close({**payload,'note':'Changed input'}).status_code,409)
        self.api.force_authenticate(self.manager);self.assertEqual(self.api.get(reverse('crm-close-request',args=[self.case.pk,payload['request_id']])).status_code,202)

    def test_stale_revision_and_revoked_grants_fail_without_closing(self):
        payload=self.payload();services.assign_case(request_id=uuid4(),actor=self.manager,case_id=self.case.pk,expected_revision=self.case.revision,assigned_to_id=self.owner.pk)
        self.assertEqual(self.close(payload).status_code,409);self.case.refresh_from_db();self.assertEqual(self.case.status,'open')
        self.revoke(self.owner,'can_close_own_followup_cases');self.assertEqual(self.close(self.payload()).status_code,403)
        UserAccessProfile.objects.get(user=self.owner).allowed_studios.clear();self.assertEqual(self.close(self.payload()).status_code,404)

    def test_explicit_outcome_and_explanation_are_required_and_fields_strict(self):
        for changes in [{'note':''},{'outcome':'unknown'},{'actor_id':self.manager.pk},{'outcome':'do_not_contact'},{'outcome':'purchased_renewed'}]:
            self.assertEqual(self.close(self.payload(**changes)).status_code,400,changes)
        self.assertEqual(self.case.status,'open')
