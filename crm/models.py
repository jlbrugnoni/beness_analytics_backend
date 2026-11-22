"""CRM persistence only. Authorized lifecycle operations are added in Phase 3.2.

Row constraints protect bulk writes too. Cross-row/site validation runs on ordinary
save(); trusted transactional services must enforce permission, revision and next-action
rules, since SQL checks cannot express constraints across case/activity/restriction rows.
"""
from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone


class RetainedQuerySet(models.QuerySet):
    def delete(self):
        raise ValidationError('CRM history cannot be deleted; close or cancel it instead.')


class ValidatedModel(models.Model):
    objects = RetainedQuerySet.as_manager()

    def delete(self, *args, **kwargs):
        raise ValidationError('CRM history cannot be deleted; close or cancel it instead.')

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)


def relation(instance, field):
    try:
        return getattr(instance, field) if getattr(instance, f'{field}_id') else None
    except ObjectDoesNotExist:
        return None  # Foreign-key field validation reports the missing reference.


def same_site(instance, errors, field, site_id):
    related = relation(instance, field)
    if related and related.site_id != site_id:
        errors[field] = 'Must belong to the same site.'


def unchanged(instance, fields):
    if not instance.pk:
        return
    old = type(instance).objects.filter(pk=instance.pk).values(*fields).first()
    if old:
        errors = {field: 'Opening/history information cannot be changed.' for field in fields
                  if old[field] != getattr(instance, field)}
        if errors:
            raise ValidationError(errors)


