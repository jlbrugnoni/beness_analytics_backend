import json
from io import StringIO

from django.contrib.auth.models import Group
from django.core.management import call_command
from django.test import TestCase, SimpleTestCase
from django.test.utils import CaptureQueriesContext
from django.db import connection
from rest_framework.test import APIRequestFactory, APIClient

from .access import group_capabilities, resolve_access_payload, user_has_capability
from .access_management import save_access_profile
from .capabilities import (ALL_CAPABILITIES, CAPABILITY_REQUIREMENTS, FEATURE_CAPABILITIES,
                           OPERATIONAL_CAPABILITIES, evaluate_capabilities)
from .models import CustomUser, GroupAccessProfile, UserAccessProfile
from .serializers import GroupAccessProfileSerializer, UserAccessProfileSerializer

READ = dict(can_view_client_profiles=True, can_view_followup_cases=True, can_view_client_interactions=True)


class CapabilityRuleTests(SimpleTestCase):
    def test_catalog_is_valid_and_acyclic(self):
        self.assertEqual(len(ALL_CAPABILITIES), len(set(ALL_CAPABILITIES)))
        for name, req in CAPABILITY_REQUIREMENTS.items():
            self.assertIn(name, ALL_CAPABILITIES)
            self.assertTrue(set(req['all_of'] + req['any_of']) <= set(ALL_CAPABILITIES))
        effective, blocked = evaluate_capabilities(dict.fromkeys(ALL_CAPABILITIES, True))
        self.assertTrue(all(effective.values()))
        self.assertEqual(blocked, {})

    def test_coverage_and_coordination_remain_independent(self):
        effective, _ = evaluate_capabilities({**READ, 'can_view_other_cases': True,
            'can_manage_other_case_activities': True, 'can_record_other_case_interactions': True})
        self.assertTrue(effective['can_manage_other_case_activities'])
        self.assertFalse(effective['can_record_other_case_interactions'])
        self.assertFalse(effective['can_contact_clients'])

    def test_restricted_close_requires_ordinary_close(self):
        grants = {**READ, 'can_close_do_not_contact_cases': True}
        self.assertFalse(evaluate_capabilities(grants)[0]['can_close_do_not_contact_cases'])
        for permission in ['can_close_own_followup_cases', 'can_close_other_followup_cases']:
            self.assertTrue(evaluate_capabilities({**grants, permission: True})[0]['can_close_do_not_contact_cases'])

    def test_assignment_close_reopen_do_not_require_contact(self):
        for name in ['can_assign_followup_cases', 'can_transfer_followup_cases',
                     'can_close_own_followup_cases', 'can_close_other_followup_cases', 'can_reopen_followup_cases']:
            effective, _ = evaluate_capabilities({**READ, name: True})
            self.assertTrue(effective[name])
            self.assertFalse(effective['can_contact_clients'])

    def test_reason_update_requires_case_read_but_not_contact(self):
        flag='can_update_followup_reason'
        self.assertFalse(evaluate_capabilities({flag:True})[0][flag])
        effective,_=evaluate_capabilities({**READ,flag:True})
        self.assertTrue(effective[flag])
        self.assertFalse(effective['can_contact_clients'])
        self.assertFalse(effective['can_manage_other_case_activities'])

    def test_money_and_export_dependencies(self):
        effective, blocked = evaluate_capabilities({'can_view_revenue_dashboard': True, 'can_export_client_data': True})
        self.assertFalse(effective['can_view_revenue_dashboard'])
        self.assertEqual(blocked['can_export_client_data']['all_of'], ['can_view_client_dashboard'])


