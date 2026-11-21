from datetime import date
from uuid import uuid4
from unittest.mock import patch

from django.core import signing
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from core_data.models import AttendanceVisit,Client,UserAccessProfile
from .models import FollowUpCase,FollowUpActivity,FollowUpAuditEntry,WorkflowReceipt
from .test_services import WorkflowFixtures,READ
from . import services


class CaseCreationApiTests(WorkflowFixtures,TestCase):
    def setUp(self):
        super().setUp();self.api=APIClient();self.api.force_authenticate(self.manager)

    def context(self,actor=None,**params):
        self.api.force_authenticate(actor or self.manager)
        return self.api.get(reverse('crm-creation-context',args=[self.client.pk]),{'month':'2026-10','studio':self.a.pk,**params})

    def payload(self,context=None,**overrides):
        context=context or self.context().data
        return dict(request_id=str(uuid4()),client_id=self.client.pk,studio_id=context['selected_studio'],opening_month='2026-10',
            preview_token=context['preview']['token'],contact_date='2026-11-22',contact_time=None,assigned_to_id=None,note='',**overrides)

    def post(self,payload,actor=None):
        self.api.force_authenticate(actor or self.manager)
        return self.api.post(reverse('crm-case-create'),payload,format='json')

    def test_preview_has_derived_reason_latest_facts_and_only_eligible_assignees(self):
        response=self.context();self.assertEqual(response.status_code,200,response.data)
        self.assertEqual(response.data['preview']['reason'],'trial');self.assertTrue(response.data['preview']['historical'])
        ids=[user['id'] for user in response.data['assignees']]
        self.assertIn(self.owner.pk,ids);self.assertIn(self.cover.pk,ids);self.assertNotIn(self.manager.pk,ids)
        self.assertFalse(response.data['can_view_money']);self.assertNotIn('opening_snapshot',str(response.data))
        self.assertEqual(response['Cache-Control'],'private, no-store')

    def test_create_and_same_request_retry_return_one_case_and_first_plan(self):
        payload=self.payload();created=self.post(payload);self.assertEqual(created.status_code,201,created.data)
        self.assertTrue(created.data['can_open']);self.assertEqual(created.data['state'],'created')
        retry=self.post(payload);self.assertEqual(retry.status_code,200,retry.data);self.assertTrue(retry.data['replayed'])
        self.assertEqual(FollowUpCase.objects.count(),1);self.assertEqual(FollowUpActivity.objects.count(),1)
        self.assertEqual(FollowUpAuditEntry.objects.count(),2);self.assertEqual(WorkflowReceipt.objects.count(),1)

    def test_confirmation_does_not_grant_read_access_to_assigned_colleague_case(self):
        self.revoke(self.manager,'can_view_other_cases')
        payload=self.payload();payload['assigned_to_id']=self.owner.pk
        first=self.post(payload);self.assertEqual(first.status_code,201,first.data)
        self.assertFalse(first.data['can_open']);self.assertIsNone(first.data['case_id'])
        retry=self.post(payload);self.assertEqual(retry.status_code,200,retry.data);self.assertFalse(retry.data['can_open'])
        result=self.api.get(reverse('crm-creation-request',args=[payload['request_id']]))
        self.assertEqual(result.status_code,200);self.assertFalse(result.data['can_open'])
        self.assertNotIn(self.owner.email,str(result.data))

    def test_recovery_is_actor_scoped_and_unknown_request_is_unconfirmed_not_false_failure(self):
        payload=self.payload();self.post(payload)
        response=self.api.get(reverse('crm-creation-request',args=[uuid4()]))
        self.assertEqual(response.status_code,202);self.assertEqual(response.data,{'state':'unconfirmed'})
        self.grant(self.owner,'can_view_client_dashboard','can_create_followup_cases')
        self.api.force_authenticate(self.owner)
        response=self.api.get(reverse('crm-creation-request',args=[payload['request_id']]))
        self.assertEqual(response.status_code,202);self.assertNotIn('case_id',response.data)

    def test_changed_context_between_preview_and_save_is_not_silently_accepted(self):
        payload=self.payload()
        AttendanceVisit.objects.create(site=self.site,visit_studio=self.a,client=self.client,pricing_option=self.pack,
            visit_date=date(2026,10,10),visit_time_raw='09:00',natural_key='changed-preview',current_row_hash='changed-preview')
        response=self.post(payload);self.assertEqual(response.status_code,409,response.data)
        self.assertEqual(response.data['code'],'preview_changed');self.assertFalse(FollowUpCase.objects.exists())
        self.assertFalse(WorkflowReceipt.objects.exists())

    def test_expired_preview_needs_refresh_but_successful_retry_survives_expiry(self):
        payload=self.payload()
        with patch('crm.creation.signing.loads',side_effect=signing.SignatureExpired()):
            response=self.post(payload)
        self.assertEqual(response.status_code,409);self.assertEqual(response.data['code'],'preview_expired')
        self.assertFalse(FollowUpCase.objects.exists())
        self.assertEqual(self.post(payload).status_code,201)
        with patch('crm.creation.signing.loads',side_effect=signing.SignatureExpired()):
            retry=self.post(payload)
        self.assertEqual(retry.status_code,200)

    def test_forged_preview_and_injected_ownership_or_reason_fields_are_rejected(self):
        payload=self.payload();payload['preview_token']='forged'
        self.assertEqual(self.post(payload).status_code,400)
        payload=self.payload();payload['primary_reason']='retained_member';payload['actor']=self.owner.pk
        response=self.post(payload);self.assertEqual(response.status_code,400)
        self.assertFalse(FollowUpCase.objects.exists())

    def test_read_only_user_cannot_preview_or_post_and_studio_scope_cannot_be_forged(self):
        self.assertEqual(self.context(self.viewer).status_code,403)
        payload=self.payload();self.assertEqual(self.post(payload,self.viewer).status_code,403)
        self.assertEqual(self.context(studio=self.hidden.pk).status_code,404)
        payload['studio_id']=self.hidden.pk;self.assertEqual(self.post(payload).status_code,404)

    def test_active_hidden_case_blocks_creation_without_owner_or_case_id(self):
        case=self.make_case();self.revoke(self.manager,'can_view_other_cases')
        context=self.context().data;self.assertEqual(context['blocked'],'active_case_exists')
        self.assertIsNone(context['existing_follow_up']['case']);self.assertIsNone(context['preview'])
        self.assertNotIn(self.owner.email,str(context))

    def test_optout_after_preview_blocks_save(self):
        payload=self.payload()
        services.set_do_not_contact(request_id=uuid4(),actor=self.owner,client_id=self.client.pk,studio_id=self.a.pk,note='Stop outreach')
        response=self.post(payload);self.assertEqual(response.status_code,400)
        self.assertFalse(FollowUpCase.objects.exists())
        self.assertEqual(self.context().data['blocked'],'contact_restricted')

    def test_creator_without_assignment_or_claim_permission_must_leave_unassigned(self):
        creator=self.user('api-creator',READ+['can_view_client_dashboard','can_create_followup_cases'],[self.a])
        context=self.context(creator).data
        self.assertFalse(context['can_assign']);self.assertFalse(context['can_self_claim']);self.assertEqual(context['assignees'],[])
        payload=self.payload(context);payload['assigned_to_id']=creator.pk
        self.assertEqual(self.post(payload,creator).status_code,403)
        payload['assigned_to_id']=None;payload['request_id']=str(uuid4())
        self.assertEqual(self.post(payload,creator).status_code,201)
        self.assertIsNone(FollowUpCase.objects.get().assigned_to_id)

    def test_eligible_self_claim_is_separate_from_assigning_others(self):
        self.grant(self.owner,'can_view_client_dashboard','can_create_followup_cases')
        context=self.context(self.owner).data;self.assertTrue(context['can_self_claim'])
        self.assertEqual([u['id'] for u in context['assignees']],[self.owner.pk])
        payload=self.payload(context);payload['assigned_to_id']=self.owner.pk
        self.assertEqual(self.post(payload,self.owner).status_code,201)

    def test_recipient_revocation_after_preview_is_checked_again(self):
        payload=self.payload();payload['assigned_to_id']=self.owner.pk
        self.revoke(self.owner,'can_contact_clients')
        response=self.post(payload);self.assertEqual(response.status_code,400)
        self.assertFalse(FollowUpCase.objects.exists())

    def test_context_only_offers_authorized_relevant_studios_and_recomputes_selected_studio(self):
        AttendanceVisit.objects.create(site=self.site,visit_studio=self.b,client=self.client,pricing_option=self.pack,
            visit_date=date(2026,10,10),visit_time_raw='10:00',natural_key='context-b',current_row_hash='context-b')
        context=self.context(studio='').data
        self.assertEqual(set(s['id'] for s in context['studios']),{self.a.pk,self.b.pk});self.assertIsNone(context['selected_studio'])
        selected=self.context(studio=self.b.pk).data
        self.assertEqual(selected['preview']['reason'],'returning_other_non_member')

    def test_other_reason_requires_explanation_and_failed_fields_leave_no_case_or_receipt(self):
        context=self.context(month='2026-09').data;self.assertEqual(context['preview']['reason'],'other')
        payload=self.payload(context);payload['opening_month']='2026-09'
        response=self.post(payload);self.assertEqual(response.status_code,400)
        self.assertFalse(WorkflowReceipt.objects.exists())
        payload['note']='Requested check-in';self.assertEqual(self.post(payload).status_code,201)

    def test_latest_purchase_amounts_are_masked_and_later_information_is_explicit(self):
        self.purchase()
        context=self.context().data;self.assertTrue(context['preview']['newer_purchase'])
        self.assertIsNone(context['preview']['latest_purchase']['amount'])
        self.grant(self.manager,'can_view_money')
        self.assertEqual(self.context().data['preview']['latest_purchase']['amount'],100)
