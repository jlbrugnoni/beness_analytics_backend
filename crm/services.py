"""Transactional, permission-checked follow-up actions. No public API or automatic cases.

All writes lock the client before its case, serializing site-wide restrictions and
case operations on databases with row locking. Successful request receipts and
mandatory revisions guard retries; transient database contention returns a conflict.
Return values are internal models, not public DTOs.
"""
from datetime import date, datetime, time
from functools import wraps
import hashlib
import inspect
import json
from uuid import UUID
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from django.core.exceptions import ValidationError as ModelValidationError
from django.db import IntegrityError, OperationalError, transaction
from django.utils import timezone
from rest_framework.exceptions import APIException, NotFound, PermissionDenied, ValidationError

from analytics.client_overview import build_monthly_clients
from core_data.models import Client, CustomUser, ServicePurchase
from core_data.request_scope import scoped_clients
from .access import contact_eligible, has, identifier, require, studio_for, visible_cases
from .models import ClientContactRestriction, FollowUpActivity, FollowUpAuditEntry, FollowUpCase, WorkflowReceipt, ContactRestrictionAssertion, ContactReplyResolution


class Conflict(APIException):
    status_code = 409
    default_detail = 'The follow-up changed or conflicts with existing work. Refresh before trying again.'
    default_code = 'followup_conflict'


def _revision(value):
    if type(value) is not int or value < 1:
        raise ValidationError({'expected_revision': 'Send the positive revision shown when this work was opened.'})
    return value


def _request_id(value):
    try:
        return value if isinstance(value, UUID) else UUID(value)
    except (ValueError, TypeError, AttributeError):
        raise ValidationError({'request_id': 'Send a UUID identifying this single intended action.'})


def _fingerprint(function, kwargs):
    try:
        bound = inspect.signature(function).bind(**kwargs)
    except TypeError:
        raise ValidationError('Provide the required named fields for this action.')
    bound.apply_defaults()
    def encode(value):
        if value is _UNCHANGED:
            return {'unchanged': True}
        if isinstance(value, CustomUser):
            return value.pk
        if isinstance(value, (datetime, date, time)):
            return value.isoformat()
        return value
    payload = {key: encode(value) for key, value in bound.arguments.items() if key!='preview_token' or value is not None}
    # Preserve receipts created before reply scheduling added these optional fields.
    if function.__name__ == 'resolve_contact_reply' and payload.get('next_step') != 'schedule':
        for field in ('contact_date','contact_time'):
            if payload.get(field) is None:payload.pop(field,None)
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def _authorize_replay(actor, receipt, kwargs):
    from .workflow import is_shared,closure_capability
    action = receipt.action
    required = {
        'create_case': 'can_create_followup_cases', 'claim_case': 'can_claim_followup_cases',
        'assign_case': 'can_assign_followup_cases', 'transfer_case': 'can_transfer_followup_cases',
        'resolve_contact_reply': 'can_contact_clients', 'record_contact': 'can_contact_clients', 'reopen_case': 'can_reopen_followup_cases',
        'set_do_not_contact': 'can_contact_clients', 'remove_do_not_contact': 'can_remove_do_not_contact',
    }
    if action not in set(required) | {'schedule_contact','reschedule_review','resume_outreach','report_purchase','close_case','review_reported_purchase','update_followup_reason'}:
        raise PermissionDenied('No replay policy is defined for this action.')
    if action in required:
        require(actor, required[action])
    if 'studio_id' in kwargs:
        studio_for(actor, kwargs['studio_id'])
    if receipt.case_id:
        result = visible_cases(actor).filter(pk=receipt.case_id).first()
        if not result:
            raise NotFound('Follow-up case not found.')
        if action in ('schedule_contact', 'reschedule_review', 'resume_outreach', 'report_purchase', 'review_reported_purchase'):
            _schedule_right(actor, result, kwargs.get('change_note', kwargs.get('note', '')))
        if action == 'update_followup_reason':
            _reason_update_right(actor, result, kwargs.get('note', ''))
        if action in ('record_contact','resolve_contact_reply') and result.assigned_to_id != actor.pk and not is_shared(result.responsible_studio):
            require(actor, 'can_record_other_case_interactions')
        if action == 'resolve_contact_reply':
            _reply_activity(actor, result, kwargs['activity_id'])
            if kwargs.get('next_step') in ('schedule','await_confirmation'):
                _schedule_right(actor,result,kwargs.get('change_note',''))
        if action == 'close_case':
            require(actor, closure_capability(actor,result))
            if result.closure_outcome == 'do_not_contact' or _blocked(result):
                require(actor, 'can_close_do_not_contact_cases')
    else:
        studio = studio_for(actor, kwargs['studio_id'])
        scope = SimpleNamespace(user=actor, query_params={'site': str(studio.site_id), 'studio': str(studio.pk)})
        if not scoped_clients(scope).filter(pk=kwargs['client_id'], site_id=studio.site_id).exists():
            raise NotFound('Client not found in this studio.')
        result = ClientContactRestriction.objects.get(pk=receipt.restriction_id)
    result._crm_replayed = True
    result._crm_applied_revision = receipt.applied_revision
    result._crm_request_id = str(receipt.request_id)
    return result