class FollowUpCase(ValidatedModel):
    class Status(models.TextChoices):
        OPEN = 'open', 'Open'
        AWAITING_CONFIRMATION = 'awaiting_confirmation', 'Awaiting purchase confirmation'
        RESTRICTED_REVIEW = 'restricted_review', 'Outreach restricted — manager review'
        CLOSED = 'closed', 'Closed'

    class Reason(models.TextChoices):
        TRIAL = 'trial', 'Trial class'
        NOT_RENEWED_PAID = 'not_renewed_attending_paid', 'Not renewed — attending paid'
        NOT_RENEWED_UNPAID = 'not_renewed_attending_unpaid', 'Not renewed — attending unpaid'
        NOT_RENEWED_INACTIVE = 'not_renewed_inactive', 'Not renewed — inactive'
        NOT_RENEWED_UNKNOWN = 'not_renewed_unknown', 'Not renewed — activity unknown'
        NEW_NON_MEMBER = 'new_non_member', 'New non-member'
        RETAINED_NON_MEMBER = 'retained_non_member', 'Retained non-member'
        ABANDONED_NON_MEMBER = 'abandoned_non_member', 'Abandoned non-member'
        RETURNING_NON_MEMBER = 'returning_other_non_member', 'Returning / other non-member'
        NEW_MEMBER = 'new_member', 'New member'
        RETAINED_MEMBER = 'retained_member', 'Retained member'
        REACTIVATED_MEMBER = 'reactivated_member', 'Reactivated member'
        OTHER = 'other', 'Other'

    class Closure(models.TextChoices):
        PURCHASED = 'purchased_renewed', 'Purchased / renewed'
        COMPLETED = 'followup_completed', 'Follow-up completed'
        NOT_INTERESTED = 'not_interested', 'Not interested'
        UNREACHABLE = 'unable_to_contact', 'Unable to contact'
        MISTAKE = 'created_by_mistake', 'Created by mistake'
        DO_NOT_CONTACT = 'do_not_contact', 'Do not contact'

    client = models.ForeignKey('core_data.Client', on_delete=models.PROTECT, related_name='followup_cases')
    site = models.ForeignKey('core_data.Site', on_delete=models.PROTECT, related_name='followup_cases')
    responsible_studio = models.ForeignKey('core_data.Studio', on_delete=models.PROTECT, related_name='followup_cases')
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='assigned_followup_cases')
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.OPEN)
    primary_reason = models.CharField(max_length=40, choices=Reason.choices)
    working_reason = models.CharField(max_length=40, choices=Reason.choices, blank=True, default='')
    reason_updated_at = models.DateTimeField(null=True, blank=True)
    reason_updated_by = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,blank=True,related_name='updated_followup_reasons')
    reason_updated_studio = models.ForeignKey('core_data.Studio',on_delete=models.PROTECT,null=True,blank=True,related_name='updated_followup_reasons')
    opening_month = models.DateField()
    opening_snapshot = models.JSONField(default=dict, blank=True)
    opening_note = models.TextField(blank=True)
    review_date = models.DateField(null=True, blank=True)
    purchase_report_note = models.TextField(blank=True)
    purchase_reported_at = models.DateTimeField(null=True, blank=True)
    purchase_reported_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='reported_purchase_cases')
    closure_outcome = models.CharField(max_length=24, choices=Closure.choices, blank=True, default='')
    closure_note = models.TextField(blank=True)
    closing_purchase = models.ForeignKey('core_data.ServicePurchase', on_delete=models.SET_NULL, null=True, blank=True, related_name='resolved_followup_cases')
    closing_evidence = models.JSONField(default=dict, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    closed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='closed_followup_cases')
    revision = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='created_followup_cases')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at', '-id']
        constraints = [
            models.UniqueConstraint(fields=['client', 'site'], condition=~Q(status='closed'), name='crm_one_active_client_site'),
            models.CheckConstraint(check=Q(status__in=['open', 'awaiting_confirmation', 'restricted_review', 'closed']), name='crm_case_status_valid'),
            models.CheckConstraint(check=Q(primary_reason__in=['trial','not_renewed_attending_paid','not_renewed_attending_unpaid','not_renewed_inactive','not_renewed_unknown','new_non_member','retained_non_member','abandoned_non_member','returning_other_non_member','new_member','retained_member','reactivated_member','other']), name='crm_case_reason_valid'),
            models.CheckConstraint(check=Q(working_reason='') | Q(working_reason__in=['trial','not_renewed_attending_paid','not_renewed_attending_unpaid','not_renewed_inactive','not_renewed_unknown','new_non_member','retained_non_member','abandoned_non_member','returning_other_non_member','new_member','retained_member','reactivated_member','other']),name='crm_working_reason_valid'),
            models.CheckConstraint(check=Q(working_reason='',reason_updated_at__isnull=True,reason_updated_by__isnull=True,reason_updated_studio__isnull=True) | (~Q(working_reason='') & Q(reason_updated_at__isnull=False,reason_updated_by__isnull=False,reason_updated_studio__isnull=False)),name='crm_reason_review_consistent'),
            models.CheckConstraint(check=Q(closure_outcome__in=['','purchased_renewed','followup_completed','not_interested','unable_to_contact','created_by_mistake','do_not_contact']), name='crm_case_outcome_valid'),
            models.CheckConstraint(check=Q(revision__gte=1), name='crm_case_revision_positive'),
            models.CheckConstraint(check=Q(opening_month__day=1), name='crm_case_month_start'),
            models.CheckConstraint(check=(Q(status='closed', closed_at__isnull=False, closed_by__isnull=False) & ~Q(closure_outcome='')) | (~Q(status='closed') & Q(closed_at__isnull=True, closed_by__isnull=True, closure_outcome='', closure_note='', closing_purchase__isnull=True, closing_evidence={})), name='crm_case_closure_consistent'),
            models.CheckConstraint(check=~Q(status='awaiting_confirmation') | (Q(review_date__isnull=False, purchase_reported_at__isnull=False, purchase_reported_by__isnull=False) & ~Q(purchase_report_note='')), name='crm_case_confirmation_review'),
            models.CheckConstraint(check=Q(status__in=['awaiting_confirmation', 'restricted_review']) | Q(review_date__isnull=True), name='crm_case_review_state'),
            models.CheckConstraint(check=~Q(status='closed') | ~Q(closure_note='') | (Q(closure_outcome='purchased_renewed') & (Q(closing_purchase__isnull=False) | ~Q(closing_evidence={}))), name='crm_case_closure_explanation'),
        ]
        indexes = [models.Index(fields=['responsible_studio', 'status', 'assigned_to'], name='crm_case_studio_owner'), models.Index(fields=['status', 'review_date'], name='crm_case_review_due')]

    @property
    def effective_reason(self):
        return self.working_reason if self.working_reason and self.reason_updated_studio_id==self.responsible_studio_id else self.primary_reason

    def clean(self):
        errors = {}
        same_site(self, errors, 'client', self.site_id)
        same_site(self, errors, 'responsible_studio', self.site_id)
        same_site(self, errors, 'reason_updated_studio', self.site_id)
        if self.opening_month and self.opening_month.day != 1:
            errors['opening_month'] = 'Use the first day of the reference month.'
        if not isinstance(self.opening_snapshot, dict):
            errors['opening_snapshot'] = 'Opening snapshot must be an object.'
        if self.status == self.Status.AWAITING_CONFIRMATION and not self.purchase_report_note.strip():
            errors['purchase_report_note'] = 'Describe the reported purchase.'
        if self.status == self.Status.CLOSED and not self.closure_note.strip() and not (self.closure_outcome == self.Closure.PURCHASED and (self.closing_purchase_id or self.closing_evidence)):
            errors['closure_note'] = 'Explain why the case is closed.'
        if not isinstance(self.closing_evidence,dict):errors['closing_evidence']='Closing evidence must be an object.'
        purchase = relation(self, 'closing_purchase')
        if purchase:
            if purchase.client_id != self.client_id or purchase.site_id != self.site_id:
                errors['closing_purchase'] = 'Purchase must belong to this client and site.'
        if not self.pk and ClientContactRestriction.objects.filter(client_id=self.client_id, site_id=self.site_id, removed_at__isnull=True).exists():
            errors['client'] = 'New cases are blocked by a do-not-contact restriction.'
        if errors:
            raise ValidationError(errors)
        unchanged(self, ['client_id', 'site_id', 'primary_reason', 'opening_month', 'opening_snapshot', 'opening_note', 'created_by_id', 'created_at'])

    def __str__(self):
        return f'Case {self.pk}: client {self.client_id} / site {self.site_id} ({self.status})'


