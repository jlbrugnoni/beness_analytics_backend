from datetime import date, datetime, time, timezone as dt_timezone
from unittest.mock import patch

from django.test import TestCase
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from core_data.models import AttendanceVisit, Client, CustomUser, PricingOption, ServicePurchase, Site, Studio, UserAccessProfile
from .access import eligible_assignees, visible_activities, visible_cases
from .models import ClientContactRestriction, FollowUpActivity, FollowUpAuditEntry, FollowUpCase, WorkflowReceipt
from . import services as services
from types import SimpleNamespace
from uuid import uuid4


def _observed_action(function):
    def call(**kwargs):
        kwargs.setdefault('request_id', uuid4())
        if 'case_id' in kwargs and 'expected_revision' not in kwargs:
            case=FollowUpCase.objects.filter(pk=kwargs['case_id']).first() if type(kwargs['case_id']) is int and 0 < kwargs['case_id'] < 2**63 else None
            kwargs['expected_revision']=case.revision if case else 1
        if function.__name__=='remove_do_not_contact':
            restriction=ClientContactRestriction.objects.filter(client_id=kwargs['client_id'],removed_at__isnull=True).first()
            kwargs.setdefault('restriction_id',restriction.pk if restriction else 1)
            kwargs.setdefault('expected_revision',restriction.revision if restriction else 1)
        return function(**kwargs)
    return call


# Older semantic scenarios use freshly observed test state; strict request-contract
# and stale-screen tests exercise the real module directly in test_integrity.py.
work=SimpleNamespace(**{name:_observed_action(value) if callable(value) and hasattr(value,'__wrapped__') else value
    for name,value in vars(services).items() if not name.startswith('_')})


READ=['can_view_client_profiles','can_view_followup_cases']
CONTACT=READ+['can_view_client_interactions','can_contact_clients']
MANAGER=READ+['can_view_client_dashboard','can_create_followup_cases','can_view_other_cases','can_assign_followup_cases',
    'can_transfer_followup_cases','can_manage_other_case_activities','can_close_other_followup_cases',
    'can_close_own_followup_cases','can_reopen_followup_cases','can_close_do_not_contact_cases','can_remove_do_not_contact']


class WorkflowFixtures:
    def setUp(self):
        self.site=Site.objects.create(name='Workflow test',country_code='ES')
        self.other_site=Site.objects.create(name='Foreign site',country_code='DO')
        self.a=Studio.objects.create(site=self.site,name='A')
        self.b=Studio.objects.create(site=self.site,name='B')
        self.hidden=Studio.objects.create(site=self.site,name='Hidden')
        self.foreign=Studio.objects.create(site=self.other_site,name='Foreign')
        self.manager=self.user('coordinator',MANAGER,[self.a,self.b])
        self.owner=self.user('owner',CONTACT+['can_claim_followup_cases','can_close_own_followup_cases'],[self.a])
        self.cover=self.user('cover',CONTACT+['can_view_other_cases','can_record_other_case_interactions'],[self.a])
        self.viewer=self.user('viewer',READ+['can_view_other_cases'],[self.a])
        self.trial=PricingOption.objects.create(site=self.site,name='Trial',is_trial_class=True)
        self.pack=PricingOption.objects.create(site=self.site,name='Class pack')
        self.member=PricingOption.objects.create(site=self.site,name='Membership',track_retention=True)
        self.client=Client.objects.create(site=self.site,name='Synthetic trial client',mindbody_id='service-client')
        AttendanceVisit.objects.create(site=self.site,visit_studio=self.a,client=self.client,pricing_option=self.trial,
            visit_date=date(2026,10,3),visit_time_raw='10:00',natural_key='service-trial',current_row_hash='service-trial')
        self.clock=patch('crm.services.timezone.now',return_value=datetime(2026,11,21,12,tzinfo=dt_timezone.utc));self.clock.start();self.addCleanup(self.clock.stop)
        self.local=patch('crm.services.local_date',return_value=date(2026,11,21));self.local.start();self.addCleanup(self.local.stop)

    def user(self,name,flags,studios):
        user=CustomUser.objects.create_user(email=f'{name}@workflow.test',password=None)
        profile=UserAccessProfile.objects.get_or_create(user=user)[0]
        for flag in flags:setattr(profile,flag,True)
        profile.save();profile.allowed_studios.set(studios)
        return user

    def grant(self,user,*flags):
        profile=UserAccessProfile.objects.get(user=user)
        for flag in flags:setattr(profile,flag,True)
        profile.save()

    def revoke(self,user,*flags):
        profile=UserAccessProfile.objects.get(user=user)
        for flag in flags:setattr(profile,flag,False)
        profile.save()

    def make_case(self,assigned=True,**kwargs):
        return work.create_case(actor=self.manager,client_id=self.client.pk,studio_id=self.a.pk,
            opening_month='2026-10-01',contact_date='2026-11-22',assigned_to_id=self.owner.pk if assigned else None,**kwargs)

    def purchase(self,studio=None,option=None,day=date(2026,11,1),**kwargs):
        key=f'service-purchase-{ServicePurchase.objects.count()}'
        return ServicePurchase.objects.create(site=self.site,studio=studio or self.a,client=self.client,
            pricing_option=option or self.pack,sale_date=day,quantity=1,total_amount=100,natural_key=key,current_row_hash=key,**kwargs)

    def record(self,case,**kwargs):
        return work.record_contact(**{'actor':self.owner,'case_id':case.pk,'channel':'call','direction':'outbound','outcome':'no_answer',
            'activity_id':case.activities.get(status='planned').pk,'next_step':'schedule','contact_date':'2026-11-25',**kwargs})

    def counts(self):
        return [model.objects.count() for model in (FollowUpCase,FollowUpActivity,FollowUpAuditEntry,ClientContactRestriction,WorkflowReceipt)]