def operation(function):
    @wraps(function)
    def guarded(*args, request_id=None, **kwargs):
        actor = kwargs.get('actor')
        if args:
            raise ValidationError('Use named workflow arguments.')
        if not actor or not getattr(actor, 'is_authenticated', False):
            raise PermissionDenied('Sign in to manage follow-up work.')
        key = _request_id(request_id)
        if 'case_id' in inspect.signature(function).parameters or function.__name__ == 'remove_do_not_contact':
            _revision(kwargs.get('expected_revision'))
        try:
            with transaction.atomic():
                kwargs['actor'] = CustomUser.objects.get(pk=actor.pk, is_active=True)
                from .workflow import lock_workflow_studios
                lock_workflow_studios(kwargs)
                digest = _fingerprint(function, kwargs)
                try:
                    with transaction.atomic():
                        receipt = WorkflowReceipt(actor=kwargs['actor'], request_id=key,
                            action=function.__name__, fingerprint=digest, created_at=timezone.now())
                        WorkflowReceipt.objects.bulk_create([receipt])
                except IntegrityError:
                    receipt = WorkflowReceipt.objects.select_for_update().get(actor=kwargs['actor'], request_id=key)
                    if receipt.action != function.__name__ or receipt.fingerprint != digest or not receipt.completed_at:
                        raise Conflict('This request identifier belongs to a different or unfinished action.')
                    return _authorize_replay(kwargs['actor'], receipt, kwargs)
                result = function(**kwargs)
                receipt.case = result if isinstance(result, FollowUpCase) else None
                receipt.restriction = result if isinstance(result, ClientContactRestriction) else None
                receipt.applied_revision = result.revision
                receipt.completed_at = timezone.now()
                receipt.save()
                result._crm_replayed = False
                result._crm_applied_revision = result.revision
                result._crm_request_id = str(key)
                return result
        except CustomUser.DoesNotExist:
            raise PermissionDenied('An active user is required.')
        except ModelValidationError as error:
            raise ValidationError(getattr(error, 'message_dict', None) or error.messages)
        except IntegrityError:
            raise Conflict()
        except OperationalError as error:
            code = getattr(error.__cause__, 'pgcode', None)
            sqlite_code = getattr(error.__cause__, 'sqlite_errorname', '')
            if code in ('40001', '40P01', '55P03') or sqlite_code.startswith(('SQLITE_BUSY', 'SQLITE_LOCKED')):
                raise Conflict('Storage is busy. Retry the same request identifier; refresh if the work has changed.',code='storage_busy')
            raise
    return guarded


def studio_timezone(studio):
    # Explicit mapping for the current sites; transfer within a site retains wall time.
    zones = {'ES': 'Europe/Madrid', 'DO': 'America/Santo_Domingo'}
    zone = zones.get(studio.site.country_code)
    if not zone:
        raise ValidationError('Configure a local timezone for this site before scheduling follow-up.')
    return ZoneInfo(zone)


def local_date(studio):
    return timezone.localdate(timezone=studio_timezone(studio))


def _day(value, field='contact_date'):
    try:
        if isinstance(value, datetime):
            raise ValueError
        day = value if isinstance(value, date) else date.fromisoformat(value)
        if not 1900 <= day.year <= 2100:
            raise ValueError
        return day
    except (TypeError, ValueError):
        raise ValidationError({field: 'Provide a valid calendar date.'})


def _time(value):
    if value in ('', None):
        return None
    try:
        result = value if isinstance(value, time) else time.fromisoformat(value)
        if result.tzinfo is not None:
            raise ValueError
        return result
    except (TypeError, ValueError):
        raise ValidationError({'contact_time': 'Provide a local time without a timezone.'})


def _note(value, field='note', required=True):
    if not isinstance(value, str) or len(value) > 10000 or (required and not value.strip()):
        raise ValidationError({field: 'Provide a short explanation.'})
    return value.strip()


def _lock_case(actor, case_id, expected_revision=None):
    case_id = identifier(case_id, 'case_id')
    case = visible_cases(actor).filter(pk=case_id).first()
    if not case:
        raise NotFound('Follow-up case not found.')
    Client.objects.select_for_update().get(pk=case.client_id, site_id=case.site_id)
    case = visible_cases(actor).select_for_update(of=('self',)).select_related('responsible_studio__site', 'client').filter(pk=case_id).first()
    if not case:
        raise NotFound('Follow-up case not found.')
    if _revision(expected_revision) != case.revision:
        raise Conflict()
    return case


def _blocked(case):
    return ClientContactRestriction.objects.filter(client_id=case.client_id, site_id=case.site_id, removed_at__isnull=True).exists()


def _active(case):
    if case.status == FollowUpCase.Status.CLOSED:
        raise ValidationError('Reopen the closed case before changing its work.')


def _reason_update_right(actor, case, note):
    from .workflow import is_shared
    require(actor, 'can_update_followup_reason')
    if not is_shared(case.responsible_studio) and case.assigned_to_id != actor.pk:
        _note(note, 'note')


def _schedule_right(actor, case, note):
    from .workflow import is_shared
    if (is_shared(case.responsible_studio) or case.assigned_to_id == actor.pk) and has(actor, 'can_contact_clients'):
        return
    require(actor, 'can_manage_other_case_activities')
    _note(note, 'change_note')


def _event(actor, case, event, *, note='', before=None, after=None, activity=None, restriction=None, studio=None):
    return FollowUpAuditEntry.objects.create(case=case, studio=studio or case.responsible_studio, actor=actor,
        event=event, occurred_at=timezone.now(), note=note, before=before or {}, after=after or {}, activity=activity, restriction=restriction)