class FollowUpActivity(ValidatedModel):
    class Status(models.TextChoices):
        PLANNED = 'planned', 'Planned'
        COMPLETED = 'completed', 'Completed'
        CANCELLED = 'cancelled', 'Cancelled'

    class Channel(models.TextChoices):
        CALL = 'call', 'Phone call'
        WHATSAPP = 'whatsapp', 'WhatsApp'
        SMS = 'sms', 'SMS'
        EMAIL = 'email', 'Email'
        IN_PERSON = 'in_person', 'In person'
        OTHER = 'other', 'Other'

    class Direction(models.TextChoices):
        OUTBOUND = 'outbound', 'Outbound'
        INBOUND = 'inbound', 'Inbound'

    class Outcome(models.TextChoices):
        AWAITING_REPLY = 'awaiting_reply', 'Awaiting reply'
        CONTACTED = 'contacted', 'Contacted'
        NO_ANSWER = 'no_answer', 'No answer'
        INTERESTED = 'interested', 'Interested'
        NOT_INTERESTED = 'not_interested', 'Not interested'
        ALREADY_BOUGHT = 'already_bought', 'Already bought — reported'
        WRONG_CONTACT = 'wrong_contact', 'Wrong contact information'
        DO_NOT_CONTACT = 'do_not_contact', 'Requested no further outreach'
        OTHER = 'other', 'Other'

    case = models.ForeignKey(FollowUpCase, on_delete=models.PROTECT, related_name='activities')
    # Studio at scheduling/contact time survives later case transfers.
    studio = models.ForeignKey('core_data.Studio', on_delete=models.PROTECT, related_name='followup_activities')
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='assigned_followup_activities')
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PLANNED)
    scheduled_date = models.DateField(null=True, blank=True)
    scheduled_time = models.TimeField(null=True, blank=True)
    channel = models.CharField(max_length=12, choices=Channel.choices, blank=True, default='')
    direction = models.CharField(max_length=8, choices=Direction.choices, default=Direction.OUTBOUND)
    outcome = models.CharField(max_length=20, choices=Outcome.choices, blank=True, default='')
    notes = models.TextField(blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    recorded_at = models.DateTimeField(null=True, blank=True)
    performed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='performed_followup_activities')
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancelled_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='cancelled_followup_activities')
    cancellation_note = models.TextField(blank=True)
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='created_followup_activities')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at', '-id']
        constraints = [
            models.UniqueConstraint(fields=['case'], condition=Q(status='planned'), name='crm_one_planned_activity'),
            models.CheckConstraint(check=Q(status__in=['planned', 'completed', 'cancelled']), name='crm_activity_status_valid'),
            models.CheckConstraint(check=Q(direction__in=['inbound','outbound']), name='crm_activity_direction_valid'),
            models.CheckConstraint(check=Q(channel__in=['','call','whatsapp','sms','email','in_person','other']), name='crm_activity_channel_valid'),
            models.CheckConstraint(check=Q(outcome__in=['','awaiting_reply','contacted','no_answer','interested','not_interested','already_bought','wrong_contact','do_not_contact','other']), name='crm_activity_outcome_valid'),
            models.CheckConstraint(check=~Q(outcome='awaiting_reply') | Q(status='completed',direction='outbound',channel__in=['whatsapp','email','sms']), name='crm_reply_pending_message'),
            models.CheckConstraint(check=Q(scheduled_time__isnull=True) | Q(scheduled_date__isnull=False), name='crm_activity_time_needs_date'),
            models.CheckConstraint(check=~Q(status='planned') | Q(scheduled_date__isnull=False, direction='outbound', outcome='', completed_at__isnull=True, recorded_at__isnull=True, performed_by__isnull=True, cancelled_at__isnull=True, cancelled_by__isnull=True, cancellation_note=''), name='crm_activity_planned_fields'),
            models.CheckConstraint(check=~Q(status='completed') | (Q(completed_at__isnull=False, recorded_at__isnull=False, performed_by__isnull=False, cancelled_at__isnull=True, cancelled_by__isnull=True, cancellation_note='') & ~Q(channel='') & ~Q(outcome='')), name='crm_activity_completed_fields'),
            models.CheckConstraint(check=~Q(status='cancelled') | (Q(cancelled_at__isnull=False, cancelled_by__isnull=False, completed_at__isnull=True, recorded_at__isnull=True, performed_by__isnull=True, outcome='') & ~Q(cancellation_note='')), name='crm_activity_cancelled_fields'),
        ]
        indexes = [models.Index(fields=['studio', 'status', 'scheduled_date'], name='crm_activity_contact_due')]

    @property
    def interaction_state(self):
        if self.status != self.Status.COMPLETED:
            return self.status
        return 'awaiting_reply' if self.outcome == self.Outcome.AWAITING_REPLY and not hasattr(self, 'reply_resolution') else 'completed'

    def clean(self):
        errors = {}
        case = relation(self, 'case')
        if case:
            same_site(self, errors, 'studio', case.site_id)
            if self.status == self.Status.PLANNED:
                if case.status != FollowUpCase.Status.OPEN:
                    errors['status'] = 'Only ordinary open cases can have planned outreach.'
                if self.studio_id != case.responsible_studio_id or self.assigned_to_id != case.assigned_to_id:
                    errors['assigned_to'] = 'Planned activity must match the responsible studio and case owner.'
                if ClientContactRestriction.objects.filter(client_id=case.client_id, site_id=case.site_id, removed_at__isnull=True).exists():
                    errors['case'] = 'Outbound planning is blocked by a do-not-contact restriction.'
        if self.status == self.Status.CANCELLED and not self.cancellation_note.strip():
            errors['cancellation_note'] = 'Explain why the planned activity was cancelled.'
        if errors:
            raise ValidationError(errors)
        if self.pk:
            old = type(self).objects.filter(pk=self.pk).first()
            if old and old.status != self.Status.PLANNED:
                unchanged(self, [field.attname for field in self._meta.concrete_fields if field.name not in ('updated_at',)])
            unchanged(self, ['case_id', 'created_by_id', 'created_at'])


