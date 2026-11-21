"""Disposable Phase 3.1 walkthrough. Never creates lasting cases or modifies imports."""
from datetime import date, timedelta
from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from core_data.models import Client, CustomUser, Site, Studio
from crm.models import ClientContactRestriction, FollowUpActivity, FollowUpAuditEntry, FollowUpCase


class Command(BaseCommand):
    help = 'Verify CRM models with synthetic examples rolled back at completion (isolated local SQLite only).'

    def assert_local_working_copy(self):
        database = connection.settings_dict
        expected = Path(settings.BASE_DIR).parent / '.local-crm' / 'working.sqlite3'
        if (settings.SETTINGS_MODULE != 'crm_local_settings' or database['ENGINE'] != 'django.db.backends.sqlite3'
                or Path(str(database['NAME'])).resolve() != expected.resolve()):
            raise CommandError('This walkthrough is restricted to the isolated .local-crm/working.sqlite3 database.')

    def handle(self, *args, **options):
        self.assert_local_working_copy()
        if FollowUpCase._meta.db_table not in connection.introspection.table_names():
            raise CommandError('Apply the crm migration to the local working copy first.')
        tracked = (Site, Studio, Client, CustomUser, FollowUpCase, FollowUpActivity, FollowUpAuditEntry, ClientContactRestriction)
        before = [model.objects.count() for model in tracked]
        today = timezone.localdate()
        with transaction.atomic():
            tag = uuid4().hex[:12]
            site = Site.objects.create(name=f'Synthetic CRM review {tag}', country_code='ES')
            studio = Studio.objects.create(site=site, name='Synthetic Studio A')
            sibling = Studio.objects.create(site=site, name='Synthetic Studio B')
            actor = CustomUser.objects.create_user(email=f'crm-review-{tag}@local.invalid', password=None, is_active=False)
            def make_case(label):
                client = Client.objects.create(site=site, name=f'Synthetic {label}', mindbody_id=f'crm-{tag}-{label}')
                case = FollowUpCase.objects.create(client=client, site=site, responsible_studio=studio, created_by=actor,
                    primary_reason='trial', opening_month=today.replace(day=1), opening_snapshot={'category':'trial'})
                FollowUpAuditEntry.objects.create(case=case, studio=studio, actor=actor, event='created', after={'status':'open'})
                return case
            case = make_case('contact')
            attempt = FollowUpActivity.objects.create(case=case, studio=studio, created_by=actor, scheduled_date=today)
            self.stdout.write(f'1. Date-only planned contact: {attempt.scheduled_date}; optional time: {attempt.scheduled_time}.')
            attempt.status='completed'; attempt.channel='call'; attempt.outcome='no_answer'
            attempt.completed_at=timezone.now(); attempt.recorded_at=timezone.now(); attempt.performed_by=actor; attempt.save()
            FollowUpAuditEntry.objects.create(case=case,studio=studio,actor=actor,activity=attempt,event='contact_recorded',after={'outcome':'no_answer'})
            next_activity = FollowUpActivity.objects.create(case=case,studio=studio,created_by=actor,scheduled_date=today+timedelta(days=2))
            self.stdout.write(f'2. No answer is a completed attempt; new planned contact: {next_activity.scheduled_date}. Completed history: {case.activities.filter(status="completed").count()}.')
            try:
                with transaction.atomic():
                    FollowUpCase.objects.bulk_create([FollowUpCase(client=case.client,site=site,responsible_studio=sibling,
                        created_by=actor,primary_reason='trial',opening_month=today.replace(day=1))])
            except IntegrityError:
                self.stdout.write('3. PASS: second active case at another studio rejected by the database.')
            else:
                raise CommandError('Duplicate active case was accepted.')
            awaiting = make_case('confirmation')
            awaiting.status='awaiting_confirmation'; awaiting.review_date=today+timedelta(days=3)
            awaiting.purchase_report_note='Synthetic report: renewed in Mindbody; import not yet confirmed.'
            awaiting.purchase_reported_at=timezone.now(); awaiting.purchase_reported_by=actor; awaiting.save()
            self.stdout.write(f'4. Awaiting purchase confirmation: internal review {awaiting.review_date}; planned outreach: {awaiting.activities.filter(status="planned").count()}.')
            restricted = make_case('restricted')
            pending = FollowUpActivity.objects.create(case=restricted,studio=studio,created_by=actor,scheduled_date=today)
            block = ClientContactRestriction.objects.create(client=restricted.client,site=site,studio=studio,
                created_by=actor,reason='Synthetic explicit request to stop outreach.')
            pending.status='cancelled'; pending.cancelled_at=timezone.now(); pending.cancelled_by=actor
            pending.cancellation_note='Client requested no further contact.'; pending.save()
            restricted.status='restricted_review'; restricted.review_date=today; restricted.save()
            FollowUpAuditEntry.objects.create(case=restricted,studio=studio,actor=actor,restriction=block,event='restriction_set')
            try:
                FollowUpActivity.objects.create(case=restricted,studio=sibling,created_by=actor,scheduled_date=today)
            except ValidationError:
                self.stdout.write('5. PASS: site-wide do-not-contact prevents new planned outreach; cancelled history remains.')
            else:
                raise CommandError('Restricted outreach was accepted.')
            transaction.set_rollback(True)
        if before != [model.objects.count() for model in tracked]:
            raise CommandError('Unexpected row-count change after walkthrough rollback.')
        self.stdout.write(self.style.SUCCESS('PASS: all synthetic examples rolled back. No clients, users, cases, contacts or restrictions retained.'))
        self.stdout.write('This verifies persistence only. Guarded actions and atomic workflow services are Phase 3.2; no UI is added in Phase 3.1.')