class WorkflowTests(WorkflowFixtures,TestCase):
    def test_create_derives_reason_and_whitelisted_snapshot_and_first_plan(self):
        case=self.make_case()
        self.assertEqual(case.primary_reason,'trial')
        self.assertEqual(case.opening_snapshot['trial_attendance_date'],'2026-10-03')
        self.assertNotIn('amount',str(case.opening_snapshot));self.assertNotIn('phone',case.opening_snapshot)
        self.assertEqual(case.assigned_to,self.owner)
        self.assertEqual(case.activities.get().scheduled_date,date(2026,11,22))
        self.assertEqual(list(case.audit_entries.values_list('event',flat=True)),['created','scheduled'])

    def test_creator_does_not_get_implicit_self_assignment(self):
        creator=self.user('creator',READ+['can_view_client_dashboard','can_create_followup_cases'],[self.a])
        with self.assertRaises(PermissionDenied):work.create_case(actor=creator,client_id=self.client.pk,studio_id=self.a.pk,opening_month='2026-10-01',contact_date='2026-11-22',assigned_to_id=creator.pk)
        case=work.create_case(actor=creator,client_id=self.client.pk,studio_id=self.a.pk,opening_month='2026-10-01',contact_date='2026-11-22')
        self.assertIsNone(case.assigned_to)

    def test_creation_rolls_back_case_and_audit_if_first_date_is_missing(self):
        before=self.counts()
        with self.assertRaises(ValidationError):work.create_case(actor=self.manager,client_id=self.client.pk,studio_id=self.a.pk,opening_month='2026-10-01',contact_date=None)
        self.assertEqual(self.counts(),before)

    def test_duplicate_and_invalid_month_scope_are_denied(self):
        self.make_case()
        with self.assertRaises(work.Conflict):self.make_case()
        with self.assertRaises(NotFound):work.create_case(actor=self.manager,client_id=self.client.pk,studio_id=self.hidden.pk,opening_month='2026-10-01',contact_date='2026-11-22')
        with self.assertRaises(ValidationError):work.create_case(actor=self.manager,client_id=self.client.pk,studio_id=self.a.pk,opening_month='2026-12-01',contact_date='2026-11-22')
        with self.assertRaises(ValidationError):work.create_case(actor=self.manager,client_id=self.client.pk,studio_id=self.a.pk,opening_month='2026-10-02',contact_date='2026-11-22')

    def test_claim_only_unassigned_and_current_contact_eligibility(self):
        case=self.make_case(assigned=False)
        claimed=work.claim_case(actor=self.owner,case_id=case.pk)
        self.assertEqual(claimed.assigned_to,self.owner)
        self.assertEqual(claimed.activities.get().assigned_to,self.owner)
        with self.assertRaises(work.Conflict):work.claim_case(actor=self.owner,case_id=case.pk)
        self.assertEqual(claimed.activities.get().scheduled_date,date(2026,11,22))

    def test_assignee_picker_excludes_read_only_and_out_of_scope_users(self):
        self.user('hidden-contact',CONTACT,[self.hidden])
        ids=[u.pk for u in eligible_assignees(self.manager,self.a.pk)]
        self.assertIn(self.owner.pk,ids);self.assertIn(self.cover.pk,ids)
        self.assertNotIn(self.manager.pk,ids);self.assertNotIn(self.viewer.pk,ids)
        with self.assertRaises(PermissionDenied):eligible_assignees(self.owner,self.a.pk)
        case=self.make_case(assigned=False)
        for target in (self.manager,self.viewer):
            with self.assertRaises(ValidationError):work.assign_case(actor=self.manager,case_id=case.pk,assigned_to_id=target.pk)
        self.owner.is_active=False;self.owner.save()
        with self.assertRaises(ValidationError):work.assign_case(actor=self.manager,case_id=case.pk,assigned_to_id=self.owner.pk)

    def test_assignment_preserves_plan_date_and_completed_history(self):
        case=self.make_case();self.record(case)
        original=case.activities.get(status='completed')
        case=work.assign_case(actor=self.manager,case_id=case.pk,assigned_to_id=self.cover.pk)
        self.assertEqual(case.activities.get(status='planned').assigned_to,self.cover)
        self.assertEqual(case.activities.get(status='planned').scheduled_date,date(2026,11,25))
        original.refresh_from_db();self.assertEqual(original.performed_by,self.owner)

    def test_transfer_rechecks_both_scopes_and_recipient_without_silent_timing_change(self):
        case=self.make_case();plan=case.activities.get()
        with self.assertRaises(ValidationError):work.transfer_case(actor=self.manager,case_id=case.pk,studio_id=self.b.pk,note='Move responsibility')
        case=work.transfer_case(actor=self.manager,case_id=case.pk,studio_id=self.b.pk,assigned_to_id=None,note='Move responsibility; recipient unavailable')
        plan.refresh_from_db();self.assertEqual(plan.studio,self.b);self.assertEqual(plan.scheduled_date,date(2026,11,22));self.assertIsNone(plan.scheduled_time)
        with self.assertRaises(NotFound):work.transfer_case(actor=self.manager,case_id=case.pk,studio_id=self.hidden.pk,note='No access')
        self.manager.access_profile.allowed_studios.add(self.foreign)
        with self.assertRaises(ValidationError):work.transfer_case(actor=self.manager,case_id=case.pk,studio_id=self.foreign.pk,note='Cross-site')

    def test_own_and_unassigned_visibility_does_not_imply_other_case_visibility(self):
        case=self.make_case()
        self.assertFalse(visible_cases(self.viewer).filter(pk=999999).exists())
        self.revoke(self.cover,'can_view_other_cases')
        self.grant(self.cover,'can_assign_followup_cases')
        self.assertFalse(visible_cases(self.cover).filter(pk=case.pk).exists())
        with self.assertRaises(NotFound):work.assign_case(actor=self.cover,case_id=case.pk,assigned_to_id=self.cover.pk)

    def test_colleague_reschedule_requires_separate_permission_and_explanation(self):
        case=self.make_case();before=self.counts()
        with self.assertRaises(PermissionDenied):work.schedule_contact(actor=self.cover,case_id=case.pk,contact_date='2026-11-25',change_note='Covering')
        with self.assertRaises(ValidationError):work.schedule_contact(actor=self.manager,case_id=case.pk,contact_date='2026-11-25')
        self.assertEqual(self.counts(),before)
        work.schedule_contact(actor=self.manager,case_id=case.pk,contact_date='2026-11-25',contact_time='10:30',change_note='Agreed callback')
        self.assertEqual(case.activities.get(status='planned').scheduled_time,time(10,30))
        self.assertEqual(case.activities.count(),1)

    def test_completed_attempt_and_next_activity_are_atomic_and_audited(self):
        case=self.make_case();old_id=case.activities.get().pk
        self.record(case)
        self.assertEqual(case.activities.get(pk=old_id).outcome,'no_answer')
        self.assertNotEqual(case.activities.get(status='planned').pk,old_id)
        before=self.counts();pending=case.activities.get(status='planned')
        with self.assertRaises(ValidationError):self.record(case,contact_date=None)
        self.assertEqual(self.counts(),before);pending.refresh_from_db();self.assertEqual(pending.status,'planned')

    def test_unscheduled_colleague_inbound_preserves_plan_and_owner(self):
        case=self.make_case();plan=case.activities.get()
        work.record_contact(actor=self.cover,case_id=case.pk,channel='in_person',direction='inbound',outcome='contacted',next_step='preserve',notes='Walk-in')
        plan.refresh_from_db();case.refresh_from_db()
        self.assertEqual(plan.status,'planned');self.assertEqual(case.assigned_to,self.owner)
        self.assertEqual(case.activities.get(status='completed').performed_by,self.cover)
        self.assertEqual(case.activities.get(status='completed').scheduled_date,None)

    def test_recording_does_not_grant_schedule_closure_or_ownership(self):
        case=self.make_case();before=self.counts()
        with self.assertRaises(PermissionDenied):work.record_contact(actor=self.cover,case_id=case.pk,channel='call',direction='outbound',outcome='contacted',next_step='schedule',contact_date='2026-11-24',change_note='Trying to coordinate')
        with self.assertRaises(PermissionDenied):work.record_contact(actor=self.cover,case_id=case.pk,channel='call',direction='inbound',outcome='not_interested',next_step='close',closure_outcome='not_interested',closure_note='Declined')
        self.assertEqual(self.counts(),before)
        with self.assertRaises(ValidationError):self.record(case,next_step='preserve')

    def test_colleague_recording_permission_is_separate_from_reading(self):
        case=self.make_case();self.revoke(self.cover,'can_record_other_case_interactions')
        with self.assertRaises(PermissionDenied):work.record_contact(actor=self.cover,case_id=case.pk,channel='call',direction='inbound',outcome='contacted',next_step='preserve')

    def test_reported_purchase_cancels_plan_and_requires_review(self):
        case=self.make_case();before=self.counts()
        with self.assertRaises(ValidationError):work.report_purchase(actor=self.owner,case_id=case.pk,review_date=None,note='Paid in Mindbody')
        self.assertEqual(self.counts(),before)
        case=work.report_purchase(actor=self.owner,case_id=case.pk,review_date='2026-11-25',note='Paid in Mindbody')
        self.assertEqual(case.status,'awaiting_confirmation');self.assertEqual(case.activities.get().status,'cancelled')
        self.assertFalse(case.activities.filter(status='completed').exists())
        with self.assertRaises(ValidationError):work.schedule_contact(actor=self.owner,case_id=case.pk,contact_date='2026-11-25')
        work.reschedule_review(actor=self.owner,case_id=case.pk,review_date='2026-11-27')
        self.assertEqual(case.activities.count(),1)

    def test_already_bought_attempt_and_review_save_together(self):
        case=self.make_case()
        case=self.record(case,outcome='already_bought',next_step='await_confirmation',review_date='2026-11-24',purchase_note='Client reports renewal')
        self.assertEqual(case.status,'awaiting_confirmation');self.assertFalse(case.activities.filter(status='planned').exists())
        self.assertEqual(case.activities.get(status='completed').outcome,'already_bought')

    def test_resume_requires_explanation_and_never_happens_automatically(self):
        case=self.make_case();work.report_purchase(actor=self.owner,case_id=case.pk,review_date='2026-11-25',note='Reports purchase')
        with self.assertRaises(ValidationError):work.resume_outreach(actor=self.owner,case_id=case.pk,contact_date='2026-11-27',note='')
        case=work.resume_outreach(actor=self.owner,case_id=case.pk,contact_date='2026-11-27',note='Mindbody checked; client asks for callback')
        self.assertEqual(case.status,'open');self.assertIsNone(case.review_date)
        self.assertEqual(case.activities.filter(status='planned').count(),1)

    def test_close_and_reopen_preserve_attempts_and_opening_reason(self):
        case=self.make_case();self.record(case)
        original=case.opening_snapshot.copy()
        case=work.close_case(actor=self.owner,case_id=case.pk,outcome='not_interested',note='Client declined this episode')
        self.assertEqual(case.status,'closed');self.assertFalse(case.activities.filter(status='planned').exists())
        self.assertEqual(case.activities.filter(status='completed').count(),1)
        self.assertFalse(ClientContactRestriction.objects.exists())
        case=work.reopen_case(actor=self.manager,case_id=case.pk,contact_date='2026-11-28',note='Client requested another callback')
        self.assertEqual(case.opening_snapshot,original);self.assertEqual(case.status,'open')
        self.assertEqual(case.activities.filter(status='completed').count(),1)
        self.assertEqual(case.audit_entries.filter(event='closed').get().after['outcome'],'not_interested')

    def test_close_permissions_explanations_and_no_manual_purchase_without_evidence(self):
        case=self.make_case()
        with self.assertRaises(PermissionDenied):work.close_case(actor=self.cover,case_id=case.pk,outcome='not_interested',note='No thanks')
        with self.assertRaises(ValidationError):work.close_case(actor=self.owner,case_id=case.pk,outcome='not_interested')
        with self.assertRaises(ValidationError):work.close_case(actor=self.owner,case_id=case.pk,outcome='purchased_renewed',note='Reported in Mindbody')
        case.refresh_from_db();self.assertEqual(case.status,'open')

    def test_trial_purchase_evidence_requires_real_positive_non_trial_after_trial(self):
        case=self.make_case()
        old=self.purchase(day=date(2026,10,1))
        trial=self.purchase(option=self.trial)
        for purchase in (old,trial):
            with self.assertRaises(ValidationError):work.close_case(actor=self.owner,case_id=case.pk,outcome='purchased_renewed',purchase_id=purchase.pk)
        purchase=self.purchase()
        case=work.close_case(actor=self.owner,case_id=case.pk,outcome='purchased_renewed',purchase_id=purchase.pk)
        self.assertEqual(case.closing_purchase,purchase);self.assertEqual(case.closure_note,'')

    def test_cross_studio_confirmation_is_independent_of_transaction_access(self):
        case=self.make_case();purchase=self.purchase(studio=self.hidden)
        with self.assertRaises(ValidationError) as hidden:work.close_case(actor=self.owner,case_id=case.pk,outcome='purchased_renewed',purchase_id=purchase.pk)
        with self.assertRaises(ValidationError) as missing:work.close_case(actor=self.owner,case_id=case.pk,outcome='purchased_renewed',purchase_id=999999)
        self.assertEqual(hidden.exception.detail,missing.exception.detail)
        self.grant(self.owner,'can_view_cross_studio_confirmation')
        result=work.close_case(actor=self.owner,case_id=case.pk,outcome='purchased_renewed',purchase_id=purchase.pk)
        audit=result.audit_entries.filter(event='closed').get()
        self.assertEqual(audit.after['outcome'],'purchased_renewed')
        self.assertTrue(audit.after['supported_purchase'])
        self.assertIn('signature',audit.after['evidence'])
        self.assertNotIn('amount',str(audit.after));self.assertNotIn('purchase_id',audit.after)

    def test_same_client_is_required_for_resolution_evidence(self):
        case=self.make_case();purchase=self.purchase()
        other=Client.objects.create(site=self.site,name='Other',mindbody_id='purchase-other')
        purchase.client=other;purchase.save()
        with self.assertRaises(ValidationError):work.close_case(actor=self.owner,case_id=case.pk,outcome='purchased_renewed',purchase_id=purchase.pk)

    def test_reopen_denies_another_active_episode(self):
        case=self.make_case();work.close_case(actor=self.owner,case_id=case.pk,outcome='not_interested',note='No')
        self.make_case()
        with self.assertRaises(work.Conflict):work.reopen_case(actor=self.manager,case_id=case.pk,contact_date='2026-11-27',note='Try again')

    def test_site_wide_restriction_cancels_plan_and_preserves_history(self):
        case=self.make_case();self.record(case)
        restriction=work.set_do_not_contact(actor=self.owner,client_id=self.client.pk,studio_id=self.a.pk,note='Client explicitly asked to stop')
        case.refresh_from_db();self.assertEqual(case.status,'restricted_review')
        self.assertFalse(case.activities.filter(status='planned').exists())
        self.assertEqual(case.activities.filter(status='completed').count(),1)
        with self.assertRaises(ValidationError):work.resume_outreach(actor=self.owner,case_id=case.pk,contact_date='2026-11-27',note='Try anyway')
        with self.assertRaises(ValidationError):work.create_case(actor=self.manager,client_id=self.client.pk,studio_id=self.a.pk,opening_month='2026-10-01',contact_date='2026-11-27')
        self.assertIsNone(restriction.removed_at)

    def test_restricted_owner_can_record_inbound_but_not_outbound(self):
        case=self.make_case();work.set_do_not_contact(actor=self.owner,client_id=self.client.pk,studio_id=self.a.pk,note='Stop calls')
        before=self.counts()
        with self.assertRaises(ValidationError):work.record_contact(actor=self.owner,case_id=case.pk,channel='call',direction='outbound',outcome='contacted',next_step='preserve')
        self.assertEqual(self.counts(),before)
        case=work.record_contact(actor=self.owner,case_id=case.pk,channel='call',direction='inbound',outcome='contacted',next_step='preserve')
        self.assertEqual(case.status,'restricted_review');self.assertEqual(case.activities.filter(status='completed').count(),1)

    def test_optout_interaction_sets_restriction_atomically(self):
        case=self.make_case()
        case=self.record(case,outcome='do_not_contact',next_step='restrict',notes='Client requests no more messages')
        self.assertEqual(case.status,'restricted_review');self.assertTrue(ClientContactRestriction.objects.exists())
        self.assertEqual(case.activities.get(status='completed').outcome,'do_not_contact')
        self.assertFalse(case.activities.filter(status='planned').exists())

    def test_remove_restriction_requires_separate_permission_and_keeps_review(self):
        case=self.make_case();work.set_do_not_contact(actor=self.owner,client_id=self.client.pk,studio_id=self.a.pk,note='Stop')
        with self.assertRaises(PermissionDenied):work.remove_do_not_contact(actor=self.owner,client_id=self.client.pk,studio_id=self.a.pk,note='Please resume')
        restriction=work.remove_do_not_contact(actor=self.manager,client_id=self.client.pk,studio_id=self.a.pk,note='Client explicitly withdrew request')
        self.assertIsNotNone(restriction.removed_at);case.refresh_from_db();self.assertEqual(case.status,'restricted_review')
        self.assertFalse(case.activities.filter(status='planned').exists())

    def test_restricted_closure_needs_extra_capability_and_does_not_remove_block(self):
        case=self.make_case();work.set_do_not_contact(actor=self.owner,client_id=self.client.pk,studio_id=self.a.pk,note='Stop')
        with self.assertRaises(PermissionDenied):work.close_case(actor=self.owner,case_id=case.pk,outcome='do_not_contact',note='Explicit opt-out')
        case=work.close_case(actor=self.manager,case_id=case.pk,outcome='do_not_contact',note='Explicit opt-out')
        self.assertEqual(case.status,'closed');self.assertTrue(ClientContactRestriction.objects.filter(removed_at__isnull=True).exists())
        with self.assertRaises(ValidationError):work.reopen_case(actor=self.manager,case_id=case.pk,contact_date='2026-11-27',note='Try again')

    def test_actor_and_target_grants_are_rechecked_without_trusting_stale_objects(self):
        case=self.make_case();self.revoke(self.owner,'can_contact_clients')
        with self.assertRaises(PermissionDenied):self.record(case)
        self.manager.is_active=False;self.manager.save()
        with self.assertRaises(PermissionDenied):work.assign_case(actor=self.manager,case_id=case.pk,assigned_to_id=None)

    def test_optional_revision_conflict_does_not_mutate_data(self):
        case=self.make_case();before=self.counts()
        with self.assertRaises(work.Conflict):work.schedule_contact(actor=self.owner,case_id=case.pk,contact_date='2026-11-25',expected_revision=case.revision-1)
        self.assertEqual(self.counts(),before)

    def test_contact_time_and_explicit_next_step_validation(self):
        case=self.make_case();before=self.counts()
        for fields in ({'next_step':'unknown'},{'occurred_at':datetime(2026,11,22,tzinfo=dt_timezone.utc)},
                       {'occurred_at':datetime(2026,11,20)}, {'contact_time':'10:00+02:00'}):
            with self.subTest(fields=fields),self.assertRaises(ValidationError):self.record(case,**fields)
        self.assertEqual(self.counts(),before)

    def test_history_visibility_uses_activity_studio_not_new_case_studio(self):
        case=self.make_case();self.record(case)
        work.transfer_case(actor=self.manager,case_id=case.pk,studio_id=self.b.pk,assigned_to_id=None,note='Move')
        self.assertFalse(visible_cases(self.owner).filter(pk=case.pk).exists())
        rows=visible_activities(self.owner).filter(case=case)
        self.assertEqual(rows.count(),1);self.assertEqual(rows.get().status,'completed')

    def test_renewal_reason_rejects_extra_classes_and_original_membership(self):
        from analytics.models import MembershipMonthStatus
        source=self.purchase(option=self.member,day=date(2026,9,1),activation_date=date(2026,9,1),expiration_date=date(2026,9,30))
        MembershipMonthStatus.objects.create(site=self.site,studio=self.a,client=self.client,month=date(2026,10,1),
            status='not_renewed',previous_month_member=True,previous_membership_days=30,source_purchase=source)
        case=self.make_case();self.assertTrue(case.primary_reason.startswith('not_renewed'))
        extra=self.purchase()
        short=self.purchase(option=self.member,activation_date=date(2026,11,1),expiration_date=date(2026,11,7))
        for purchase in (source,extra,short):
            with self.assertRaises(ValidationError):work.close_case(actor=self.owner,case_id=case.pk,outcome='purchased_renewed',purchase_id=purchase.pk)
        renewal=self.purchase(option=self.member,activation_date=date(2026,11,1),expiration_date=date(2026,11,30))
        case=work.close_case(actor=self.owner,case_id=case.pk,outcome='purchased_renewed',purchase_id=renewal.pk)
        self.assertEqual(case.status,'closed')

    def test_restriction_covers_inaccessible_same_site_case_without_copying_private_note(self):
        case=self.make_case()
        work.transfer_case(actor=self.manager,case_id=case.pk,studio_id=self.b.pk,assigned_to_id=None,note='Responsibility changes')
        self.assertFalse(visible_cases(self.owner).filter(pk=case.pk).exists())
        restriction=work.set_do_not_contact(actor=self.owner,client_id=self.client.pk,studio_id=self.a.pk,note='Private opt-out details at A')
        case.refresh_from_db();self.assertEqual(case.status,'restricted_review')
        cancelled=case.activities.get(status='cancelled')
        self.assertNotIn('Private opt-out',cancelled.cancellation_note)
        event=case.audit_entries.get(event='restriction_set');self.assertEqual(event.studio,self.a)
        self.assertEqual(event.note,'');self.assertEqual(event.restriction,restriction)

    def test_restricted_covering_employee_can_record_inbound_without_schedule_rights(self):
        case=self.make_case();work.set_do_not_contact(actor=self.owner,client_id=self.client.pk,studio_id=self.a.pk,note='No calls')
        result=work.record_contact(actor=self.cover,case_id=case.pk,channel='call',direction='inbound',outcome='do_not_contact',next_step='preserve',notes='Client repeated request')
        self.assertEqual(result.status,'restricted_review')
        self.assertEqual(ClientContactRestriction.objects.count(),1)
        self.assertEqual(result.activities.get(status='completed').performed_by,self.cover)

    def test_closure_is_independent_of_contact_and_scheduling_permissions(self):
        case=self.make_case();self.revoke(self.owner,'can_contact_clients')
        case=work.close_case(actor=self.owner,case_id=case.pk,outcome='followup_completed',note='No further contact is needed')
        self.assertEqual(case.status,'closed')

    def test_creation_can_explicitly_self_claim_without_assigning_others(self):
        self.grant(self.owner,'can_view_client_dashboard','can_create_followup_cases')
        case=work.create_case(actor=self.owner,client_id=self.client.pk,studio_id=self.a.pk,opening_month='2026-10-01',contact_date='2026-11-22',assigned_to_id=self.owner.pk)
        self.assertEqual(case.assigned_to,self.owner)

    def test_transfer_does_not_grant_assignment_permission(self):
        case=self.make_case();self.owner.access_profile.allowed_studios.add(self.b)
        self.revoke(self.manager,'can_assign_followup_cases')
        with self.assertRaises(PermissionDenied):work.transfer_case(actor=self.manager,case_id=case.pk,studio_id=self.b.pk,assigned_to_id=self.owner.pk,note='Explicit recipient change')
        case=work.transfer_case(actor=self.manager,case_id=case.pk,studio_id=self.b.pk,note='Keep eligible owner')
        self.assertEqual(case.assigned_to,self.owner)

    def test_stale_target_studio_grant_is_rechecked_on_reassignment(self):
        case=self.make_case(assigned=False)
        self.owner.access_profile.allowed_studios.clear()
        with self.assertRaises(ValidationError):work.assign_case(actor=self.manager,case_id=case.pk,assigned_to_id=self.owner.pk)
        case.refresh_from_db();self.assertIsNone(case.assigned_to)

    def test_reported_purchase_cover_can_preserve_existing_plan_without_claiming_confirmation(self):
        case=self.make_case();planned=case.activities.get()
        work.record_contact(actor=self.cover,case_id=case.pk,channel='call',direction='inbound',outcome='already_bought',next_step='preserve',notes='Reports purchase; owner to review')
        planned.refresh_from_db();self.assertEqual(planned.status,'planned')
        case.refresh_from_db();self.assertEqual(case.status,'open');self.assertEqual(case.purchase_report_note,'')

    def test_unknown_or_inaccessible_client_and_invalid_ids_are_not_actionable(self):
        case=self.make_case()
        for value in ('bad',False,0,-1,2**80):
            with self.subTest(value=value),self.assertRaises(ValidationError):work.schedule_contact(actor=self.owner,case_id=value,contact_date='2026-11-23')
        with self.assertRaises(NotFound):work.set_do_not_contact(actor=self.owner,client_id=999999,studio_id=self.a.pk,note='No such client')
        with self.assertRaises(NotFound):work.set_do_not_contact(actor=self.owner,client_id=self.client.pk,studio_id=self.hidden.pk,note='Unauthorized studio')

    def test_failed_optout_next_step_rolls_back_actual_contact(self):
        case=self.make_case();before=self.counts()
        with self.assertRaises(ValidationError):self.record(case,outcome='do_not_contact',next_step='restrict',notes='')
        self.assertEqual(self.counts(),before)
        self.assertEqual(case.activities.get().status,'planned')

    def test_reopening_an_ineligible_owner_requires_an_explicit_authorized_choice(self):
        case=self.make_case();work.close_case(actor=self.owner,case_id=case.pk,outcome='not_interested',note='Declined')
        self.owner.is_active=False;self.owner.save()
        with self.assertRaises(ValidationError):work.reopen_case(actor=self.manager,case_id=case.pk,contact_date='2026-11-27',note='New callback')
        reopened=work.reopen_case(actor=self.manager,case_id=case.pk,contact_date='2026-11-27',note='Return to unassigned for coverage',assigned_to_id=None)
        self.assertIsNone(reopened.assigned_to)
        self.assertIsNone(reopened.activities.get(status='planned').assigned_to)

    def test_free_or_future_purchases_do_not_confirm_trial_conversion(self):
        case=self.make_case();free=self.purchase();free.total_amount=0;free.save()
        future=self.purchase(day=date(2026,11,22))
        for purchase in (free,future):
            with self.assertRaises(ValidationError):work.close_case(actor=self.owner,case_id=case.pk,outcome='purchased_renewed',purchase_id=purchase.pk)

    def test_restriction_removal_on_closed_case_keeps_its_history_and_state(self):
        case=self.make_case();work.set_do_not_contact(actor=self.owner,client_id=self.client.pk,studio_id=self.a.pk,note='Stop')
        work.close_case(actor=self.manager,case_id=case.pk,outcome='do_not_contact',note='Requested stop')
        work.remove_do_not_contact(actor=self.manager,client_id=self.client.pk,studio_id=self.a.pk,note='Client withdrew request')
        case.refresh_from_db();self.assertEqual(case.status,'closed')
        self.assertEqual(case.audit_entries.filter(event='restriction_removed').count(),1)
        self.assertFalse(case.activities.filter(status='planned').exists())

    def test_prepaid_renewal_can_qualify_by_later_coverage_even_if_sale_predates_reference_month(self):
        from analytics.models import MembershipMonthStatus
        source=self.purchase(option=self.member,day=date(2026,9,1),activation_date=date(2026,9,1),expiration_date=date(2026,9,30))
        MembershipMonthStatus.objects.create(site=self.site,studio=self.a,client=self.client,month=date(2026,10,1),
            status='not_renewed',previous_month_member=True,previous_membership_days=30,source_purchase=source)
        case=self.make_case()
        renewal=self.purchase(option=self.member,day=date(2026,9,29),activation_date=date(2026,10,1),expiration_date=date(2026,10,31))
        closed=work.close_case(actor=self.owner,case_id=case.pk,outcome='purchased_renewed',purchase_id=renewal.pk)
        self.assertEqual(closed.closing_purchase,renewal)


class SchedulingCalendarTests(TestCase):
    def test_current_site_calendars_are_explicit_and_unknown_site_fails_closed(self):
        from types import SimpleNamespace
        def studio(code):return SimpleNamespace(site=SimpleNamespace(country_code=code))
        with patch('crm.services.timezone.now',return_value=datetime(2026,11,21,23,30,tzinfo=dt_timezone.utc)):
            self.assertEqual(work.local_date(studio('ES')),date(2026,11,22))
            self.assertEqual(work.local_date(studio('DO')),date(2026,11,21))
        with self.assertRaises(ValidationError):work.local_date(studio('ZZ'))