class ClientContactRestriction(ValidatedModel):
    revision = models.PositiveIntegerField(default=1)
    client = models.ForeignKey('core_data.Client', on_delete=models.PROTECT, related_name='contact_restrictions')
    site = models.ForeignKey('core_data.Site', on_delete=models.PROTECT, related_name='contact_restrictions')
    # Originating studio scopes the private explanation; the restriction itself is site-wide.
    studio = models.ForeignKey('core_data.Studio', on_delete=models.PROTECT, related_name='contact_restrictions')
    reason = models.TextField()
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='created_contact_restrictions')
    removed_at = models.DateTimeField(null=True, blank=True)
    removed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='removed_contact_restrictions')
    removal_note = models.TextField(blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['client', 'site'], condition=Q(removed_at__isnull=True), name='crm_one_active_contact_block'),
            models.CheckConstraint(check=~Q(reason=''), name='crm_contact_block_reason'),
            models.CheckConstraint(check=Q(revision__gte=1), name='crm_contact_block_revision'),
            models.CheckConstraint(check=Q(removed_at__isnull=True, removed_by__isnull=True, removal_note='') | (Q(removed_at__isnull=False, removed_by__isnull=False) & ~Q(removal_note='')), name='crm_contact_block_removal'),
        ]

    def clean(self):
        errors = {}
        same_site(self, errors, 'client', self.site_id)
        same_site(self, errors, 'studio', self.site_id)
        if not self.reason.strip():
            errors['reason'] = 'Explain the request to stop outreach.'
        if self.removed_at and not self.removal_note.strip():
            errors['removal_note'] = 'Explain why the restriction was removed.'
        if self.removed_at and self.created_at and self.removed_at < self.created_at:
            errors['removed_at'] = 'Removal cannot precede the restriction.'
        if errors:
            raise ValidationError(errors)
        unchanged(self, ['client_id', 'site_id', 'studio_id', 'reason', 'created_at', 'created_by_id'])
        if self.pk and type(self).objects.filter(pk=self.pk, removed_at__isnull=False).exists():
            unchanged(self, ['removed_at', 'removed_by_id', 'removal_note'])