class CRMCapabilityTests(TestCase):
    def setUp(self):
        self.user = CustomUser.objects.create_user(email='crm@example.test', password='test', first_name='CRM', last_name='Test')
        self.profile = UserAccessProfile.objects.get_or_create(user=self.user)[0]

    def grant(self, **grants):
        UserAccessProfile.objects.filter(pk=self.profile.pk).update(**grants)
        self.profile.refresh_from_db()

    def test_new_flags_default_false_on_both_profiles(self):
        group = Group.objects.create(name='New editable role')
        profile = GroupAccessProfile.objects.create(group=group)
        for name in FEATURE_CAPABILITIES:
            self.assertFalse(getattr(profile, name))
            self.assertFalse(getattr(self.profile, name))

    def test_contact_is_blocked_without_reads_and_payload_explains(self):
        self.grant(can_contact_clients=True)
        payload = resolve_access_payload(self.user)
        self.assertTrue(payload['granted_capabilities']['can_contact_clients'])
        self.assertFalse(payload['capabilities']['can_contact_clients'])
        self.assertEqual(payload['blocked_capabilities']['can_contact_clients']['all_of'],
                         ['can_view_followup_cases', 'can_view_client_interactions'])
        self.assertFalse(user_has_capability(self.user, 'can_contact_clients'))

    def test_direct_and_inherited_prerequisites_combine_and_revoke(self):
        group = Group.objects.create(name='Readers')
        gp = GroupAccessProfile.objects.create(group=group, **READ)
        self.user.groups.add(group)
        self.grant(can_contact_clients=True)
        self.assertTrue(user_has_capability(self.user, 'can_contact_clients'))
        gp.can_view_client_interactions = False
        gp.save()
        self.assertFalse(user_has_capability(self.user, 'can_contact_clients'))
        self.grant(can_view_client_interactions=True)
        self.assertTrue(user_has_capability(self.user, 'can_contact_clients'))
        self.user.groups.remove(group)
        self.assertFalse(user_has_capability(self.user, 'can_contact_clients'))

    def test_direct_off_does_not_deny_inherited_grant(self):
        group = Group.objects.create(name='Contact')
        GroupAccessProfile.objects.create(group=group, can_contact_clients=True, **READ)
        self.user.groups.add(group)
        self.assertTrue(user_has_capability(self.user, 'can_contact_clients'))
        payload = resolve_access_payload(self.user)
        self.assertEqual(payload['capability_sources']['can_contact_clients'], ['group:Contact'])

    def test_admin_is_legacy_only_but_explicit_crm_grants_work(self):
        group = Group.objects.get_or_create(name='Admin')[0]
        self.user.groups.add(group)
        for name in OPERATIONAL_CAPABILITIES:
            self.assertTrue(user_has_capability(self.user, name))
        for name in FEATURE_CAPABILITIES:
            self.assertFalse(user_has_capability(self.user, name))
            self.assertFalse(group_capabilities(group)[name])
        GroupAccessProfile.objects.update_or_create(group=group, defaults={'can_contact_clients': True, **READ})
        self.assertTrue(user_has_capability(self.user, 'can_contact_clients'))

    def test_active_superuser_and_inactive_user(self):
        self.user.is_superuser = True
        self.user.save()
        self.assertTrue(all(resolve_access_payload(self.user)['capabilities'].values()))
        self.user.is_active = False
        self.user.save()
        self.assertFalse(any(resolve_access_payload(self.user)['capabilities'].values()))
        self.assertFalse(user_has_capability(self.user, 'can_contact_clients'))
        self.assertFalse(user_has_capability(self.user, 'unknown_flag'))

    def test_user_serializer_keeps_raw_grants_and_effective_metadata(self):
        serializer = UserAccessProfileSerializer(self.profile, data={'can_contact_clients': True}, partial=True)
        self.assertTrue(serializer.is_valid(), serializer.errors)
        serializer.save()
        data = UserAccessProfileSerializer(self.profile).data
        self.assertTrue(data['can_contact_clients'])
        self.assertFalse(data['effective_access']['capabilities']['can_contact_clients'])
        self.assertIn('capability_requirements', data['effective_access'])

    def test_group_edit_revision_and_audit_path(self):
        group = Group.objects.create(name='Editable')
        profile = GroupAccessProfile.objects.create(group=group)
        serializer = GroupAccessProfileSerializer(profile, data={'can_contact_clients': True, 'expected_revision': 1}, partial=True)
        self.assertTrue(serializer.is_valid(), serializer.errors)
        saved = save_access_profile(serializer, self.user)
        self.assertEqual(saved.revision, 2)
        self.assertTrue(GroupAccessProfileSerializer(saved).data['can_contact_clients'])
        stale = GroupAccessProfileSerializer(saved, data={'expected_revision': 1, 'can_contact_clients': False}, partial=True)
        self.assertTrue(stale.is_valid())
        with self.assertRaises(Exception) as error:
            save_access_profile(stale, self.user)
        self.assertEqual(error.exception.status_code, 409)
        saved.refresh_from_db()
        self.assertTrue(saved.can_contact_clients)

    def test_superuser_edit_protection_preserved(self):
        self.user.is_superuser = True
        self.user.save()
        actor = CustomUser.objects.create_user(email='actor@example.test', password='test', first_name='A', last_name='B')
        request = APIRequestFactory().patch('/')
        request.user = actor
        serializer = UserAccessProfileSerializer(self.profile, data={'can_contact_clients': True}, partial=True, context={'request': request})
        with self.assertRaises(Exception) as error:
            serializer.is_valid(raise_exception=True)
        self.assertEqual(error.exception.status_code, 403)

    def test_compatibility_preview_never_creates_profiles_or_grants(self):
        self.profile.delete()
        before = UserAccessProfile.objects.count()
        out = StringIO()
        with CaptureQueriesContext(connection) as queries:
            call_command('preview_crm_access_compatibility', stdout=out)
        self.assertFalse(any(query['sql'].lstrip().upper().startswith(('INSERT', 'UPDATE', 'DELETE', 'ALTER', 'CREATE')) for query in queries))
        result = json.loads(out.getvalue())
        self.assertEqual(result['applied_changes'], 0)
        self.assertTrue(result['read_only'])
        self.assertEqual(UserAccessProfile.objects.count(), before)
        self.assertEqual(result['users'][0]['proposed_contact_grants'], [])
        self.assertFalse(result['users'][0]['profile_exists'])

    def test_management_api_requires_manage_users_and_round_trips_flags(self):
        client = APIClient()
        client.force_authenticate(self.user)
        url = f'/api/data/user-access-profiles/{self.profile.pk}/'
        self.assertEqual(client.patch(url, {'can_contact_clients': True}, format='json').status_code, 403)
        self.grant(can_manage_users=True)
        response = client.patch(url, {'can_contact_clients': True, 'expected_revision': self.profile.revision}, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data['can_contact_clients'])
        self.assertFalse(response.data['effective_access']['capabilities']['can_contact_clients'])
        self.assertIn('can_contact_clients', response.data['effective_access']['blocked_capabilities'])
        response = client.get('/api/data/me/permissions/')
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data['capabilities']['can_contact_clients'])
