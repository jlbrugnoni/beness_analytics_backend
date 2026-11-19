from django.contrib.auth.models import AnonymousUser, Group
from django.test import TestCase
from rest_framework.exceptions import ValidationError
from rest_framework.test import APIClient

from .access import (authorized_studios, resolve_access_payload, scoped_queryset_for_user,
                     scoped_site_navigation_for_user, user_can_access_studio, user_has_global_access)
from .contact_access import is_eligible_contact_user, require_eligible_contact_user
from .models import Client, CustomUser, GroupAccessProfile, Room, Site, Studio, UserAccessProfile

READ = dict(can_view_client_profiles=True, can_view_followup_cases=True, can_view_client_interactions=True)


class LocationFixture(TestCase):
    def setUp(self):
        self.spain = Site.objects.create(name='QA Spain', country_code='ES')
        self.dr = Site.objects.create(name='QA DR', country_code='DO')
        self.estepona = Studio.objects.create(site=self.spain, name='Estepona')
        self.malaga = Studio.objects.create(site=self.spain, name='Malaga')
        self.piantini = Studio.objects.create(site=self.dr, name='Piantini')
        self.other = Studio.objects.create(site=self.dr, name='Other')
        self.user = self.make_user('staff')
        self.profile = UserAccessProfile.objects.get(user=self.user)
        self.rooms = [Room.objects.create(site=studio.site, studio=studio, name='Room')
                      for studio in [self.estepona, self.malaga, self.piantini, self.other]]
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def make_user(self, name, **grants):
        user = CustomUser.objects.create_user(email=f'{name}@example.test', password='test', first_name=name, last_name='Test')
        profile, _ = UserAccessProfile.objects.get_or_create(user=user)
        for name, value in grants.items():
            setattr(profile, name, value)
        profile.save()
        return user

    def ids(self, queryset):
        return set(queryset.values_list('pk', flat=True))