class AuditQuerySet(RetainedQuerySet):
    def update(self, **kwargs):
        raise ValidationError('Audit entries are append-only.')

    def delete(self):
        raise ValidationError('Audit entries are append-only.')

    def bulk_update(self, objs, fields, batch_size=None):
        raise ValidationError('Audit entries are append-only.')

    def bulk_create(self, objs, *args, **kwargs):
        if kwargs.get('update_conflicts'):
            raise ValidationError('Audit entries are append-only.')
        return super().bulk_create(objs, *args, **kwargs)


class ContactReplyResolution(ValidatedModel):
    """An immutable completion of a sent message; the original contact never changes."""
    activity = models.OneToOneField(FollowUpActivity, on_delete=models.PROTECT, related_name='reply_resolution')
    outcome = models.CharField(max_length=20, choices=[choice for choice in FollowUpActivity.Outcome.choices if choice[0] != 'awaiting_reply'])
    response_notes = models.TextField(blank=True)
    completed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='completed_contact_replies')
    completed_at = models.DateTimeField(default=timezone.now, editable=False)
    objects = AuditQuerySet.as_manager()

    class Meta:
        constraints = [models.CheckConstraint(check=Q(outcome__in=['contacted','no_answer','interested','not_interested','already_bought','wrong_contact','do_not_contact','other']), name='crm_reply_resolution_outcome')]

    def clean(self):
        activity = relation(self, 'activity')
        if activity and (activity.outcome != 'awaiting_reply' or activity.status != 'completed'):
            raise ValidationError({'activity': 'Only an awaiting-reply message can be completed.'})
        if activity and activity.completed_at and self.completed_at and self.completed_at < activity.completed_at:
            raise ValidationError({'completed_at': 'Completion cannot precede the sent message.'})
        if self.outcome in ['other','do_not_contact'] and not self.response_notes.strip():
            raise ValidationError({'response_notes': 'Explain this outcome.'})

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValidationError('Reply completions are append-only.')
        return super().save(*args, **kwargs)


