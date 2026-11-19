from django.db.models import Q
from django.conf import settings

from .models import GroupAccessProfile, UserAccessProfile, Studio
from .capabilities import ALL_CAPABILITIES, OPERATIONAL_CAPABILITIES, CAPABILITY_REQUIREMENTS, evaluate_capabilities


ACCESS_CAPABILITIES = list(ALL_CAPABILITIES)


DEFAULT_GROUP_CAPABILITIES = {
    "Admin": {
        "can_view_money": True,
        "can_upload_data": True,
        "can_edit_data": True,
        "can_reset_data": True,
        "can_manage_users": True,
        "can_view_admin_logs": True,
    },
    "Manager": {
        "can_view_money": True,
    },
    "Data Operator": {
        "can_upload_data": True,
        "can_edit_data": True,
    },
    "Studio Manager": {},
    "Viewer": {},
}


def capability_payload(**overrides):
    payload = {capability: False for capability in ACCESS_CAPABILITIES}
    payload.update(overrides)
    return payload


def default_capabilities_for_group(group):
    return capability_payload(**DEFAULT_GROUP_CAPABILITIES.get(group.name, {}))


def get_or_create_user_access_profile(user):
    profile, _ = UserAccessProfile.objects.get_or_create(user=user)
    return profile


def group_capabilities(group):
    try:
        profile = group.access_profile
    except GroupAccessProfile.DoesNotExist:
        return default_capabilities_for_group(group)
    return capability_payload(**{
        capability: getattr(profile, capability)
        for capability in ACCESS_CAPABILITIES
    })


def user_has_global_access(user):
    if not user or not user.is_authenticated or not user.is_active:
        return False
    return user.is_superuser or user.groups.filter(name="Admin").exists()


def resolve_access_payload(user):
    groups = list(user.groups.all().order_by("name"))
    profile = get_or_create_user_access_profile(user)
    capabilities = capability_payload()

    sources = {capability: [] for capability in ACCESS_CAPABILITIES}
    if user.is_superuser:
        capabilities = capability_payload(**{capability: True for capability in ACCESS_CAPABILITIES})
        sources = {capability: ["superuser"] for capability in ACCESS_CAPABILITIES}
    else:
        if user_has_global_access(user):
            for capability in OPERATIONAL_CAPABILITIES:
                capabilities[capability] = True
                sources[capability].append("Admin (global)")
        for group in groups:
            group_payload = group_capabilities(group)
            for capability in ACCESS_CAPABILITIES:
                capabilities[capability] = capabilities[capability] or group_payload[capability]
                if group_payload[capability]:
                    sources[capability].append(f"group:{group.name}")
        for capability in ACCESS_CAPABILITIES:
            capabilities[capability] = capabilities[capability] or getattr(profile, capability)
            if getattr(profile, capability):
                sources[capability].append("user")

    granted_capabilities = capabilities.copy()
    capabilities, blocked = evaluate_capabilities(granted_capabilities, active=user.is_active)

    allowed_studios = list(profile.allowed_studios.select_related("site").all().order_by("site__name", "name"))
    allowed_site_ids = set(profile.allowed_sites.values_list("id", flat=True))
    allowed_site_ids.update(studio.site_id for studio in allowed_studios if studio.site_id)
    allowed_sites = list(profile.allowed_sites.model.objects.filter(id__in=allowed_site_ids).order_by("name"))

    effective_studios = list(authorized_studios(user).order_by("site__name", "name"))
    explicit_site_ids = set(profile.allowed_sites.values_list("pk", flat=True))

    return {
        "user": {
            "id": user.id,
            "email": user.email,
            "username": user.username,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "is_staff": user.is_staff,
            "is_superuser": user.is_superuser,
        },
        "language": profile.language,
        "groups": [{"id": group.id, "name": group.name} for group in groups],
        "capabilities": capabilities,
        "active": user.is_active,
        "granted_capabilities": granted_capabilities,
        "blocked_capabilities": blocked,
        "capability_requirements": CAPABILITY_REQUIREMENTS,
        "capability_sources": sources,
        "finance": {
            "enabled": settings.FINANCE_ENABLED,
            "can_enter": bool(settings.FINANCE_ENABLED and user.is_active
                              and capabilities["can_view_money"]
                              and capabilities["can_view_finance"]),
        },
        "location_scope": {
            "has_global_access": user_has_global_access(user),
            "explicit_site_ids": sorted(explicit_site_ids),
            "selected_studio_ids": [studio.pk for studio in allowed_studios],
            "effective_studio_ids": [studio.pk for studio in effective_studios],
        },
        "explicit_allowed_sites": [{"id": site.pk, "name": site.name}
                                   for site in allowed_sites if site.pk in explicit_site_ids],
        "effective_allowed_studios": [{"id": studio.pk, "name": studio.name, "site": studio.site_id,
                                        "site_name": studio.site.name} for studio in effective_studios],
        # Backward-compatible display containers, NOT whole-site authority.
        "allowed_sites": [{"id": site.id, "name": site.name} for site in allowed_sites],
        "allowed_studios": [
            {
                "id": studio.id,
                "name": studio.name,
                "site": studio.site_id,
                "site_name": studio.site.name if studio.site else None,
            }
            for studio in allowed_studios
        ],
        "has_global_access": user_has_global_access(user),
        "django_permissions": list(user.get_all_permissions()),
    }