def _pending(case):
    return case.activities.filter(status='planned').first()


def _finish(case):
    plans = list(case.activities.filter(status='planned'))
    if (case.status == 'open' and len(plans) != 1) or (case.status != 'open' and plans):
        raise ValidationError('The case must have a contact plan, an internal review, or a closed/restricted state.')
    if plans and (plans[0].studio_id != case.responsible_studio_id or plans[0].assigned_to_id != case.assigned_to_id):
        raise ValidationError('The contact plan must match the case studio and owner.')
    if case.status == 'open' and _blocked(case):
        raise ValidationError('Outreach is restricted for this client.')
    previous = case.revision
    case.revision += 1
    case.updated_at = timezone.now()
    case.full_clean()
    fields = ('responsible_studio_id','assigned_to_id','status','review_date','purchase_report_note',
        'purchase_reported_at','purchase_reported_by_id','closure_outcome','closure_note','closing_purchase_id','closing_evidence',
        'closed_at','closed_by_id','working_reason','reason_updated_at','reason_updated_by_id','reason_updated_studio_id','revision','updated_at')
    if FollowUpCase.objects.filter(pk=case.pk,revision=previous).update(**{field:getattr(case,field) for field in fields}) != 1:
        raise Conflict()
    return case


def _cancel(actor, case, reason):
    pending = _pending(case)
    if pending:
        pending.status = 'cancelled'; pending.cancelled_at = timezone.now(); pending.cancelled_by = actor
        pending.cancellation_note = reason; pending.save()
    return pending


def _plan(actor, case, contact_date, contact_time=None, note=''):
    if case.status != 'open' or _blocked(case):
        raise ValidationError('This case cannot receive outbound contact plans.')
    day, clock = _day(contact_date), _time(contact_time)
    local_date(case.responsible_studio)  # Fail closed for an unconfigured timezone.
    pending = _pending(case)
    before = {'date': str(pending.scheduled_date), 'time': str(pending.scheduled_time) if pending.scheduled_time else None} if pending else {}
    if pending:
        pending.scheduled_date = day; pending.scheduled_time = clock; pending.save()
    else:
        pending = FollowUpActivity.objects.create(case=case, studio=case.responsible_studio, assigned_to=case.assigned_to,
            created_by=actor, created_at=timezone.now(), scheduled_date=day, scheduled_time=clock)
    _event(actor, case, 'rescheduled' if before else 'scheduled', activity=pending, note=note,
        before=before, after={'date': str(day), 'time': str(clock) if clock else None})
    return pending


def _recipient(user_id, studio):
    user = CustomUser.objects.filter(pk=identifier(user_id, 'assigned_to_id'), is_active=True).first()
    if not contact_eligible(user, studio):
        raise ValidationError({'assigned_to': 'Select an eligible contact user for this studio.'})
    return user


def _creation_recipient(actor, studio, assigned_to_id):
    if assigned_to_id is None:
        return None
    if str(assigned_to_id) == str(actor.pk) and has(actor, 'can_claim_followup_cases'):
        return _recipient(actor.pk, studio)
    require(actor, 'can_assign_followup_cases')
    return _recipient(assigned_to_id, studio)


@operation
def create_case(*, actor, client_id, studio_id, opening_month, contact_date, contact_time=None, assigned_to_id=None, note='', preview_token=None):
    require(actor, 'can_create_followup_cases')
    studio = studio_for(actor, studio_id)
    from .workflow import is_shared
    if is_shared(studio) and assigned_to_id is not None:raise ValidationError('Individual assignments are inactive in shared mode.')
    month = _day(opening_month, 'opening_month')
    if month.day != 1 or month > local_date(studio).replace(day=1):
        raise ValidationError({'opening_month': 'Select a current or past reference month, using its first day.'})
    scope = SimpleNamespace(user=actor, query_params={'site': str(studio.site_id), 'studio': str(studio.pk)})
    client = scoped_clients(scope).filter(pk=identifier(client_id, 'client_id'), site_id=studio.site_id).first()
    if not client:
        raise NotFound('Client not found in this studio.')
    Client.objects.select_for_update().get(pk=client.pk)
    if ClientContactRestriction.objects.filter(client=client, site_id=client.site_id, removed_at__isnull=True).exists():
        raise ValidationError('New follow-up cases are blocked by a do-not-contact restriction.')
    if FollowUpCase.objects.filter(client=client, site_id=client.site_id).exclude(status='closed').exists():
        raise Conflict('An active follow-up already exists for this client and site.',code='active_case_exists')
    rows = build_monthly_clients(scope, client_id=client.pk, month=month)['results']
    if not rows:
        raise NotFound('Client situation not found.')
    row = rows[0]
    if preview_token is not None:
        from .creation import validate_preview
        validate_preview(preview_token,actor,client.pk,studio.pk,month,row)
    membership = row['membership']; trial = row['trial']
    reason = row['category']
    if reason == 'not_renewed':
        reason = 'not_renewed_' + (membership['not_renewed_activity']['status'] or 'unknown')
    note = _note(note, required=reason == 'other')
    latest = row['latest_imported_facts']['last_qualifying_non_trial_purchase']
    source = membership['source_purchase']
    # No client contacts, monetary fields, purchase arrays or free-form source notes.
    snapshot = {'schema_version': 1, 'month': str(month), 'origin_studio_id': studio.pk, 'category': row['category'],
        'activity': membership['not_renewed_activity']['status'], 'is_provisional': row['is_provisional'],
        'source_membership_purchase_id': source['id'] if source else None,
        'membership_expiration_date': source['expiration_date'] if source else None,
        'trial_attendance_date': trial['first_attended_date'],
        'latest_non_trial_purchase_id': latest['id'] if latest else None,
        'latest_non_trial_purchase_date': latest['date'] if latest else None,
        'warning_codes': row['evidence_warnings']}
    case = FollowUpCase.objects.create(client=client, site=client.site, responsible_studio=studio,
        assigned_to=_creation_recipient(actor, studio, assigned_to_id), primary_reason=reason, opening_month=month,
        opening_snapshot=snapshot, opening_note=note, created_by=actor, created_at=timezone.now())
    _event(actor, case, 'created', after={'reason': reason, 'month': str(month), 'assigned_to_id': case.assigned_to_id})
    _plan(actor, case, contact_date, contact_time)
    return _finish(case)


