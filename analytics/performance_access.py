"""Use existing effective grants without the legacy read-time profile creation."""
from functools import wraps
from core_data.access import group_capabilities, user_has_global_access
from core_data.capabilities import ALL_CAPABILITIES, OPERATIONAL_CAPABILITIES, evaluate_capabilities
from core_data.models import UserAccessProfile


def readonly_capabilities(function):
    @wraps(function)
    def wrapped(request, *args, **kwargs):
        user = request.user
        profile = UserAccessProfile.objects.filter(user=user).first()
        grants = {name: bool(user.is_superuser or (profile and getattr(profile, name))) for name in ALL_CAPABILITIES}
        for group in user.groups.select_related('access_profile').all():
            for name, value in group_capabilities(group).items():
                grants[name] |= value
        if user_has_global_access(user):
            grants.update({name: True for name in OPERATIONAL_CAPABILITIES})
        request._analytics_capability_cache = evaluate_capabilities(grants, active=user.is_active)[0]
        return function(request, *args, **kwargs)
    return wrapped