class LocationAccessTests(LocationFixture):
    def test_selected_studio_does_not_grant_sibling_or_site_data(self):
        self.profile.allowed_studios.add(self.estepona)
        Client.objects.create(site=self.spain, name='Same-site client')
        self.assertEqual(self.ids(authorized_studios(self.user)), {self.estepona.pk})
        self.assertEqual(self.ids(scoped_site_navigation_for_user(Site.objects.all(), self.user)), {self.spain.pk})
        self.assertFalse(scoped_queryset_for_user(Site.objects.all(), self.user, site_field='pk').exists())
        self.assertFalse(scoped_queryset_for_user(Client.objects.all(), self.user).exists())
        self.assertFalse(user_can_access_studio(self.user, self.malaga))

    def test_whole_site_and_selected_studio_union_with_future_studio(self):
        self.profile.allowed_sites.add(self.spain)
        self.profile.allowed_studios.add(self.piantini)
        future = Studio.objects.create(site=self.spain, name='Future')
        self.assertEqual(self.ids(authorized_studios(self.user)), {self.estepona.pk, self.malaga.pk, future.pk, self.piantini.pk})
        self.assertFalse(user_can_access_studio(self.user, self.other))

    def test_redundant_selected_studio_does_not_narrow_explicit_site(self):
        self.profile.allowed_sites.add(self.spain)
        self.profile.allowed_studios.add(self.estepona)
        self.assertTrue(user_can_access_studio(self.user, self.malaga))

    def test_requested_intersection_never_expands_and_existing_filters_survive(self):
        self.profile.allowed_sites.add(self.spain)
        self.profile.allowed_studios.add(self.piantini)
        self.assertEqual(self.ids(authorized_studios(self.user, site_id=self.dr.pk)), {self.piantini.pk})
        self.assertFalse(authorized_studios(self.user, studio_id=self.other.pk).exists())
        self.assertFalse(authorized_studios(self.user, site_id=self.dr.pk, studio_id=self.estepona.pk).exists())
        query = Room.objects.filter(studio=self.malaga)
        self.assertEqual(self.ids(scoped_queryset_for_user(query, self.user, studio_field='studio_id')), {self.rooms[1].pk})

    def test_nested_studio_field_and_malformed_cross_site_row(self):
        self.profile.allowed_studios.add(self.estepona)
        Room.objects.create(site=self.dr, studio=self.estepona, name='Malformed')
        self.assertEqual(self.ids(scoped_queryset_for_user(Room.objects.all(), self.user, studio_field='studio_id')), {self.rooms[0].pk})
        queryset = Studio.objects.filter(rooms__isnull=False)
        self.assertEqual(self.ids(scoped_queryset_for_user(queryset, self.user, site_field='rooms__site_id', studio_field='rooms__studio_id')), {self.estepona.pk})

    def test_null_studio_not_authorized_by_inferred_parent(self):
        # A site-only projection models an unattributed/site-wide row.
        self.profile.allowed_studios.add(self.estepona)
        from django.db.models import IntegerField, Value
        query = Site.objects.annotate(attributed_studio=Value(None, output_field=IntegerField()))
        self.assertFalse(scoped_queryset_for_user(query, self.user, site_field='pk', studio_field='attributed_studio', include_null_studio=True).exists())
        self.profile.allowed_sites.add(self.spain)
        self.assertEqual(self.ids(scoped_queryset_for_user(query, self.user, site_field='pk', studio_field='attributed_studio', include_null_studio=True)), {self.spain.pk})

    def test_empty_anonymous_and_inactive_scopes_are_denied(self):
        for user in [self.user, AnonymousUser(), None]:
            self.assertFalse(authorized_studios(user).exists())
        self.user.is_superuser = True
        self.user.is_active = False
        self.user.save()
        self.assertFalse(user_has_global_access(self.user))
        self.assertFalse(authorized_studios(self.user).exists())

    def test_global_legacy_admin_and_superuser_scopes_preserved(self):
        group = Group.objects.get_or_create(name='Admin')[0]
        self.user.groups.add(group)
        self.assertEqual(self.ids(authorized_studios(self.user)), self.ids(Studio.objects.all()))
        self.assertFalse(is_eligible_contact_user(self.user, self.estepona))
        self.user.groups.clear()
        self.user.is_superuser = True
        self.user.save()
        self.assertTrue(is_eligible_contact_user(self.user, self.estepona))
        self.assertFalse(user_can_access_studio(self.user, 987654321))

    def test_revocation_is_not_hidden_by_prefetched_profile(self):
        self.profile.allowed_sites.add(self.spain)
        self.assertTrue(user_can_access_studio(self.user, self.malaga))
        self.profile.allowed_sites.clear()
        self.assertFalse(user_can_access_studio(self.user, self.malaga))
        self.profile.allowed_studios.add(self.estepona)
        self.assertTrue(user_can_access_studio(self.user, self.estepona))
        self.profile.allowed_studios.clear()
        self.assertFalse(user_can_access_studio(self.user, self.estepona))

    def test_payload_distinguishes_explicit_from_display_sites_and_effective_studios(self):
        self.profile.allowed_sites.add(self.spain)
        self.profile.allowed_studios.add(self.piantini)
        payload = resolve_access_payload(self.user)
        self.assertEqual({s['id'] for s in payload['allowed_sites']}, {self.spain.pk, self.dr.pk})
        self.assertEqual(payload['location_scope']['explicit_site_ids'], [self.spain.pk])
        self.assertEqual({s['id'] for s in payload['effective_allowed_studios']}, {self.estepona.pk, self.malaga.pk, self.piantini.pk})
        self.assertEqual(payload['location_scope']['selected_studio_ids'], [self.piantini.pk])

    def test_navigation_list_and_direct_studio_api_do_not_expose_siblings(self):
        self.profile.allowed_studios.add(self.estepona)
        def rows(response):
            self.assertEqual(response.status_code, 200, response.data)
            return response.data.get('results', []) if isinstance(response.data, dict) else response.data
        self.assertEqual({r['id'] for r in rows(self.client.get('/api/data/sites/'))}, {self.spain.pk})
        self.assertEqual({r['id'] for r in rows(self.client.get('/api/data/studios/'))}, {self.estepona.pk})
        self.assertEqual(self.client.get(f'/api/data/studios/{self.malaga.pk}/').status_code, 404)
        self.assertEqual(self.client.get(f'/api/data/rooms/{self.rooms[1].pk}/').status_code, 404)

    def test_studio_lookup_filters_intersect_scope(self):
        self.profile.allowed_sites.add(self.spain)
        self.profile.allowed_studios.add(self.piantini)
        response = self.client.get('/api/data/studios/', {'site': self.dr.pk})
        rows = response.data['results'] if isinstance(response.data, dict) else response.data
        self.assertEqual({row['id'] for row in rows}, {self.piantini.pk})
        response = self.client.get('/api/data/studios/', {'studio': self.other.pk})
        rows = response.data['results'] if isinstance(response.data, dict) else response.data
        self.assertEqual(rows, [])
        self.assertEqual(self.client.get('/api/data/studios/', {'site': 'invalid'}).status_code, 400)

    def test_site_navigation_does_not_authorize_site_write(self):
        self.profile.allowed_studios.add(self.estepona)
        self.profile.can_edit_data = True
        self.profile.save()
        self.assertEqual(self.client.patch(f'/api/data/sites/{self.spain.pk}/', {'name': 'Forbidden'}, format='json').status_code, 404)