@operation
def claim_case(*, actor, case_id, expected_revision=None):
    require(actor, 'can_claim_followup_cases')
    case = _lock_case(actor, case_id, expected_revision); _active(case)
    from .workflow import is_shared
    if is_shared(case.responsible_studio):raise ValidationError('Individual assignments are inactive in shared mode.')
    if case.assigned_to_id is not None:
        raise Conflict('Only an unassigned case can be claimed.')
    case.assigned_to = _recipient(actor.pk, case.responsible_studio)
    _sync_owner(case)
    _event(actor, case, 'claimed', after={'assigned_to_id': actor.pk})
    return _finish(case)


def _sync_owner(case):
    pending = _pending(case)
    if pending:
        # Use the in-memory new owner/studio for validation, before saving parent.
        pending.case = case; pending.assigned_to = case.assigned_to; pending.studio = case.responsible_studio; pending.save()


@operation
def assign_case(*, actor, case_id, assigned_to_id=None, note='', expected_revision=None):
    require(actor, 'can_assign_followup_cases')
    case = _lock_case(actor, case_id, expected_revision); _active(case)
    from .workflow import is_shared
    if is_shared(case.responsible_studio):raise ValidationError('Individual assignments are inactive in shared mode.')
    before = case.assigned_to_id
    case.assigned_to = _recipient(assigned_to_id, case.responsible_studio) if assigned_to_id is not None else None
    _sync_owner(case)
    _event(actor, case, 'assigned', note=_note(note, required=False), before={'assigned_to_id': before}, after={'assigned_to_id': case.assigned_to_id})
    return _finish(case)


_UNCHANGED = object()


@operation
def transfer_case(*, actor, case_id, studio_id, assigned_to_id=_UNCHANGED, note='', expected_revision=None):
    require(actor, 'can_transfer_followup_cases')
    case = _lock_case(actor, case_id, expected_revision); _active(case)
    destination = studio_for(actor, studio_id)
    if destination.site_id != case.site_id:
        raise ValidationError('A case can only transfer within its existing site.')
    explanation = _note(note)
    before = {'studio_id': case.responsible_studio_id, 'assigned_to_id': case.assigned_to_id}
    local_date(destination)
    from .workflow import is_shared
    if is_shared(destination) and assigned_to_id is not _UNCHANGED:raise ValidationError('Keep the stored assignment unchanged when transferring to a shared studio.')
    if assigned_to_id is _UNCHANGED:
        if case.assigned_to_id and not is_shared(destination):
            _recipient(case.assigned_to_id, destination)
    elif assigned_to_id is None:
        case.assigned_to = None  # Transfer may explicitly return work to unassigned.
    else:
        require(actor, 'can_assign_followup_cases')
        case.assigned_to = _recipient(assigned_to_id, destination)
    case.responsible_studio = destination
    _sync_owner(case)  # Same-site local calendar date/time are preserved exactly.
    _event(actor, case, 'transferred', note=explanation, before=before,
        after={'studio_id': destination.pk, 'assigned_to_id': case.assigned_to_id, 'timing': 'local_date_time_unchanged'})
    return _finish(case)


@operation
def schedule_contact(*, actor, case_id, contact_date, contact_time=None, change_note='', expected_revision=None):
    case = _lock_case(actor, case_id, expected_revision); _active(case)
    _schedule_right(actor, case, change_note)
    _plan(actor, case, contact_date, contact_time, _note(change_note, required=False))
    return _finish(case)


def _await(actor, case, review_date, note):
    _cancel(actor, case, 'Awaiting purchase confirmation; outreach paused.')
    if _blocked(case) or case.status == 'restricted_review':
        raise ValidationError('Resolve restricted review before changing to purchase confirmation.')
    case.status='awaiting_confirmation'; case.review_date=_day(review_date, 'review_date')
    case.purchase_report_note=_note(note, 'purchase_note'); case.purchase_reported_at=timezone.now(); case.purchase_reported_by=actor
    _event(actor, case, 'awaiting_confirmation', note=case.purchase_report_note, after={'review_date': str(case.review_date)})


@operation
def report_purchase(*, actor, case_id, review_date, note, expected_revision=None):
    case = _lock_case(actor, case_id, expected_revision); _active(case)
    _schedule_right(actor, case, note)
    _await(actor, case, review_date, note)
    return _finish(case)


