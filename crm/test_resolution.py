from datetime import date
from uuid import uuid4
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient
from core_data.models import ServicePurchase
from . import services
from .models import FollowUpCase
from .test_services import WorkflowFixtures


class ResolutionTests(WorkflowFixtures,TestCase):
    def setUp(self):
        super().setUp();self.case=self.make_case();self.api=APIClient()

    def get(self,actor=None,**params):
        self.api.force_authenticate(actor or self.manager)
        return self.api.get(reverse('crm-contact-context',args=[self.case.pk]),params)

    def objective(self,reason,snapshot):
        FollowUpCase.objects.filter(pk=self.case.pk).update(primary_reason=reason,opening_month=date(2026,11,1),opening_snapshot={'schema_version':1,'origin_studio_id':self.a.pk,**snapshot})
        self.case.refresh_from_db()

    def test_paid_purchase_after_trial_supports_manual_review_without_writes(self):
        purchase=self.purchase();before=self.counts();response=self.get(studio=self.a.pk);data=response.data['resolution']
        self.assertEqual(data['state'],'supported');self.assertEqual(data['objective'],'trial');self.assertEqual(data['suggested_purchase_id'],purchase.pk)
        self.assertTrue(data['can_review_closure']);self.assertFalse(data['automatic_closure']);self.assertIsNone(data['evidence'][0]['amount'])
        self.assertEqual(self.counts(),before);self.case.refresh_from_db();self.assertEqual(self.case.status,'open')

    def test_reader_without_closure_permission_sees_visible_evidence_but_no_action(self):
        purchase=self.purchase();data=self.get(self.viewer,studio=self.a.pk).data['resolution']
        self.assertEqual(data['state'],'supported');self.assertEqual(data['evidence'][0]['id'],purchase.pk)
        self.assertFalse(data['can_review_closure']);self.assertIsNone(data['suggested_purchase_id'])
        self.assertFalse(self.get(self.viewer).data['closure']['can_close'])

    def test_membership_requires_new_extended_tracked_coverage_not_extra_classes(self):
        old=self.purchase(option=self.member,day=date(2026,10,1),activation_date=date(2026,10,1),expiration_date=date(2026,10,31))
        self.objective('not_renewed_inactive',{'source_membership_purchase_id':old.pk,'membership_expiration_date':'2026-10-31'})
        pack=self.purchase();data=self.get().data['resolution']
        self.assertEqual(data['reason'],'extra_classes_not_renewal');self.assertEqual(data['state'],'not_supported');self.assertEqual(data['evidence'][0]['id'],pack.pk)
        renewal=self.purchase(option=self.member,activation_date=date(2026,11,1),expiration_date=date(2026,11,30))
        self.assertEqual(self.get().data['resolution']['suggested_purchase_id'],renewal.pk)

    def test_expired_or_future_starting_coverage_requires_review_even_if_manual_closure_rule_allows_it(self):
        old=self.purchase(option=self.member,day=date(2026,10,1),activation_date=date(2026,10,1),expiration_date=date(2026,10,31))
        self.objective('not_renewed_inactive',{'source_membership_purchase_id':old.pk,'membership_expiration_date':'2026-10-31'})
        renewal=self.purchase(option=self.member,activation_date=date(2026,11,1),expiration_date=date(2026,11,15))
        data=self.get().data['resolution'];self.assertEqual(data['state'],'needs_review');self.assertEqual(data['reason'],'expired_option')
        self.assertFalse(data['can_review_closure']);self.assertIn(renewal.pk,[p['id'] for p in self.get().data['closure']['purchases']])
        ServicePurchase.objects.filter(pk=renewal.pk).update(activation_date=date(2026,12,1),expiration_date=date(2026,12,31))
        self.assertEqual(self.get().data['resolution']['reason'],'future_start')

    def test_nonmember_needs_later_evidence_not_the_original_or_same_date_reference(self):
        old=self.purchase(day=date(2026,11,1))
        self.objective('abandoned_non_member',{'latest_non_trial_purchase_id':old.pk,'latest_non_trial_purchase_date':'2026-11-01'})
        self.assertEqual(self.get().data['resolution']['state'],'not_supported')
        same=self.purchase(day=date(2026,11,1));data=self.get().data['resolution'];self.assertEqual(data['reason'],'reference_date_not_later');self.assertFalse(data['can_review_closure'])
        later=self.purchase(day=date(2026,11,2));self.assertEqual(self.get().data['resolution']['suggested_purchase_id'],later.pk)

    def test_hidden_or_unselected_purchase_is_not_a_resolution_or_presence_oracle(self):
        hidden=self.purchase(studio=self.b);self.grant(self.manager,'can_view_cross_studio_confirmation')
        selected=self.get(studio=self.a.pk).data['resolution'];self.assertEqual(selected['state'],'not_supported');self.assertEqual(selected['evidence'],[])
        self.assertNotIn(str(hidden.pk),str(selected))
        self.assertEqual(self.get().data['resolution']['state'],'supported')
        self.assertEqual(self.get(self.owner).data['resolution']['state'],'not_supported')

    def test_hidden_opening_reference_suppresses_objective_and_suggestion(self):
        services.transfer_case(request_id=uuid4(),actor=self.manager,case_id=self.case.pk,expected_revision=self.case.revision,studio_id=self.b.pk,assigned_to_id=None,note='Transfer')
        self.purchase(studio=self.b)
        data=self.get(studio=self.b.pk).data['resolution'];self.assertEqual(data['reason'],'opening_unavailable')
        self.assertIsNone(data['objective']);self.assertEqual(data['evidence'],[]);self.assertFalse(data['can_review_closure'])
        self.assertEqual(self.get().data['resolution']['state'],'supported')

    def test_no_purchase_and_attendance_or_month_change_alone_never_support_closure(self):
        data=self.get().data;self.assertEqual(data['comparison']['state'],'different_category')
        self.assertEqual(data['resolution']['state'],'not_supported');self.assertFalse(data['resolution']['can_review_closure'])

    def test_trial_option_free_trial_conversion_and_future_sale_are_not_supported(self):
        self.purchase(option=self.trial);self.assertEqual(self.get().data['resolution']['reason'],'trial_only')
        free=self.purchase();ServicePurchase.objects.filter(pk=free.pk).update(total_amount=0)
        self.assertNotEqual(self.get().data['resolution']['state'],'supported')
        future=self.purchase(day=date(2026,11,22));self.assertEqual(self.get().data['resolution']['reason'],'future_record')

    def test_conflicting_reversal_records_suppress_confident_suggestion(self):
        self.purchase(day=date(2026,11,1));reversal=self.purchase(day=date(2026,11,2));ServicePurchase.objects.filter(pk=reversal.pk).update(quantity=-1,total_amount=-100)
        data=self.get().data['resolution'];self.assertEqual(data['state'],'needs_review');self.assertEqual(data['reason'],'conflicting_records')
        self.assertIsNone(data['suggested_purchase_id'])

    def test_incomplete_or_invalid_reference_and_other_objective_require_review(self):
        self.purchase();self.objective('trial',{'trial_attendance_date':'invalid'})
        self.assertEqual(self.get().status_code,200);self.assertEqual(self.get().data['resolution']['reason'],'reference_incomplete')
        self.objective('other',{});self.assertEqual(self.get().data['resolution']['reason'],'manual_objective')
        self.objective('not_renewed_inactive',{'source_membership_purchase_id':1,'membership_expiration_date':None})
        self.assertEqual(self.get().data['resolution']['reason'],'reference_incomplete')

    def test_restricted_and_closed_cases_have_no_purchase_resolution_action(self):
        self.purchase();services.set_do_not_contact(request_id=uuid4(),actor=self.owner,client_id=self.client.pk,studio_id=self.a.pk,note='Stop')
        data=self.get().data['resolution'];self.assertEqual(data['state'],'restricted');self.assertFalse(data['can_review_closure'])
        self.case.refresh_from_db();services.close_case(request_id=uuid4(),actor=self.manager,case_id=self.case.pk,expected_revision=self.case.revision,outcome='do_not_contact',note='Reviewed')
        self.assertEqual(self.get().data['resolution']['state'],'closed')

    def test_corrected_source_is_revalidated_by_final_closure_and_no_attempt_is_created(self):
        purchase=self.purchase();suggestion=self.get().data['resolution'];self.assertTrue(suggestion['can_review_closure'])
        ServicePurchase.objects.filter(pk=purchase.pk).update(quantity=-1,total_amount=-100)
        self.api.force_authenticate(self.manager)
        response=self.api.post(reverse('crm-case-close',args=[self.case.pk]),{'request_id':str(uuid4()),'expected_revision':self.case.revision,'outcome':'purchased_renewed','purchase_id':purchase.pk},format='json')
        self.assertEqual(response.status_code,400);self.case.refresh_from_db();self.assertEqual(self.case.status,'open')
        self.assertFalse(self.case.activities.filter(status='completed').exists());self.assertEqual(self.get().data['resolution']['reason'],'conflicting_records')

    def test_current_money_permission_is_required_for_amounts(self):
        self.purchase();self.assertIsNone(self.get().data['resolution']['evidence'][0]['amount'])
        self.grant(self.manager,'can_view_money');self.assertEqual(self.get().data['resolution']['evidence'][0]['amount'],'100.00')

    def test_bounded_incomplete_scan_does_not_claim_no_qualifying_purchase(self):
        from .resolution import resolution_context
        from types import SimpleNamespace
        req=SimpleNamespace(user=self.manager,query_params={})
        data=resolution_context(req,self.case,{'opening_context_available':True,'restriction_active':False},[],{'can_close':True,'outcomes':[],'purchases':[]},date(2026,11,21),limited=True)
        self.assertEqual(data['reason'],'recent_history_only');self.assertEqual(data['state'],'needs_review')
