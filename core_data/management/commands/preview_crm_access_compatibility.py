"""Read-only proposals for the later dashboard guard rollout. Never applies grants."""
import json

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from core_data.access import group_capabilities
from core_data.capabilities import DASHBOARD_CAPABILITIES, FEATURE_CAPABILITIES
from core_data.models import UserAccessProfile


class Command(BaseCommand):
    help = "Preview legacy-user dashboard access proposals without changing profiles or grants."

    def handle(self, *args, **options):
        users = []
        for user in get_user_model().objects.order_by('pk'):
            profile = UserAccessProfile.objects.filter(user=user).first()
            groups = list(user.groups.all())
            group_grants = [group_capabilities(group) for group in groups]
            configured = {name: bool((profile and getattr(profile, name)) or any(g[name] for g in group_grants))
                          for name in FEATURE_CAPABILITIES}
            money = bool(user.is_superuser or any(g.name == 'Admin' for g in groups) or
                         (profile and profile.can_view_money) or any(g['can_view_money'] for g in group_grants))
            # Existing endpoints were authenticated-only. This is a review proposal,
            # not evidence that a person needs every previously reachable section.
            proposed = [name for name in DASHBOARD_CAPABILITIES
                        if name != 'can_view_revenue_dashboard' or money] if user.is_active else []
            users.append({
                'user_id': user.pk, 'active': user.is_active, 'superuser': user.is_superuser,
                'profile_exists': profile is not None,
                'explicit_site_count': profile.allowed_sites.count() if profile else 0,
                'selected_studio_count': profile.allowed_studios.count() if profile else 0,
                'configured_feature_grants': [name for name, value in configured.items() if value],
                'proposed_dashboard_grants_for_review': proposed,
                'proposed_client_grants_for_review': ['can_view_client_profiles'] if user.is_active else [],
                'proposed_contact_grants': [],
                'note': 'Technical superuser bypass applies; explicit review still required for ordinary users.'
                        if user.is_superuser else 'Review each proposed grant and location before rollout.',
            })
        self.stdout.write(json.dumps({'read_only': True, 'applied_changes': 0, 'users': users}, indent=2))