@operation
def reschedule_review(*, actor, case_id, review_date, note='', expected_revision=None):
    case = _lock_case(actor, case_id, expected_revision); _active(case)
    _schedule_right(actor, case, note)
    if case.status not in ('awaiting_confirmation', 'restricted_review'):
        raise ValidationError('This case has no internal review work.')
    before = str(case.review_date) if case.review_date else None
    case.review_date = _day(review_date, 'review_date')
    _event(actor, case, 'review_changed', note=_note(note, required=False), before={'review_date': before}, after={'review_date': str(case.review_date)})
    return _finish(case)


@operation
def resume_outreach(*, actor, case_id, contact_date, contact_time=None, note, expected_revision=None):
    case = _lock_case(actor, case_id, expected_revision); _active(case)
    _schedule_right(actor, case, note)
    if case.status not in ('awaiting_confirmation', 'restricted_review') or _blocked(case):
        raise ValidationError('Outreach cannot resume in the current state.')
    explanation = _note(note)
    before = case.status; case.status='open'; case.review_date=None
    _plan(actor, case, contact_date, contact_time, explanation)
    _event(actor, case, 'outreach_resumed', note=explanation, before={'status': before}, after={'status': 'open'})
    return _finish(case)


@operation
def review_reported_purchase(*, actor, case_id, action, note, review_date=None, contact_date=None, contact_time=None, expected_revision=None):
    """An explicit internal review decision, never an actual client interaction."""
    case=_lock_case(actor,case_id,expected_revision)
    _schedule_right(actor,case,note)
    if case.status!='awaiting_confirmation' or _blocked(case):
        raise ValidationError('Only unrestricted purchase-confirmation cases can use this review action.')
    explanation=_note(note)
    if action=='postpone':
        if contact_date is not None or contact_time is not None:raise ValidationError('Postponing requires only a review date.')
        day=_day(review_date,'review_date')
        if day<local_date(case.responsible_studio):raise ValidationError({'review_date':'Choose today or a later review date.'})
        before=case.review_date
        case.review_date=day
        _event(actor,case,'review_changed',note=explanation,before={'review_date':str(before)},after={'review_date':str(day)})
    elif action=='resume':
        if review_date is not None:raise ValidationError('Resuming requires a next contact date.')
        day=_day(contact_date)
        if day<local_date(case.responsible_studio):raise ValidationError({'contact_date':'Choose today or a later contact date.'})
        case.status='open';case.review_date=None
        _plan(actor,case,day,contact_time,explanation)
        _event(actor,case,'outreach_resumed',note=explanation,before={'status':'awaiting_confirmation'},after={'status':'open'})
    else:raise ValidationError({'action':'Select postpone or resume.'})
    return _finish(case)


def _qualifying_purchase(actor, case, purchase_id):
    if purchase_id is None:
        raise ValidationError('An imported qualifying purchase is required; reported purchases await confirmation.')
    from core_data.access import scoped_queryset_for_user
    purchases = ServicePurchase.objects.select_related('pricing_option', 'studio').filter(
        pk=identifier(purchase_id, 'purchase_id'), client_id=case.client_id, site_id=case.site_id)
    if not has(actor, 'can_view_cross_studio_confirmation'):
        # Hidden and nonexistent evidence have the same response: no ID-probing oracle.
        purchases = scoped_queryset_for_user(purchases, actor, studio_field='studio_id')
    purchase = purchases.first()
    if (not purchase or (purchase.studio_id and purchase.studio.site_id != case.site_id)
            or purchase.pricing_option.site_id != case.site_id):
        raise ValidationError('Qualifying purchase evidence is unavailable.')
    return _validate_resolution_purchase(case, purchase)


def _resolution_reference_day(value):
    try:
        return date.fromisoformat(value)
    except (ValueError,TypeError):
        raise ValidationError('The opening reference needs review before confirming a purchase.')


def _validate_resolution_purchase(case, purchase):
    """Shared validation for explicitly selected evidence and scoped candidate previews."""
    option = purchase.pricing_option
    positive = purchase.quantity > 0 or (purchase.quantity == 0 and purchase.total_amount > 0)
    if (not positive or option.is_trial_class or purchase.sale_date > local_date(case.responsible_studio)
            or (case.primary_reason == 'trial' and purchase.total_amount <= 0)):
        raise ValidationError('This purchase does not satisfy the follow-up objective.')
    snapshot = case.opening_snapshot
    if not isinstance(snapshot,dict):
        raise ValidationError('The opening reference needs review before confirming a purchase.')
    membership_reason = case.primary_reason.startswith('not_renewed') or case.primary_reason in ('new_member', 'retained_member', 'reactivated_member')
    if membership_reason:
        start = purchase.activation_date or purchase.sale_date
        expiry = purchase.expiration_date
        previous_expiry = snapshot.get('membership_expiration_date')
        if (not option.track_retention or not expiry or expiry < case.opening_month or (expiry - start).days + 1 < 15
                or (previous_expiry and expiry <= _resolution_reference_day(previous_expiry))
                or purchase.pk == snapshot.get('source_membership_purchase_id')):
            raise ValidationError('Renewal follow-up requires a new qualifying membership, not an extra class purchase.')
    baseline = snapshot.get('trial_attendance_date') if case.primary_reason == 'trial' else str(case.opening_month)
    if not membership_reason and purchase.sale_date < _resolution_reference_day(baseline or str(case.opening_month)):
        raise ValidationError('This purchase predates the follow-up objective.')
    if case.primary_reason != 'trial' and purchase.pk == snapshot.get('latest_non_trial_purchase_id'):
        raise ValidationError('The purchase already present at opening is not new resolution evidence.')
    if purchase.first_seen_import_id and not purchase.last_seen_import_id:
        raise ValidationError('The latest import supporting this purchase was removed; review the source before confirming.',code='import_evidence_removed')
    return purchase