class ContactEligibilityTests(LocationFixture):
    def test_recipient_requires_contact_reads_and_scope(self):
        contact = self.make_user('contact', can_contact_clients=True)
        profile = UserAccessProfile.objects.get(user=contact)
        profile.allowed_studios.add(self.estepona)
        self.assertFalse(is_eligible_contact_user(contact, self.estepona))
        UserAccessProfile.objects.filter(user=contact).update(**READ)
        self.assertTrue(is_eligible_contact_user(contact, self.estepona))
        self.assertFalse(is_eligible_contact_user(contact, self.malaga))
        profile.allowed_studios.clear()
        with self.assertRaises(ValidationError):
            require_eligible_contact_user(contact, self.estepona)

    def test_selector_filters_eligibility_and_rechecks_revocation(self):
        self.profile.allowed_studios.add(self.estepona)
        UserAccessProfile.objects.filter(pk=self.profile.pk).update(can_assign_followup_cases=True, **READ)
        eligible = self.make_user('eligible', can_contact_clients=True, **READ)
        UserAccessProfile.objects.get(user=eligible).allowed_studios.add(self.estepona)
        self.make_user('reader', **READ)
        inactive = self.make_user('inactive', can_contact_clients=True, **READ)
        UserAccessProfile.objects.get(user=inactive).allowed_studios.add(self.estepona)
        inactive.is_active = False
        inactive.save()
        out = self.make_user('outside', can_contact_clients=True, **READ)
        UserAccessProfile.objects.get(user=out).allowed_studios.add(self.malaga)
        response = self.client.get('/api/data/followup-assignees/', {'studio': self.estepona.pk})
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual([r['id'] for r in response.data['results']], [eligible.pk])
        self.assertEqual(set(response.data['results'][0]), {'id', 'first_name', 'last_name'})
        self.assertEqual(response['Cache-Control'], 'private, no-store')
        UserAccessProfile.objects.filter(user=eligible).update(can_view_client_interactions=False)
        self.assertEqual(self.client.get('/api/data/followup-assignees/', {'studio': self.estepona.pk}).data['results'], [])
        with self.assertRaises(ValidationError):
            require_eligible_contact_user(eligible, self.estepona)

    def test_selector_permission_scope_and_invalid_parameter_gates(self):
        url = '/api/data/followup-assignees/'
        self.assertEqual(self.client.get(url, {'studio': self.estepona.pk}).status_code, 403)
        UserAccessProfile.objects.filter(pk=self.profile.pk).update(can_assign_followup_cases=True, **READ)
        self.assertEqual(self.client.get(url, {'studio': self.estepona.pk}).status_code, 404)
        self.profile.allowed_studios.add(self.estepona)
        self.assertEqual(self.client.get(url, {'studio': self.malaga.pk}).status_code, 404)
        for params in [{}, {'studio': 'x'}, {'studio': '-2'}]:
            self.assertEqual(self.client.get(url, params).status_code, 400)
        self.assertEqual(self.client.post(url, {'studio': self.estepona.pk}).status_code, 405)

    def test_recipient_prerequisites_can_come_from_group_and_direct_grants(self):
        contact = self.make_user('mixed', can_contact_clients=True)
        UserAccessProfile.objects.get(user=contact).allowed_sites.add(self.spain)
        group = Group.objects.create(name='Case readers')
        gp = GroupAccessProfile.objects.create(group=group, **READ)
        contact.groups.add(group)
        self.assertTrue(is_eligible_contact_user(contact, self.malaga))
        gp.can_view_followup_cases = False
        gp.save()
        self.assertFalse(is_eligible_contact_user(contact, self.malaga))

    def test_stale_recipient_object_does_not_hide_deactivation(self):
        contact = self.make_user('stale', can_contact_clients=True, **READ)
        UserAccessProfile.objects.get(user=contact).allowed_studios.add(self.estepona)
        self.assertTrue(is_eligible_contact_user(contact, self.estepona))
        CustomUser.objects.filter(pk=contact.pk).update(is_active=False)
        self.assertTrue(contact.is_active)  # Caller still holds the earlier object.
        self.assertFalse(is_eligible_contact_user(contact, self.estepona))