class FollowUpAuditEntry(ValidatedModel):
    class Event(models.TextChoices):
        CREATED = 'created', 'Case created'
        CLAIMED = 'claimed', 'Case claimed'
        ASSIGNED = 'assigned', 'Assignment changed'
        TRANSFERRED = 'transferred', 'Responsible studio changed'
        SCHEDULED = 'scheduled', 'Contact scheduled'
        RESCHEDULED = 'rescheduled', 'Contact rescheduled'
        CONTACT_RECORDED = 'contact_recorded', 'Contact recorded'
        REPLY_COMPLETED = 'reply_completed', 'Reply completed'
        REASON_UPDATED = 'reason_updated', 'Follow-up reason updated'
        AWAITING_CONFIRMATION = 'awaiting_confirmation', 'Awaiting purchase confirmation'
        REVIEW_CHANGED = 'review_changed', 'Internal review changed'
        OUTREACH_RESUMED = 'outreach_resumed', 'Outreach resumed'
        CLOSED = 'closed', 'Case closed'
        REOPENED = 'reopened', 'Case reopened'
        RESTRICTION_SET = 'restriction_set', 'Do-not-contact set'
        RESTRICTION_REMOVED = 'restriction_removed', 'Do-not-contact removed'

    case = models.ForeignKey(FollowUpCase, on_delete=models.PROTECT, related_name='audit_entries')
    studio = models.ForeignKey('core_data.Studio', on_delete=models.PROTECT, related_name='followup_audit_entries')
    activity = models.ForeignKey(FollowUpActivity, on_delete=models.PROTECT, null=True, blank=True, related_name='audit_entries')
    restriction = models.ForeignKey(ClientContactRestriction, on_delete=models.PROTECT, null=True, blank=True, related_name='audit_entries')
    event = models.CharField(max_length=24, choices=Event.choices)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='followup_audit_entries')
    occurred_at = models.DateTimeField(default=timezone.now, editable=False)
    note = models.TextField(blank=True)
    before = models.JSONField(default=dict, blank=True)
    after = models.JSONField(default=dict, blank=True)
    objects = AuditQuerySet.as_manager()

    class Meta:
        ordering = ['occurred_at', 'id']
        constraints = [models.CheckConstraint(check=Q(event__in=['created','claimed','assigned','transferred','scheduled','rescheduled','contact_recorded','reply_completed','reason_updated','awaiting_confirmation','review_changed','outreach_resumed','closed','reopened','restriction_set','restriction_removed']), name='crm_audit_event_valid')]

    def clean(self):
        errors = {}
        case = relation(self, 'case')
        if case:
            same_site(self, errors, 'studio', case.site_id)
            activity = relation(self, 'activity')
            restriction = relation(self, 'restriction')
            if activity and activity.case_id != self.case_id:
                errors['activity'] = 'Activity must belong to this case.'
            if restriction and (restriction.client_id != case.client_id or restriction.site_id != case.site_id):
                errors['restriction'] = 'Restriction must belong to this client and site.'
        for field in ('before', 'after'):
            if not isinstance(getattr(self, field), dict):
                errors[field] = 'Audit metadata must be an object.'
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValidationError('Audit entries are append-only.')
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError('Audit entries are append-only.')