def _close(actor, case, outcome, note='', purchase_id=None):
    _active(case)
    from .workflow import closure_capability
    require(actor, closure_capability(actor,case))
    restricted = _blocked(case) or case.status == 'restricted_review'
    if restricted:
        require(actor, 'can_close_do_not_contact_cases')
    if outcome not in FollowUpCase.Closure.values:
        raise ValidationError({'outcome': 'Select a closure outcome.'})
    if outcome == 'do_not_contact' and not _blocked(case):
        raise ValidationError('Set the client restriction before closing for do not contact.')
    if outcome != 'purchased_renewed' and purchase_id is not None:
        raise ValidationError('Purchase evidence is only used for Purchased / renewed.')
    purchase = _qualifying_purchase(actor, case, purchase_id) if outcome == 'purchased_renewed' else None
    explanation = _note(note, required=purchase is None)
    _cancel(actor, case, 'Case closed; remaining outreach cancelled.')
    case.status='closed'; case.review_date=None; case.closure_outcome=outcome; case.closure_note=explanation
    case.closed_at=timezone.now(); case.closed_by=actor; case.closing_purchase=purchase
    from .evidence import capture_evidence
    case.closing_evidence=capture_evidence(purchase) if purchase else {}
    _event(actor, case, 'closed', note=explanation, after={'outcome': outcome, 'supported_purchase': bool(purchase), 'evidence':case.closing_evidence})


@operation
def close_case(*, actor, case_id, outcome, note='', purchase_id=None, expected_revision=None):
    case = _lock_case(actor, case_id, expected_revision)
    _close(actor, case, outcome, note, purchase_id)
    return _finish(case)


@operation
def reopen_case(*, actor, case_id, contact_date, contact_time=None, note, assigned_to_id=_UNCHANGED, expected_revision=None):
    require(actor, 'can_reopen_followup_cases')
    case = _lock_case(actor, case_id, expected_revision)
    if case.status != 'closed' or _blocked(case):
        raise ValidationError('This case cannot be reopened.')
    if FollowUpCase.objects.filter(client_id=case.client_id, site_id=case.site_id).exclude(status='closed').exclude(pk=case.pk).exists():
        raise Conflict('Another active follow-up already exists for this client and site.')
    explanation = _note(note)
    before = {'outcome': case.closure_outcome, 'closed_at': case.closed_at.isoformat(), 'assigned_to_id': case.assigned_to_id,'closing_evidence':case.closing_evidence}
    from .workflow import is_shared
    if is_shared(case.responsible_studio) and assigned_to_id is not _UNCHANGED:raise ValidationError('Keep the stored assignment unchanged in shared mode.')
    if assigned_to_id is _UNCHANGED:
        if case.assigned_to_id and not is_shared(case.responsible_studio):
            _recipient(case.assigned_to_id, case.responsible_studio)
    elif assigned_to_id is None:
        if case.assigned_to_id is not None:
            require(actor, 'can_assign_followup_cases')
        case.assigned_to = None
    elif str(assigned_to_id) != str(case.assigned_to_id):
        case.assigned_to = _creation_recipient(actor, case.responsible_studio, assigned_to_id)
    else:
        case.assigned_to = _recipient(assigned_to_id, case.responsible_studio)
    case.status='open'; case.closed_at=None; case.closed_by=None; case.closure_outcome=''; case.closure_note=''; case.closing_purchase=None; case.closing_evidence={}
    _plan(actor, case, contact_date, contact_time, explanation)
    _event(actor, case, 'reopened', note=explanation, before=before, after={'status': 'open', 'assigned_to_id': case.assigned_to_id})
    return _finish(case)


def _restrict(actor, client, studio, note):
    explanation = _note(note)
    restriction = ClientContactRestriction.objects.select_for_update().filter(client=client, site=client.site, removed_at__isnull=True).first()
    if restriction:
        previous = restriction.revision
        restriction.revision += 1
        if ClientContactRestriction.objects.filter(pk=restriction.pk,revision=previous,removed_at__isnull=True).update(revision=restriction.revision) != 1:
            raise Conflict()
    else:
        restriction = ClientContactRestriction.objects.create(client=client, site=client.site, studio=studio,
            created_by=actor, created_at=timezone.now(), reason=explanation)
    ContactRestrictionAssertion.objects.create(restriction=restriction,studio=studio,actor=actor,
        asserted_at=timezone.now(),note=explanation)
    case = FollowUpCase.objects.select_for_update().filter(client=client, site=client.site).exclude(status='closed').first()
    if case:
        _cancel(actor, case, 'Site-wide outreach restriction; manager review required.')
        if case.status != 'restricted_review':
            case.review_date=local_date(case.responsible_studio)
        case.status='restricted_review'
        _event(actor, case, 'restriction_set', restriction=restriction, studio=studio)
        _finish(case)
    else:
        previous = FollowUpCase.objects.filter(client=client, site=client.site).first()
        if previous:
            _event(actor, previous, 'restriction_set', restriction=restriction, studio=studio)
    return restriction


