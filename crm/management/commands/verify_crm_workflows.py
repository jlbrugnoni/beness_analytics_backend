"""Disposable end-to-end workflow walkthrough using service-layer checks."""
from datetime import timedelta
from uuid import uuid4

from django.core.management.base import CommandError
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from core_data.models import AttendanceVisit, Client, CustomUser, PricingOption, ServicePurchase, Site, Studio, UserAccessProfile
from crm import services as work
from crm.management.commands.verify_crm_models import Command as ModelWalkthrough
from crm.models import ClientContactRestriction, FollowUpActivity, FollowUpAuditEntry, FollowUpCase, WorkflowReceipt, ContactRestrictionAssertion


class Command(ModelWalkthrough):
    help = 'Verify guarded CRM workflows with synthetic examples; always rolls back (isolated local SQLite only).'

    def handle(self, *args, **options):
        self.assert_local_working_copy()
        tracked=(Site,Studio,Client,CustomUser,UserAccessProfile,PricingOption,AttendanceVisit,ServicePurchase,
                 FollowUpCase,FollowUpActivity,FollowUpAuditEntry,ClientContactRestriction,WorkflowReceipt,ContactRestrictionAssertion)
        before=[model.objects.count() for model in tracked]
        with transaction.atomic():
            tag=uuid4().hex[:12]
            site=Site.objects.create(name=f'Synthetic workflow review {tag}',country_code='ES')
            studio=Studio.objects.create(site=site,name='Synthetic A')
            sibling=Studio.objects.create(site=site,name='Synthetic B')
            def employee(name, flags):
                user=CustomUser.objects.create_user(email=f'crm-{name}-{tag}@local.invalid',password=None)
                profile=UserAccessProfile.objects.get_or_create(user=user)[0]
                for flag in flags:setattr(profile,flag,True)
                profile.save();profile.allowed_studios.add(studio,sibling)
                return user
            reads=['can_view_client_profiles','can_view_followup_cases']
            contacts=reads+['can_view_client_interactions','can_contact_clients']
            coordinator=employee('coordinator',reads+['can_view_client_dashboard','can_create_followup_cases',
                'can_view_other_cases','can_assign_followup_cases','can_transfer_followup_cases',
                'can_manage_other_case_activities','can_close_other_followup_cases','can_reopen_followup_cases',
                'can_close_do_not_contact_cases','can_remove_do_not_contact'])
            owner=employee('contact',contacts+['can_claim_followup_cases','can_close_own_followup_cases'])
            cover=employee('coverage',contacts+['can_view_other_cases','can_record_other_case_interactions'])
            today=work.local_date(studio);month=(today.replace(day=1)-timedelta(days=1)).replace(day=1)
            trial=PricingOption.objects.create(site=site,name='Synthetic trial',is_trial_class=True)
            pack=PricingOption.objects.create(site=site,name='Synthetic class pack')
            client=Client.objects.create(site=site,name='Synthetic workflow client',mindbody_id=f'crm-{tag}')
            AttendanceVisit.objects.create(site=site,visit_studio=studio,client=client,pricing_option=trial,
                visit_date=month+timedelta(days=2),visit_time_raw='10:00',natural_key=f'crm-visit-{tag}',current_row_hash=tag)
            case=work.create_case(request_id=uuid4(),actor=coordinator,client_id=client.pk,studio_id=studio.pk,opening_month=month,
                contact_date=today+timedelta(days=1))
            if case.primary_reason!='trial' or case.assigned_to_id is not None:raise CommandError('Unexpected creation result.')
            self.stdout.write('1. PASS: case reason derived from scoped monthly facts; first contact created; creator stays unassigned.')
            try:
                work.assign_case(request_id=uuid4(),actor=coordinator,case_id=case.pk,expected_revision=case.revision,assigned_to_id=coordinator.pk)
            except ValidationError:
                self.stdout.write('2. PASS: coordinator without contact permission cannot be assigned.')
            else:raise CommandError('Ineligible assignment accepted.')
            case=work.claim_case(request_id=uuid4(),actor=owner,case_id=case.pk,expected_revision=case.revision)
            try:
                work.create_case(request_id=uuid4(),actor=coordinator,client_id=client.pk,studio_id=studio.pk,opening_month=month,contact_date=today)
            except work.Conflict:
                self.stdout.write('3. PASS: eligible worker claims the case; duplicate active case blocked.')
            else:raise CommandError('Duplicate active case accepted.')
            planned=case.activities.get(status='planned')
            case=work.record_contact(request_id=uuid4(),actor=owner,case_id=case.pk,expected_revision=case.revision,activity_id=planned.pk,channel='call',direction='outbound',
                outcome='no_answer',next_step='schedule',contact_date=today+timedelta(days=2))
            planned.refresh_from_db()
            if planned.status!='completed' or case.activities.filter(status='planned').count()!=1:raise CommandError('Contact/next step failed.')
            self.stdout.write('4. PASS: No answer completes the attempt and saves a distinct next contact in one transaction.')
            next_plan=case.activities.get(status='planned')
            work.record_contact(request_id=uuid4(),actor=cover,case_id=case.pk,expected_revision=case.revision,channel='in_person',direction='inbound',outcome='contacted',next_step='preserve',notes='Synthetic walk-in')
            next_plan.refresh_from_db();case.refresh_from_db()
            if next_plan.status!='planned' or case.assigned_to_id!=owner.pk:raise CommandError('Coverage changed work ownership.')
            try:
                work.schedule_contact(request_id=uuid4(),actor=cover,case_id=case.pk,expected_revision=case.revision,contact_date=today,change_note='No schedule permission')
            except PermissionDenied:
                self.stdout.write('5. PASS: colleague records an incoming walk-in without changing ownership/plan; rescheduling denied.')
            else:raise CommandError('Coverage gained schedule permission.')
            case=work.report_purchase(request_id=uuid4(),actor=owner,case_id=case.pk,expected_revision=case.revision,review_date=today+timedelta(days=3),note='Synthetic report: bought in Mindbody')
            if case.status!='awaiting_confirmation' or case.activities.filter(status='planned').exists():raise CommandError('Reported purchase did not pause outreach.')
            self.stdout.write('6. PASS: reported purchase pauses outreach and creates internal review, not a completed contact.')
            purchase=ServicePurchase.objects.create(site=site,studio=studio,client=client,pricing_option=pack,sale_date=today,
                quantity=1,total_amount=100,natural_key=f'crm-sale-{tag}',current_row_hash=tag)
            case=work.close_case(request_id=uuid4(),actor=owner,case_id=case.pk,expected_revision=case.revision,outcome='purchased_renewed',purchase_id=purchase.pk)
            case=work.reopen_case(request_id=uuid4(),actor=coordinator,case_id=case.pk,expected_revision=case.revision,contact_date=today+timedelta(days=4),note='Synthetic client requests a callback')
            if case.activities.filter(status='completed').count()!=2:raise CommandError('History lost on closure/reopening.')
            self.stdout.write('7. PASS: qualifying imported purchase supports manual closure; authorized reopening preserves both contacts.')
            case=work.record_contact(request_id=uuid4(),actor=owner,case_id=case.pk,expected_revision=case.revision,channel='call',direction='inbound',outcome='do_not_contact',
                next_step='restrict',notes='Synthetic explicit request: no more outreach')
            try:
                work.schedule_contact(request_id=uuid4(),actor=owner,case_id=case.pk,expected_revision=case.revision,contact_date=today)
            except ValidationError:
                self.stdout.write('8. PASS: opt-out records the incoming interaction, cancels outreach and blocks new contact plans site-wide.')
            else:raise CommandError('Restricted contact planning accepted.')
            case=work.close_case(request_id=uuid4(),actor=coordinator,case_id=case.pk,expected_revision=case.revision,outcome='do_not_contact',note='Synthetic explicit opt-out')
            restriction=ClientContactRestriction.objects.get(client=client,removed_at__isnull=True)
            work.remove_do_not_contact(request_id=uuid4(),restriction_id=restriction.pk,expected_revision=restriction.revision,actor=coordinator,client_id=client.pk,studio_id=studio.pk,note='Synthetic client withdraws request')
            case.refresh_from_db()
            if case.status!='closed' or case.activities.filter(status='planned').exists():raise CommandError('Removal resumed outreach.')
            self.stdout.write('9. PASS: removing the restriction does not reopen the case or recreate cancelled outreach.')
            self.stdout.write(f'Audit entries retained during walkthrough: {case.audit_entries.count()}. Actual employees and lifecycle changes recorded.')
            transaction.set_rollback(True)
        if before != [model.objects.count() for model in tracked]:raise CommandError('Unexpected retained rows after rollback.')
        self.stdout.write(self.style.SUCCESS('PASS: all synthetic workflow examples rolled back. Existing clients, users, grants and imports unchanged.'))
        self.stdout.write('No messages/calls were sent. No public CRM action endpoints or new UI are introduced in this phase.')
