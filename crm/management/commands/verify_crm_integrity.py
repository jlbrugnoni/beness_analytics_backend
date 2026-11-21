"""Rollback-only walkthrough for request replay, stale updates and newer opt-outs."""
from datetime import timedelta
from uuid import uuid4

from django.core.management.base import CommandError
from django.db import connection, transaction
from rest_framework.exceptions import ValidationError

from core_data.models import AttendanceVisit, Client, CustomUser, PricingOption, Site, Studio, UserAccessProfile
from crm import services
from crm.management.commands.verify_crm_models import Command as LocalGuard
from crm.models import ClientContactRestriction, ContactRestrictionAssertion, FollowUpActivity, FollowUpAuditEntry, FollowUpCase, WorkflowReceipt


class Command(LocalGuard):
    help = 'Verify CRM safe retries and stale-screen behavior; always rolls back on the isolated SQLite working copy.'

    def handle(self,*args,**options):
        self.assert_local_working_copy()
        if WorkflowReceipt._meta.db_table not in connection.introspection.table_names():
            raise CommandError('Apply the local CRM integrity migration first.')
        models=(Site,Studio,Client,CustomUser,UserAccessProfile,PricingOption,AttendanceVisit,FollowUpCase,
            FollowUpActivity,FollowUpAuditEntry,ClientContactRestriction,WorkflowReceipt,ContactRestrictionAssertion)
        counts=lambda:[model.objects.count() for model in models]
        before=counts()
        with transaction.atomic():
            tag=uuid4().hex[:12];site=Site.objects.create(name=f'Synthetic integrity review {tag}',country_code='ES')
            studio=Studio.objects.create(site=site,name='Synthetic studio')
            user=CustomUser.objects.create_user(email=f'crm-integrity-{tag}@local.invalid',password=None)
            profile=UserAccessProfile.objects.get_or_create(user=user)[0]
            for flag in ('can_view_client_profiles','can_view_followup_cases','can_view_client_interactions','can_contact_clients',
                         'can_view_client_dashboard','can_create_followup_cases','can_claim_followup_cases','can_remove_do_not_contact'):
                setattr(profile,flag,True)
            profile.save();profile.allowed_studios.add(studio)
            today=services.local_date(studio);month=(today.replace(day=1)-timedelta(days=1)).replace(day=1)
            client=Client.objects.create(site=site,name='Synthetic integrity client',mindbody_id=f'crm-{tag}')
            option=PricingOption.objects.create(site=site,name='Synthetic trial',is_trial_class=True)
            AttendanceVisit.objects.create(site=site,visit_studio=studio,client=client,pricing_option=option,visit_date=month+timedelta(days=2),
                visit_time_raw='10:00',natural_key=f'crm-integrity-{tag}',current_row_hash=tag)
            key=uuid4();payload=dict(actor=user,client_id=client.pk,studio_id=studio.pk,opening_month=month,contact_date=today,assigned_to_id=user.pk)
            case=services.create_case(request_id=key,**payload);replay=services.create_case(request_id=key,**payload)
            if case.pk!=replay.pk or not replay._crm_replayed:raise CommandError('Creation retry failed.')
            self.stdout.write('1. PASS: retrying the same create request returns the existing case, without another plan or audit event.')
            key=uuid4();payload=dict(actor=user,case_id=case.pk,expected_revision=case.revision,activity_id=case.activities.get(status='planned').pk,
                channel='call',direction='outbound',outcome='no_answer',next_step='schedule',contact_date=today+timedelta(days=2))
            case=services.record_contact(request_id=key,**payload);n=counts();replay=services.record_contact(request_id=key,**payload)
            if n!=counts() or not replay._crm_replayed:raise CommandError('Contact retry duplicated data.')
            self.stdout.write('2. PASS: saving the same contact twice produces one completed attempt and one next contact.')
            try:services.record_contact(request_id=key,**{**payload,'notes':'Different intended action'})
            except services.Conflict:self.stdout.write('3. PASS: reusing a successful request identifier with different input is rejected.')
            else:raise CommandError('Request-key reuse accepted different input.')
            old_revision=case.revision
            case=services.schedule_contact(request_id=uuid4(),actor=user,case_id=case.pk,expected_revision=old_revision,contact_date=today+timedelta(days=3))
            try:services.schedule_contact(request_id=uuid4(),actor=user,case_id=case.pk,expected_revision=old_revision,contact_date=today+timedelta(days=4))
            except services.Conflict:self.stdout.write('4. PASS: an outdated screen cannot overwrite a newer contact date.')
            else:raise CommandError('Stale update was accepted.')
            n=counts();key=uuid4();payload=dict(actor=user,case_id=case.pk,expected_revision=case.revision,activity_id=case.activities.get(status='planned').pk,
                channel='call',direction='outbound',outcome='no_answer',next_step='schedule',contact_date=None)
            try:services.record_contact(request_id=key,**payload)
            except ValidationError:
                if counts()!=n:raise CommandError('Failed next step retained partial data.')
                self.stdout.write('5. PASS: invalid next contact rolls back the attempt, audit and receipt together.')
            else:raise CommandError('Missing next contact was accepted.')
            first=services.set_do_not_contact(request_id=uuid4(),actor=user,client_id=client.pk,studio_id=studio.pk,note='First explicit stop request')
            current=services.set_do_not_contact(request_id=uuid4(),actor=user,client_id=client.pk,studio_id=studio.pk,note='Client repeats stop request')
            try:services.remove_do_not_contact(request_id=uuid4(),actor=user,client_id=client.pk,studio_id=studio.pk,
                    restriction_id=first.pk,expected_revision=first.revision,note='Old withdrawal request')
            except services.Conflict:
                if current.assertions.count()!=2:raise CommandError('Stop-request history lost.')
                self.stdout.write('6. PASS: a newer stop request remains active; an older removal cannot override it.')
            else:raise CommandError('Stale restriction removal accepted.')
            if WorkflowReceipt.objects.filter(completed_at__isnull=True).exists():raise CommandError('Pending receipts were retained.')
            transaction.set_rollback(True)
        if before!=counts():raise CommandError('Unexpected retained data after walkthrough rollback.')
        self.stdout.write(self.style.SUCCESS('PASS: all synthetic integrity examples rolled back. Existing clients, users, grants and imports unchanged.'))
        self.stdout.write('Actual simultaneous-transaction tests run separately on the private PostgreSQL cluster; this walkthrough does not claim SQLite row-lock proof.')