@operation
def set_do_not_contact(*, actor, client_id, studio_id, note):
    require(actor, 'can_contact_clients')
    studio = studio_for(actor, studio_id)
    scope = SimpleNamespace(user=actor, query_params={'site': str(studio.site_id), 'studio': str(studio.pk)})
    client = scoped_clients(scope).filter(pk=identifier(client_id, 'client_id'), site_id=studio.site_id).first()
    if not client:
        raise NotFound('Client not found in this studio.')
    Client.objects.select_for_update().get(pk=client.pk)
    return _restrict(actor, client, studio, note)


@operation
def remove_do_not_contact(*, actor, client_id, studio_id, restriction_id, expected_revision, note):
    require(actor, 'can_remove_do_not_contact')
    studio = studio_for(actor, studio_id)
    scope = SimpleNamespace(user=actor, query_params={'site': str(studio.site_id), 'studio': str(studio.pk)})
    client = scoped_clients(scope).filter(pk=identifier(client_id, 'client_id'), site_id=studio.site_id).first()
    if not client:
        raise NotFound('Client not found in this studio.')
    Client.objects.select_for_update().get(pk=client.pk)
    restriction = ClientContactRestriction.objects.select_for_update().filter(pk=identifier(restriction_id, 'restriction_id'), client=client, site=client.site, removed_at__isnull=True).first()
    if not restriction:
        raise NotFound('Active restriction not found.')
    if _revision(expected_revision) != restriction.revision:
        raise Conflict()
    restriction.removed_at=timezone.now(); restriction.removed_by=actor; restriction.removal_note=_note(note)
    restriction.revision += 1; restriction.full_clean()
    fields = ('removed_at','removed_by_id','removal_note','revision')
    if ClientContactRestriction.objects.filter(pk=restriction.pk,revision=expected_revision,removed_at__isnull=True).update(
            **{field:getattr(restriction,field) for field in fields}) != 1:
        raise Conflict()
    case = FollowUpCase.objects.select_for_update().filter(client=client, site=client.site).exclude(status='closed').first()
    if case:
        _event(actor, case, 'restriction_removed', restriction=restriction, studio=studio)
        _finish(case)  # Manager review remains; never resumes/schedules automatically.
    else:
        previous = FollowUpCase.objects.filter(client=client, site=client.site).first()
        if previous:
            _event(actor, previous, 'restriction_removed', restriction=restriction, studio=studio)
    return restriction


@operation
def record_contact(*, actor, case_id, channel, direction, outcome, next_step, activity_id=None, occurred_at=None,
                   notes='', contact_date=None, contact_time=None, review_date=None, purchase_note='',
                   closure_outcome=None, closure_note='', purchase_id=None, change_note='', expected_revision=None):
    require(actor, 'can_contact_clients')
    case = _lock_case(actor, case_id, expected_revision); _active(case)
    from .workflow import is_shared
    shared=is_shared(case.responsible_studio)
    other = case.assigned_to_id != actor.pk and not shared
    if other:
        require(actor, 'can_record_other_case_interactions')
    if direction not in FollowUpActivity.Direction.values or channel not in FollowUpActivity.Channel.values or outcome not in FollowUpActivity.Outcome.values:
        raise ValidationError('Select a valid channel, direction and outcome.')
    if outcome == 'awaiting_reply' and other:
        _note(change_note, 'change_note')
    if outcome == 'awaiting_reply' and (direction != 'outbound' or channel not in ('whatsapp','email','sms') or next_step not in ('preserve','schedule')):
        raise ValidationError('Awaiting reply is only available for sent WhatsApp, email or SMS messages; preserve or schedule the next action.')
    if direction == 'outbound' and (case.status != 'open' or _blocked(case)):
        raise ValidationError('Outbound outreach is paused or restricted.')
    if outcome == 'do_not_contact' and next_step != 'restrict' and not (next_step == 'preserve' and direction == 'inbound' and _blocked(case)):
        raise ValidationError('A request to stop outreach must set the site-wide restriction.')
    if next_step == 'restrict' and outcome != 'do_not_contact':
        raise ValidationError('Record the explicit opt-out outcome before restricting outreach.')
    if outcome == 'already_bought' and next_step not in ('await_confirmation', 'preserve') and not (next_step == 'close' and closure_outcome == 'purchased_renewed' and purchase_id is not None):
        raise ValidationError('A reported purchase must await confirmation.')
    now = timezone.now()
    occurred_at = occurred_at or now
    if not isinstance(occurred_at, datetime) or timezone.is_naive(occurred_at) or occurred_at > now:
        raise ValidationError({'occurred_at': 'Provide an actual contact time, with timezone, no later than now.'})
    notes = _note(notes, required=False)
    if next_step == 'preserve':
        incoming_review = direction == 'inbound' and case.status in ('awaiting_confirmation', 'restricted_review')
        if (not other and not shared and not incoming_review and outcome != 'awaiting_reply') or activity_id is not None:
            raise ValidationError('Preserve the existing next action only for unscheduled coverage or incoming contact during review.')
    elif next_step in ('schedule', 'await_confirmation'):
        _schedule_right(actor, case, change_note)
    elif next_step not in ('close', 'restrict'):
        raise ValidationError('Choose the next contact, purchase review, closure or permitted coverage action.')
    if activity_id is not None:
        activity = case.activities.filter(pk=identifier(activity_id, 'activity_id'), status='planned').first()
        if not activity or direction != 'outbound':
            raise ValidationError('Select this case’s current planned outbound contact.')
    else:
        activity = FollowUpActivity(case=case, studio=case.responsible_studio, assigned_to=case.assigned_to, created_by=actor, created_at=now)
    activity.status='completed'; activity.channel=channel; activity.direction=direction; activity.outcome=outcome
    activity.completed_at=occurred_at; activity.recorded_at=now; activity.performed_by=actor; activity.notes=notes; activity.save()
    _event(actor, case, 'contact_recorded', activity=activity, after={'direction': direction, 'channel': channel, 'outcome': outcome, 'next_step': next_step})
    if next_step == 'schedule':
        _plan(actor, case, contact_date, contact_time, _note(change_note, required=False))
    elif next_step == 'await_confirmation':
        _await(actor, case, review_date, purchase_note)
    elif next_step == 'close':
        _close(actor, case, closure_outcome, closure_note, purchase_id)
    elif next_step == 'restrict' or (next_step == 'preserve' and outcome == 'do_not_contact'):
        _restrict(actor, case.client, case.responsible_studio, notes)
        case.refresh_from_db()
        return case  # Restriction operation already advances the case revision.
    return _finish(case)


