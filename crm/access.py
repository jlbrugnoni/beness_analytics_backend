"""CRM capabilities intersect current studio grants; roles never imply CRM authority."""
from django.db.models import F, Q
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from core_data.access import authorized_studios, scoped_queryset_for_user, user_has_capability
from core_data.models import CustomUser
from .models import ContactRestrictionAssertion, FollowUpActivity, FollowUpCase


def identifier(value, field):
    if isinstance(value, str) and value.isascii() and value.isdigit():
        value = int(value)
    if type(value) is not int or not 0 < value < 2**63:
        raise ValidationError({field: 'Select a valid identifier.'})
    return value


def has(actor, capability):
    return user_has_capability(actor, capability)


def require(actor, capability):
    if not has(actor, capability):
        raise PermissionDenied('Permission for this follow-up action is required.')


def studio_for(actor, studio_id):
    studio = authorized_studios(actor, studio_id=identifier(studio_id, 'studio_id')).first()
    if not studio:
        raise NotFound('Studio not found.')
    return studio


def visible_cases(actor):
    require(actor, 'can_view_followup_cases')
    rows = scoped_queryset_for_user(FollowUpCase.objects.filter(client__site_id=F('site_id'),
        responsible_studio__site_id=F('site_id')), actor, studio_field='responsible_studio_id')
    if not has(actor, 'can_view_other_cases'):
        from .workflow import shared_studio_ids
        rows = rows.filter(Q(responsible_studio_id__in=shared_studio_ids()) | Q(assigned_to=actor) | Q(assigned_to__isnull=True))
    return rows


def visible_activities(actor):
    # Interaction-history access is studio-scoped, independently of board ownership.
    require(actor, 'can_view_client_interactions')
    return scoped_queryset_for_user(FollowUpActivity.objects.filter(studio__site_id=F('case__site_id'),
        case__client__site_id=F('case__site_id')), actor, site_field='case__site_id', studio_field='studio_id')


def contact_eligible(actor, studio):
    return bool(actor and actor.is_active and has(actor, 'can_contact_clients')
                and authorized_studios(actor, studio_id=studio.pk).exists())


def eligible_assignees(actor, studio_id):
    require(actor, 'can_assign_followup_cases')
    studio = studio_for(actor, studio_id)
    return [user for user in CustomUser.objects.filter(is_active=True).order_by('first_name', 'id')
            if contact_eligible(user, studio)]


def visible_restriction_assertions(actor):
    require(actor, 'can_view_client_interactions')
    return scoped_queryset_for_user(ContactRestrictionAssertion.objects.filter(
        studio__site_id=F('restriction__site_id'), restriction__client__site_id=F('restriction__site_id')),
        actor, site_field='restriction__site_id', studio_field='studio_id')