class WorkflowReceipt(ValidatedModel):
    """Actor-scoped successful-action receipts; no request notes or money are stored."""
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='crm_workflow_receipts')
    request_id = models.UUIDField()
    action = models.CharField(max_length=40)
    fingerprint = models.CharField(max_length=64)
    case = models.ForeignKey(FollowUpCase, on_delete=models.PROTECT, null=True, blank=True, related_name='workflow_receipts')
    restriction = models.ForeignKey(ClientContactRestriction, on_delete=models.PROTECT, null=True, blank=True, related_name='workflow_receipts')
    applied_revision = models.PositiveIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    completed_at = models.DateTimeField(null=True, blank=True)
    objects = AuditQuerySet.as_manager()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['actor', 'request_id'], name='crm_receipt_actor_request'),
            models.CheckConstraint(check=(Q(completed_at__isnull=True, case__isnull=True, restriction__isnull=True, applied_revision__isnull=True)
                | (Q(completed_at__isnull=False, applied_revision__isnull=False, applied_revision__gte=1) & (Q(case__isnull=False, restriction__isnull=True) | Q(case__isnull=True, restriction__isnull=False)))), name='crm_receipt_result_consistent'),
        ]

    def clean(self):
        if self.pk and type(self).objects.filter(pk=self.pk, completed_at__isnull=False).exists():
            unchanged(self, [field.attname for field in self._meta.concrete_fields])


class ContactRestrictionAssertion(ValidatedModel):
    """Each explicit opt-out is retained, even when the site-wide flag already exists."""
    restriction = models.ForeignKey(ClientContactRestriction, on_delete=models.PROTECT, related_name='assertions')
    studio = models.ForeignKey('core_data.Studio', on_delete=models.PROTECT, related_name='contact_restriction_assertions')
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='contact_restriction_assertions')
    asserted_at = models.DateTimeField(default=timezone.now, editable=False)
    note = models.TextField()
    objects = AuditQuerySet.as_manager()

    class Meta:
        constraints = [models.CheckConstraint(check=~Q(note=''), name='crm_assertion_note_required')]

    def clean(self):
        restriction = relation(self, 'restriction')
        errors = {}
        if restriction:
            same_site(self, errors, 'studio', restriction.site_id)
        if not (self.note or '').strip():
            errors['note'] = 'Record the explicit request to stop outreach.'
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValidationError('Restriction assertions are append-only.')
        return super().save(*args, **kwargs)


class SourceState(models.Model):
    """Committed source-data revision per studio; no client or monetary data."""
    studio=models.OneToOneField('core_data.Studio',on_delete=models.CASCADE,primary_key=True,related_name='crm_source_state')
    revision=models.PositiveBigIntegerField(default=0)
    changed_at=models.DateTimeField(default=timezone.now)


class StudioFollowUpWorkflow(models.Model):
    studio = models.OneToOneField('core_data.Studio', on_delete=models.PROTECT, related_name='followup_workflow')
    shared_mode = models.BooleanField(default=True)
    revision = models.PositiveIntegerField(default=1)


class StudioFollowUpWorkflowAudit(ValidatedModel):
    objects = AuditQuerySet.as_manager()

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError('Audit entries are append-only.')
        return super().save(*args, **kwargs)

    studio = models.ForeignKey('core_data.Studio', on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    request_id = models.UUIDField()
    previous_shared_mode = models.BooleanField()
    shared_mode = models.BooleanField()
    expected_revision = models.PositiveIntegerField()
    applied_revision = models.PositiveIntegerField()
    changed_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['actor','request_id'], name='crm_workflow_change_request_unique')]
