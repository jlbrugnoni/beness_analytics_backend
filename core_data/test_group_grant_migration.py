from importlib import import_module
from django.apps import apps
from django.db import connection
from django.test import TestCase
from .models import CustomUser, UserAccessProfile
from .access import resolve_access_payload

class GroupGrantMigrationTests(TestCase):
    def test_existing_effective_grants_preserved_and_individual_flags_cleared(self):
        user=CustomUser.objects.create_user(email='migration@example.test')
        profile=UserAccessProfile.objects.get_or_create(user=user)[0]
        profile.can_view_client_profiles=True
        profile.can_view_followup_cases=True
        profile.can_update_followup_reason=True
        profile.save()
        before=resolve_access_payload(user)['capabilities']
        from types import SimpleNamespace
        editor=SimpleNamespace(connection=connection)
        import_module('core_data.migrations.0027_move_individual_grants_to_groups').move_grants(apps,editor)
        profile.refresh_from_db()
        self.assertFalse(profile.can_update_followup_reason)
        self.assertEqual(user.groups.count(),1)
        self.assertEqual(resolve_access_payload(user)['capabilities'],before)