def user_has_capability(user, capability):
    if not user or not user.is_authenticated or not user.is_active:
        return False
    if capability not in ACCESS_CAPABILITIES:
        return False
    if user.is_superuser:
        return True
    profile = get_or_create_user_access_profile(user)
    granted = capability_payload(**{name: getattr(profile, name) for name in ACCESS_CAPABILITIES})
    for group in user.groups.all():
        for name, value in group_capabilities(group).items():
            granted[name] = granted[name] or value
    if user_has_global_access(user):
        for name in OPERATIONAL_CAPABILITIES:
            granted[name] = True
    effective, _ = evaluate_capabilities(granted)
    return effective[capability]


def location_grants(user):
    """Read explicit grants afresh; navigation parents must never enter this set."""
    if not user or not user.is_authenticated or not user.is_active:
        return False, set(), set()
    if user_has_global_access(user):
        return True, set(), set()
    profile = UserAccessProfile.objects.filter(user=user).first()
    if profile is None:
        return False, set(), set()
    return (False, set(profile.allowed_sites.values_list("pk", flat=True)),
            set(profile.allowed_studios.values_list("pk", flat=True)))


def scoped_queryset_for_user(queryset, user, site_field="site_id", studio_field=None, include_null_studio=False):
    """Authorize whole-site OR selected-studio records, preserving caller filters.

    A site-only record needs an explicit whole-site grant. A selected studio is
    insufficient evidence of access to a site's clients, totals or null-studio data.
    include_null_studio retains its signature for callers; only explicit sites may
    expose null-studio records, never a studio's inferred parent.
    """
    global_access, site_ids, studio_ids = location_grants(user)
    if global_access:
        return queryset
    allowed = Q(**{f"{site_field}__in": site_ids})
    if studio_field and studio_ids:
        # Also match the canonical parent to fail closed on malformed cross-site rows.
        studios_by_site = {}
        for studio_id, site_id in Studio.objects.filter(pk__in=studio_ids).values_list("pk", "site_id"):
            studios_by_site.setdefault(site_id, []).append(studio_id)
        for site_id, ids in studios_by_site.items():
            allowed |= Q(**{site_field: site_id, f"{studio_field}__in": ids})
    return queryset.filter(allowed)


def scoped_site_navigation_for_user(queryset, user, site_field="id"):
    """Display-only site containers; not a record/object authorization helper."""
    global_access, site_ids, studio_ids = location_grants(user)
    if global_access:
        return queryset
    parents = Studio.objects.filter(pk__in=studio_ids).values_list("site_id", flat=True)
    return queryset.filter(**{f"{site_field}__in": site_ids | set(parents)})


def authorized_studios(user, *, site_id=None, studio_id=None):
    """Requested filters intersect the authorized union; they never grant access."""
    queryset = scoped_queryset_for_user(Studio.objects.select_related("site"), user, studio_field="pk")
    if site_id is not None:
        queryset = queryset.filter(site_id=site_id)
    if studio_id is not None:
        queryset = queryset.filter(pk=studio_id)
    return queryset


def user_can_access_studio(user, studio):
    studio_id = getattr(studio, "pk", studio)
    return bool(studio_id and authorized_studios(user, studio_id=studio_id).exists())
