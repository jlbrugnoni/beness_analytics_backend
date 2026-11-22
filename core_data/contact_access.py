"""Shared recipient checks for future CRM services and assignment selectors."""
from django.contrib.auth import get_user_model
from rest_framework.exceptions import ValidationError

from .access import user_can_access_studio, user_has_capability


def is_eligible_contact_user(user, studio):
    # Re-read the persisted recipient: a stale selector/user object may predate
    # deactivation, removed group membership or revoked studio/read permissions.
    if not user or not user.is_authenticated or not user.pk:
        return False
    current = get_user_model().objects.filter(pk=user.pk, is_active=True).first()
    # can_contact_clients includes case/profile/interaction reading prerequisites.
    return bool(current and user_can_access_studio(current, studio)
                and user_has_capability(current, "can_contact_clients"))


def require_eligible_contact_user(user, studio):
    """Recheck at mutation time; a previous selector response is never authority."""
    if not is_eligible_contact_user(user, studio):
        raise ValidationError({"assignee": "Select an active contact user authorized for this studio."})
    return user


def eligible_contact_users(studio):
    # Resolve current grants per candidate, including prerequisites split across groups.
    return [user for user in get_user_model().objects.filter(is_active=True).order_by("first_name", "last_name", "pk")
            if is_eligible_contact_user(user, studio)]