def _reply_activity(actor, case, activity_id):
    from .access import visible_activities
    activity = visible_activities(actor).filter(case=case, pk=identifier(activity_id, 'activity_id'), status='completed', outcome='awaiting_reply').first()
    if not activity:
        raise NotFound('Awaiting-reply interaction not found.')
    return activity


@operation
def resolve_contact_reply(*, actor, case_id, activity_id, outcome, response_notes='', change_note='',
                          next_step='preserve', review_date=None, purchase_note='', contact_date=None, contact_time=None, expected_revision=None):
    require(actor, 'can_contact_clients')
    case = _lock_case(actor, case_id, expected_revision)
    activity = _reply_activity(actor, case, activity_id)
    from .workflow import is_shared
    if not is_shared(case.responsible_studio) and case.assigned_to_id != actor.pk:
        require(actor, 'can_record_other_case_interactions')
        _note(change_note, 'change_note')
    if ContactReplyResolution.objects.filter(activity=activity).exists():
        raise Conflict('This interaction has already been completed.')
    if outcome not in FollowUpActivity.Outcome.values or outcome == 'awaiting_reply':
        raise ValidationError('Choose a final interaction outcome.')
    if next_step not in ('preserve','schedule','await_confirmation','restrict'):
        raise ValidationError('Keep or schedule the next interaction, or record a purchase/opt-out.')
    if outcome == 'do_not_contact' and next_step != 'restrict':
        raise ValidationError('A request to stop outreach must set the site-wide restriction.')
    if next_step == 'restrict' and outcome != 'do_not_contact':
        raise ValidationError('Only an explicit opt-out can restrict outreach.')
    if next_step == 'await_confirmation' and outcome != 'already_bought':
        raise ValidationError('Purchase review requires a reported purchase.')
    if outcome == 'already_bought' and case.status == 'open' and next_step != 'await_confirmation':
        raise ValidationError('A reported purchase must await confirmation.')
    if case.status == 'closed' and next_step != 'preserve':
        raise ValidationError('Reopen the case before changing its work.')
    if next_step != 'schedule' and (contact_date is not None or contact_time is not None):
        raise ValidationError('Contact dates require the schedule next step.')
    notes = _note(response_notes, required=outcome in ('other','do_not_contact'))
    resolution = ContactReplyResolution.objects.create(activity=activity,outcome=outcome,response_notes=notes,completed_by=actor,completed_at=timezone.now())
    _event(actor,case,'reply_completed',activity=activity,studio=activity.studio,
           after={'resolution_id':resolution.pk,'outcome':outcome},note=notes)
    if next_step == 'schedule':
        _schedule_right(actor,case,change_note)
        _plan(actor,case,contact_date,contact_time,_note(change_note,required=False))
    elif next_step == 'await_confirmation':
        _schedule_right(actor,case,change_note)
        _await(actor,case,review_date,purchase_note)
    elif next_step == 'restrict':
        _restrict(actor,case.client,case.responsible_studio,notes)
        case.refresh_from_db()
        return case
    return _finish(case)


@operation
def update_followup_reason(*,actor,case_id,target_reason,source_version,note='',expected_revision=None):
    case=_lock_case(actor,case_id,expected_revision)
    _reason_update_right(actor,case,note)
    from .contacts import contact_context
    from .freshness import freshness
    request=SimpleNamespace(user=actor,query_params={'site':str(case.site_id),'studio':str(case.responsible_studio_id)})
    if freshness(request)['version']!=source_version:raise Conflict('Imported information changed. Refresh before updating the reason.')
    context=contact_context(request,case.pk);review=context['reason_update']
    if not review['eligible']:raise ValidationError('Review the current status and any purchase evidence before updating the reason.')
    if target_reason!=review['target_reason']:raise Conflict('The current client classification changed. Refresh before updating the reason.')
    if freshness(request)['version']!=source_version:raise Conflict('Imported information changed during review. Refresh the case.')
    before=case.effective_reason
    case.working_reason=target_reason;case.reason_updated_at=timezone.now();case.reason_updated_by=actor;case.reason_updated_studio=case.responsible_studio
    _event(actor,case,'reason_updated',note=_note(note,required=False),before={'reason':before},
        after={'reason':target_reason,'original_reason':case.primary_reason,'month':review['month'],'source_version':source_version})
    return _finish(case)
