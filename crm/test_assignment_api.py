from uuid import uuid4
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient
from core_data.models import UserAccessProfile
from .models import FollowUpAuditEntry,WorkflowReceipt
from .test_services import WorkflowFixtures
from . import services


class AssignmentApiTests(WorkflowFixtures,TestCase):
    def setUp(self):
        super().setUp();self.api=APIClient();self.case=self.make_case(assigned=False)

    def context(self,actor=None,**scope):
        self.api.force_authenticate(actor or self.manager)
        return self.api.get(reverse('crm-assignment-context',args=[self.case.pk]),scope)

    def payload(self,action='assign',**changes):
        data={'request_id':str(uuid4()),'expected_revision':self.case.revision,'action':action}
        if action=='assign':data.update(assigned_to_id=self.owner.pk,note='Review assignment')
        return {**data,**changes}

    def post(self,data,actor=None,**scope):
        self.api.force_authenticate(actor or self.manager)
        return self.api.post(reverse('crm-assignment',args=[self.case.pk])+('?'+'&'.join(f'{k}={v}' for k,v in scope.items()) if scope else ''),data,format='json')

    def test_context_excludes_non_contact_users_and_scope_is_enforced(self):
        response=self.context();self.assertEqual(response.status_code,200,response.data)
        self.assertTrue(response.data['can_assign']);self.assertFalse(response.data['can_claim'])
        self.assertEqual({r['id'] for r in response.data['assignees']},{self.owner.pk,self.cover.pk})
        self.assertEqual(self.context(studio=self.b.pk).status_code,404)
        self.assertEqual(self.context(self.viewer).data['assignees'],[])
        self.assertEqual(response['Cache-Control'],'private, no-store')

    def test_claim_syncs_plan_and_same_request_does_not_duplicate_audit(self):
        self.assertTrue(self.context(self.owner).data['can_claim'])
        payload=self.payload('claim');response=self.post(payload,self.owner)
        self.assertEqual(response.status_code,200,response.data);self.assertTrue(response.data['can_open'])
        self.case.refresh_from_db();self.assertEqual(self.case.assigned_to_id,self.owner.pk)
        self.assertEqual(self.case.activities.get(status='planned').assigned_to_id,self.owner.pk)
        self.assertEqual(self.post(payload,self.owner).status_code,200)
        self.assertEqual(FollowUpAuditEntry.objects.filter(event='claimed').count(),1)

    def test_reassign_unassign_and_pending_schedule_preserved(self):
        response=self.post(self.payload());self.assertEqual(response.status_code,200,response.data)
        self.case.refresh_from_db();plan=self.case.activities.get(status='planned');day=plan.scheduled_date
        response=self.post(self.payload(assigned_to_id=None));self.assertEqual(response.status_code,200,response.data)
        plan.refresh_from_db();self.assertIsNone(plan.assigned_to_id);self.assertEqual(plan.scheduled_date,day)

    def test_stale_revision_conflicts_and_does_not_overwrite(self):
        stale=self.payload();self.post(self.payload(assigned_to_id=self.cover.pk))
        response=self.post(stale);self.assertEqual(response.status_code,409,response.data)
        self.case.refresh_from_db();self.assertEqual(self.case.assigned_to_id,self.cover.pk)

    def test_claim_assigned_case_conflicts(self):
        self.post(self.payload());self.grant(self.cover,'can_claim_followup_cases')
        self.case.refresh_from_db();response=self.post(self.payload('claim'),self.cover)
        self.assertEqual(response.status_code,409,response.data)

    def test_read_permission_does_not_grant_mutation_or_employee_directory(self):
        self.assertFalse(self.context(self.viewer).data['can_assign'])
        self.assertEqual(self.post(self.payload(),self.viewer).status_code,403)
        self.assertEqual(self.post(self.payload('claim'),self.viewer).status_code,403)

    def test_ineligible_owner_warning_and_revoked_target_rejected(self):
        self.post(self.payload());self.owner.is_active=False;self.owner.save()
        self.assertFalse(self.context().data['owner_eligible'])
        self.case.refresh_from_db();response=self.post(self.payload())
        self.assertEqual(response.status_code,400,response.data)
        self.assertNotIn(self.owner.pk,[r['id'] for r in self.context().data['assignees']])

    def test_lost_studio_or_contact_permission_is_ineligible(self):
        self.post(self.payload());UserAccessProfile.objects.get(user=self.owner).allowed_studios.clear()
        self.assertFalse(self.context().data['owner_eligible'])
        self.case.refresh_from_db();self.assertEqual(self.post(self.payload()).status_code,400)
        self.revoke(self.cover,'can_contact_clients')
        self.assertEqual(self.context().data['assignees'],[])

    def test_assigned_away_without_other_visibility_has_only_generic_receipt(self):
        self.revoke(self.manager,'can_view_other_cases');payload=self.payload()
        response=self.post(payload);self.assertEqual(response.status_code,200,response.data)
        self.assertFalse(response.data['can_open']);self.assertIsNone(response.data['case_id'])
        self.assertEqual(self.context().status_code,404)
        retry=self.post(payload);self.assertEqual(retry.status_code,200,retry.data);self.assertTrue(retry.data['replayed'])
        recovered=self.api.get(reverse('crm-assignment-request',args=[self.case.pk,payload['request_id']]))
        self.assertEqual(recovered.status_code,200);self.assertFalse(recovered.data['can_open'])
        self.assertNotIn(self.owner.email,str(recovered.data))

    def test_receipt_actor_scope_payload_mismatch_and_revoked_permissions(self):
        payload=self.payload();self.post(payload)
        self.assertEqual(self.post({**payload,'assigned_to_id':self.cover.pk}).status_code,409)
        self.api.force_authenticate(self.cover)
        self.assertEqual(self.api.get(reverse('crm-assignment-request',args=[self.case.pk,payload['request_id']])).status_code,202)
        self.revoke(self.manager,'can_assign_followup_cases');self.assertEqual(self.post(payload).status_code,403)

    def test_scope_and_strict_fields_cannot_be_forged(self):
        self.assertEqual(self.post(self.payload(),studio=self.b.pk).status_code,404)
        self.assertEqual(self.post(self.payload(actor_id=self.owner.pk)).status_code,400)
        self.assertEqual(self.post(self.payload('claim',assigned_to_id=self.owner.pk),self.owner).status_code,400)
        data=self.payload();del data['assigned_to_id'];self.assertEqual(self.post(data).status_code,400)
        self.assertEqual(self.post(self.payload(expected_revision=0)).status_code,400)

    def test_closed_case_has_no_actions_and_no_write(self):
        services.close_case(request_id=uuid4(),actor=self.manager,case_id=self.case.pk,expected_revision=self.case.revision,
            outcome='not_interested',note='Not interested')
        self.assertFalse(self.context().data['can_assign']);self.assertFalse(self.context(self.owner).data['can_claim'])
        self.case.refresh_from_db();self.assertEqual(self.post(self.payload()).status_code,400)
