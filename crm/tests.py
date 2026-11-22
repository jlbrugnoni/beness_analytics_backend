from datetime import date, time, timedelta
from io import StringIO

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.test import TestCase
from django.utils import timezone

from core_data.models import Client, CustomUser, PricingOption, ServicePurchase, Site, Studio
from .models import ClientContactRestriction, FollowUpActivity, FollowUpAuditEntry, FollowUpCase


class CrmModelTests(TestCase):
    def setUp(self):
        self.site=Site.objects.create(name='CRM test',country_code='ES')
        self.other_site=Site.objects.create(name='Other site',country_code='DO')
        self.studio=Studio.objects.create(site=self.site,name='A')
        self.sibling=Studio.objects.create(site=self.site,name='B')
        self.foreign=Studio.objects.create(site=self.other_site,name='Foreign')
        self.client=Client.objects.create(site=self.site,name='Synthetic CRM client',mindbody_id='crm-model-test')
        self.actor=CustomUser.objects.create_user(email='crm-model@example.test',password=None)
        self.cover=CustomUser.objects.create_user(email='crm-cover@example.test',password=None)
        self.case=self.make_case()

    def make_case(self, **overrides):
        return FollowUpCase.objects.create(**{'client':self.client,'site':self.site,'responsible_studio':self.studio,
            'primary_reason':FollowUpCase.Reason.TRIAL,'opening_month':date(2026,10,1),
            'opening_snapshot':{'category':'trial'},'created_by':self.actor,**overrides})

    def activity(self, **overrides):
        return FollowUpActivity.objects.create(**{'case':self.case,'studio':self.studio,'created_by':self.actor,
            'scheduled_date':date(2026,11,23),**overrides})

    def restriction(self, **overrides):
        return ClientContactRestriction.objects.create(**{'client':self.client,'site':self.site,'studio':self.studio,
            'created_by':self.actor,'reason':'Client explicitly requested no further contact',**overrides})

    def close(self):
        self.case.status='closed';self.case.closure_outcome='not_interested';self.case.closure_note='Client declined'
        self.case.closed_at=timezone.now();self.case.closed_by=self.actor;self.case.save()

    def db_rejects(self, obj):
        with self.assertRaises(IntegrityError), transaction.atomic():
            type(obj).objects.bulk_create([obj])

    def raw_case(self, **overrides):
        return FollowUpCase(client=self.client,site=self.site,responsible_studio=self.studio,
            primary_reason='trial',opening_month=date(2026,10,1),created_by=self.actor,**overrides)

    def test_date_only_contact_and_unassigned_case(self):
        activity=self.activity()
        self.assertIsNone(activity.scheduled_time)
        self.assertIsNone(self.case.assigned_to)
        self.assertEqual(activity.status,'planned')

    def test_active_case_unique_across_studios_at_database_level(self):
        self.db_rejects(self.raw_case())
        with self.assertRaises(ValidationError):
            self.make_case(responsible_studio=self.sibling)

    def test_awaiting_and_restricted_cases_still_count_as_active(self):
        for status in ('awaiting_confirmation','restricted_review'):
            self.case.status=status
            self.case.review_date=date(2026,11,24)
            self.case.purchase_report_note='Reported renewal in Mindbody'
            self.case.purchase_reported_at=timezone.now();self.case.purchase_reported_by=self.actor
            self.case.save()
            self.db_rejects(self.raw_case())

    def test_closed_case_allows_new_episode_but_cannot_reopen_alongside_it(self):
        self.close();self.make_case()
        self.case.status='open';self.case.closed_at=None;self.case.closed_by=None
        self.case.closure_outcome='';self.case.closure_note=''
        with self.assertRaises(ValidationError):self.case.save()

    def test_database_only_one_planned_activity(self):
        self.activity()
        self.db_rejects(FollowUpActivity(case=self.case,studio=self.studio,created_by=self.actor,scheduled_date=date(2026,11,25)))

    def test_no_answer_completes_attempt_and_next_contact_is_separate(self):
        attempt=self.activity();attempt.status='completed';attempt.channel='call';attempt.outcome='no_answer'
        attempt.completed_at=timezone.now();attempt.recorded_at=timezone.now();attempt.performed_by=self.actor;attempt.save()
        next_activity=self.activity(scheduled_date=date(2026,11,25))
        self.assertNotEqual(attempt.pk,next_activity.pk)
        self.assertEqual(self.case.activities.filter(status='completed').count(),1)
        self.assertEqual(self.case.activities.filter(status='planned').count(),1)
        attempt.notes='Changed history'
        with self.assertRaises(ValidationError):attempt.save()

    def test_unscheduled_inbound_contact_preserves_existing_plan_and_actual_actor(self):
        planned=self.activity()
        completed=self.activity(status='completed',scheduled_date=None,direction='inbound',channel='in_person',outcome='contacted',
            completed_at=timezone.now(),recorded_at=timezone.now(),performed_by=self.cover)
        planned.refresh_from_db()
        self.assertEqual(planned.status,'planned')
        self.assertEqual(completed.performed_by,self.cover)
        self.assertIsNone(completed.scheduled_date)

    def test_cancelled_contact_has_history_but_is_not_an_attempt(self):
        activity=self.activity();activity.status='cancelled';activity.cancelled_at=timezone.now()
        activity.cancelled_by=self.actor;activity.cancellation_note='Reported purchase';activity.save()
        self.assertIsNone(activity.completed_at)
        self.assertIsNone(activity.performed_by)
        self.assertEqual(activity.outcome,'')
        self.activity()
        activity.status='planned'
        with self.assertRaises(ValidationError):activity.save()

    def test_database_requires_date_and_terminal_metadata(self):
        cases=[{}, {'scheduled_time':time(10)}, {'status':'completed','channel':'call','outcome':'no_answer'},
               {'status':'cancelled','cancellation_note':'cancelled'}, {'status':'invalid'}, {'channel':'invalid','scheduled_date':date(2026,11,1)}]
        for fields in cases:
            with self.subTest(fields=fields):
                self.db_rejects(FollowUpActivity(case=self.case,studio=self.studio,created_by=self.actor,**fields))

    def test_database_rejects_incoherent_case_states_and_invalid_codes(self):
        self.close()
        for fields in ({'revision':0},{'status':'closed'},{'status':'awaiting_confirmation'},
                       {'review_date':date(2026,11,1)},{'status':'invalid'}):
            with self.subTest(fields=fields):self.db_rejects(self.raw_case(**fields))
        for field,value in [('primary_reason','bad'),('opening_month',date(2026,10,2)),('closure_outcome','bad')]:
            candidate=self.raw_case();setattr(candidate,field,value);self.db_rejects(candidate)

    def test_case_requires_same_client_studio_site(self):
        self.close()
        with self.assertRaises(ValidationError):self.make_case(responsible_studio=self.foreign)
        with self.assertRaises(ValidationError):self.make_case(site=self.other_site,responsible_studio=self.foreign)

    def test_activity_must_match_case_owner_and_planned_studio(self):
        with self.assertRaises(ValidationError):self.activity(studio=self.foreign)
        with self.assertRaises(ValidationError):self.activity(studio=self.sibling)
        with self.assertRaises(ValidationError):self.activity(assigned_to=self.cover)
        self.case.assigned_to=self.actor;self.case.save()
        self.activity(assigned_to=self.actor)

    def test_cannot_plan_contact_on_closed_or_awaiting_case(self):
        self.close()
        with self.assertRaises(ValidationError):self.activity()
        self.case.status='awaiting_confirmation';self.case.closed_at=None;self.case.closed_by=None
        self.case.closure_outcome='';self.case.closure_note='';self.case.review_date=date(2026,11,24)
        self.case.purchase_report_note='Client reports purchase';self.case.purchase_reported_at=timezone.now();self.case.purchase_reported_by=self.actor
        self.case.save()
        with self.assertRaises(ValidationError):self.activity()

    def test_opening_reference_is_immutable(self):
        for field,value in [('primary_reason','other'),('opening_snapshot',{'category':'new_member'}),('opening_month',date(2026,9,1))]:
            self.case.refresh_from_db();setattr(self.case,field,value)
            with self.assertRaises(ValidationError):self.case.save()

    def test_case_closure_note_whitespace_rejected(self):
        self.case.status='closed';self.case.closed_at=timezone.now();self.case.closed_by=self.actor
        self.case.closure_outcome='not_interested';self.case.closure_note='   '
        with self.assertRaises(ValidationError):self.case.save()

    def test_closure_purchase_can_be_cross_studio_but_not_cross_client(self):
        option=PricingOption.objects.create(site=self.site,name='Membership',track_retention=True)
        purchase=ServicePurchase.objects.create(site=self.site,studio=self.sibling,client=self.client,pricing_option=option,
            sale_date=date(2026,11,1),quantity=1,total_amount=100,natural_key='crm-close-purchase',current_row_hash='crm-close-purchase')
        self.case.status='closed';self.case.closure_outcome='purchased_renewed';self.case.closing_purchase=purchase
        self.case.closed_at=timezone.now();self.case.closed_by=self.actor;self.case.save()
        other=Client.objects.create(site=self.site,name='Other',mindbody_id='crm-other')
        purchase.client=other;purchase.save()
        with self.assertRaises(ValidationError):self.case.save()

    def test_site_wide_contact_block_is_unique_across_studios(self):
        self.restriction()
        with self.assertRaises(ValidationError):self.restriction(studio=self.sibling)
        self.db_rejects(ClientContactRestriction(client=self.client,site=self.site,studio=self.sibling,created_by=self.actor,reason='Duplicate'))
        with self.assertRaises(ValidationError):self.activity()
        self.close()
        with self.assertRaises(ValidationError):self.make_case(responsible_studio=self.sibling)

    def test_restriction_allows_inbound_history_without_contact_planning(self):
        self.restriction()
        self.activity(status='completed',scheduled_date=None,direction='inbound',channel='call',outcome='do_not_contact',
            completed_at=timezone.now(),recorded_at=timezone.now(),performed_by=self.actor)
        self.assertEqual(self.case.activities.filter(status='planned').count(),0)

    def test_removal_is_explained_and_never_schedules_or_reopens(self):
        restriction=self.restriction();self.close()
        restriction.removed_at=timezone.now();restriction.removed_by=self.actor
        with self.assertRaises(ValidationError):restriction.save()
        restriction.removal_note='Client requested renewed contact';restriction.save()
        self.case.refresh_from_db();self.assertEqual(self.case.status,'closed')
        self.assertFalse(self.case.activities.exists())
        self.make_case()
        self.restriction()
        restriction.removal_note='Changed history'
        with self.assertRaises(ValidationError):restriction.save()

    def test_restriction_removal_metadata_and_site_are_validated(self):
        with self.assertRaises(ValidationError):self.restriction(studio=self.foreign)
        with self.assertRaises(ValidationError):self.restriction(reason='  ')
        self.db_rejects(ClientContactRestriction(client=self.client,site=self.site,studio=self.studio,created_by=self.actor,reason='Request',removed_at=timezone.now()))
        restriction=self.restriction();restriction.removed_at=restriction.created_at-timedelta(days=1)
        restriction.removed_by=self.actor;restriction.removal_note='Too early'
        with self.assertRaises(ValidationError):restriction.save()

    def test_history_foreign_keys_protect_client_actor_and_case(self):
        self.activity()
        with self.assertRaises(ProtectedError):self.actor.delete()
        with self.assertRaises(ProtectedError):self.client.delete()
        with self.assertRaises(ValidationError):self.case.delete()

    def test_audit_is_append_only_and_cross_case_links_are_rejected(self):
        activity=self.activity()
        audit=FollowUpAuditEntry.objects.create(case=self.case,studio=self.studio,activity=activity,event='created',actor=self.actor,after={'status':'open'})
        audit.note='overwrite'
        with self.assertRaises(ValidationError):audit.save()
        with self.assertRaises(ValidationError):audit.delete()
        with self.assertRaises(ValidationError):FollowUpAuditEntry.objects.filter(pk=audit.pk).update(note='overwrite')
        with self.assertRaises(ValidationError):FollowUpAuditEntry.objects.filter(pk=audit.pk).delete()
        other=Client.objects.create(site=self.site,name='Other',mindbody_id='crm-audit-other')
        other_case=self.make_case(client=other)
        with self.assertRaises(ValidationError):FollowUpAuditEntry.objects.create(case=other_case,studio=self.studio,activity=activity,event='created',actor=self.actor)
        with self.assertRaises(ValidationError):FollowUpAuditEntry.objects.create(case=self.case,studio=self.foreign,event='created',actor=self.actor)

    def test_json_objects_and_missing_references_return_validation_errors(self):
        self.case.opening_snapshot=[]
        with self.assertRaises(ValidationError):self.case.save()
        with self.assertRaises(ValidationError):FollowUpAuditEntry.objects.create(case=self.case,studio=self.studio,event='created',actor=self.actor,before=[])
        with self.assertRaises(ValidationError):FollowUpActivity.objects.create(case_id=999999,studio=self.studio,created_by=self.actor,scheduled_date=date(2026,11,1))

    def test_ordinary_orm_cannot_delete_case_activity_or_restriction_history(self):
        activity=self.activity();restriction=self.restriction()
        for obj in (self.case,activity,restriction):
            with self.assertRaises(ValidationError):obj.delete()
            with self.assertRaises(ValidationError):type(obj).objects.filter(pk=obj.pk).delete()

    def test_verify_command_is_guarded_and_rolls_back_all_synthetic_rows(self):
        from unittest.mock import patch
        from django.core.management.base import CommandError
        from crm.management.commands.verify_crm_models import Command
        with self.assertRaises(CommandError):call_command('verify_crm_models',stdout=StringIO())
        models=(Site,Studio,Client,CustomUser,FollowUpCase,FollowUpActivity,FollowUpAuditEntry,ClientContactRestriction)
        before=[model.objects.count() for model in models]
        output=StringIO()
        with patch.object(Command,'assert_local_working_copy'):
            call_command('verify_crm_models',stdout=output)
        self.assertEqual(before,[model.objects.count() for model in models])
        self.assertIn('PASS',output.getvalue())
        self.assertIn('rolled back',output.getvalue())

    def test_service_walkthrough_is_local_only_and_disposable(self):
        from unittest.mock import patch
        from django.core.management.base import CommandError
        from crm.management.commands.verify_crm_workflows import Command
        with self.assertRaises(CommandError):call_command('verify_crm_workflows',stdout=StringIO())
        models=(Site,Studio,Client,CustomUser,FollowUpCase,FollowUpActivity,FollowUpAuditEntry,ClientContactRestriction)
        before=[model.objects.count() for model in models];output=StringIO()
        with patch.object(Command,'assert_local_working_copy'):
            call_command('verify_crm_workflows',stdout=output)
        self.assertEqual(before,[model.objects.count() for model in models])
        self.assertIn('PASS: all synthetic workflow examples rolled back',output.getvalue())
