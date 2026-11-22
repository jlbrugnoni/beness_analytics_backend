from datetime import date, time
from decimal import Decimal
from unittest.mock import patch

from django.test import TestCase, SimpleTestCase
from django.urls import get_resolver, reverse
from rest_framework.test import APIClient

from analytics.access import POLICIES
from analytics.classification import membership_transition, post_expiration_activity
from analytics.models import ClientStudioMonthlyMetric, MembershipMonthStatus
from core_data.models import (AttendanceClassMatch, AttendanceVisit, Client, CustomUser, PricingOption,
                              ScheduledClass, ServicePurchase, Site, Studio, StudioClosure, UserAccessProfile)


class AnalyticsAccessTests(TestCase):
    def setUp(self):
        self.site = Site.objects.create(name='Access QA', country_code='ES')
        self.a = Studio.objects.create(site=self.site, name='Allowed')
        self.b = Studio.objects.create(site=self.site, name='Hidden')
        self.user = CustomUser.objects.create_user(email='reader@example.test', password='test')
        self.profile = UserAccessProfile.objects.get_or_create(user=self.user)[0]
        self.profile.allowed_studios.add(self.a)
        self.client = APIClient()
        self.client.force_authenticate(self.user)
        self.shared = Client.objects.create(site=self.site, name='Shared Client', mindbody_id='shared')
        self.hidden = Client.objects.create(site=self.site, name='Hidden Client', mindbody_id='hidden')
        for i, (studio, client, amount) in enumerate([(self.a,self.shared,10), (self.b,self.shared,900), (self.b,self.hidden,800)]):
            ClientStudioMonthlyMetric.objects.create(site=self.site, studio=studio, client=client, month=date(2026,5,1),
                attended_visits=1, total_bookings=1, general_sales_spending=amount, first_visit_date=date(2026,5,10),last_visit_date=date(2026,5,10))
            visit=AttendanceVisit.objects.create(site=self.site, visit_studio=studio, client=client,
                natural_key=f'qa-{i}',current_row_hash=f'qa-{i}',visit_date=date(2026,5,10),visit_time_raw='08:00',revenue=amount)
            AttendanceClassMatch.objects.create(attendance_visit=visit, match_method='unmatched')
        self.params={'site':self.site.pk,'date_from':'2026-05-01','date_to':'2026-05-31','month':'2026-05','period':'month','metric_period':'month'}

    def grant(self, *names):
        UserAccessProfile.objects.filter(pk=self.profile.pk).update(**{n:True for n in names})

    def get(self,name,**params):
        return self.client.get(reverse(name), {**self.params,**params})

    def test_every_registered_analytics_route_has_an_explicit_guard(self):
        from analytics.urls import urlpatterns
        names=set()
        for pattern in urlpatterns:
            # DRF's generated handler closes over the decorated function.
            callback = pattern.callback
            handler = callback.cls.get if hasattr(callback.cls,'get') else callback.cls.post
            functions=[c.cell_contents for c in (handler.__closure__ or ()) if callable(c.cell_contents)]
            for function in functions:
                if function.__name__ in POLICIES:
                    self.assertTrue(hasattr(function,'__wrapped__'))
                    names.add(function.__name__)
        self.assertEqual(names,set(POLICIES))

    def test_ungranted_endpoints_deny_before_payload_or_rebuild(self):
        from analytics.urls import urlpatterns
        for pattern in urlpatterns:
            path=str(pattern.pattern).replace('<int:client_id>',str(self.shared.pk)).replace('<int:snapshot_id>','1')
            url='/api/data/analytics/'+path
            methods=pattern.callback.cls.http_method_names
            response=self.client.get(url,self.params) if 'get' in methods else self.client.post(url,self.params,format='json')
            self.assertEqual(response.status_code,403,(url,response.data))

    def test_studio_only_directory_search_profile_and_history(self):
        self.grant('can_view_client_dashboard','can_view_client_profiles','can_view_money')
        directory=self.get('analytics-client-directory')
        self.assertEqual(directory.status_code,200,directory.data)
        self.assertEqual(directory.data['count'],1)
        self.assertEqual(directory.data['results'][0]['total_spending'],10)
        self.assertEqual(directory.data['rankings'],{})
        search=self.client.get(reverse('analytics-client-search'),{'q':'Client','site':self.site.pk})
        self.assertEqual([r['id'] for r in search.data['results']],[self.shared.pk])
        profile=self.client.get(reverse('analytics-client-profile',args=[self.shared.pk]),self.params)
        self.assertEqual(profile.status_code,200,profile.data)
        self.assertEqual(profile.data['lifetime']['total_spending'],10)
        self.assertEqual(profile.data['scope']['studio_ids'],[self.a.pk])
        history=self.client.get(reverse('analytics-client-history',args=[self.shared.pk]),{'type':'attendance'})
        self.assertEqual(history.data['count'],1)
        self.assertEqual(history.data['results'][0]['studio'],'Allowed')
        self.assertEqual(self.client.get(reverse('analytics-client-profile',args=[self.hidden.pk]),self.params).status_code,404)
        self.assertEqual(self.client.get(f'/api/data/clients/{self.hidden.pk}/').status_code,404)

    def test_selection_narrows_all_metrics_even_with_whole_site_grant(self):
        self.profile.allowed_sites.add(self.site)
        self.grant('can_view_client_dashboard','can_view_money')
        response=self.get('analytics-client-directory',studio=self.a.pk)
        self.assertEqual(response.data['results'][0]['total_spending'],10)
        self.assertEqual(response.data['scope']['studio_ids'],[self.a.pk])
        self.assertEqual(response.data['results'][0]['attended_visits'],1)

    def test_forged_and_invalid_filters_are_denied(self):
        self.grant('can_view_client_dashboard','can_view_occupancy_dashboard')
        self.assertEqual(self.get('analytics-client-directory',studio=self.b.pk).status_code,404)
        self.assertEqual(self.get('analytics-dashboard-occupancy',studio=self.b.pk).status_code,404)
        self.assertEqual(self.get('analytics-client-directory',site='bad').status_code,400)
        self.assertEqual(self.get('analytics-client-directory',studio=-1).status_code,400)

    def test_occupancy_unresolved_aggregate_is_scoped(self):
        self.grant('can_view_occupancy_dashboard')
        for studio,capacity in [(self.a,10),(self.b,900)]:
            ScheduledClass.objects.create(site=self.site,studio=studio,name='Class',class_date=date(2026,5,10),
                start_time=time(8),end_time=time(9),capacity=capacity,status='scheduled')
        response=self.get('analytics-dashboard-occupancy',mode='monthly')
        self.assertEqual(response.status_code,200,response.data)
        data=response.data['current']['occupation']
        self.assertEqual(data['scheduled_capacity'],10)
        self.assertEqual(data['unresolved_attended_visits'],1)
        trends=self.get('analytics-dashboard-weekly-trends')
        self.assertEqual(trends.status_code,200,trends.data)
        for row in trends.data['weeks']:
            self.assertNotIn('converted_members',row)
            self.assertNotIn('active_clients',row)
            self.assertNotIn('average_revenue_per_attended_visit',row)

    def test_bundles_do_not_leak_ungranted_domains(self):
        self.grant('can_view_conversion_dashboard')
        response=self.get('analytics-dashboard-monthly')
        self.assertEqual(response.status_code,200,response.data)
        self.assertEqual(response.data['current']['retention'],{})
        self.assertEqual(response.data['current']['revenue'],{})
        self.assertNotIn('summary',response.data['current'])
        self.assertEqual(response.data['current']['conversion']['rows'],[])
        weekly=self.get('analytics-dashboard-weekly')
        self.assertEqual(weekly.status_code,200,weekly.data)
        self.assertEqual(weekly.data['current']['attendance'],{})
        self.assertEqual(weekly.data['current']['occupation'],{})
        trend=self.get('analytics-dashboard-monthly-trends')
        for row in trend.data['months']:
            self.assertNotIn('retained_members',row)
            self.assertNotIn('sales_revenue',row)

    def test_retention_auxiliary_activity_and_purchase_history_are_studio_scoped(self):
        self.grant('can_view_retention_dashboard','can_view_client_profiles','can_view_money')
        option=PricingOption.objects.create(site=self.site,name='Visible product',track_retention=True)
        purchase=ServicePurchase.objects.create(site=self.site,studio=self.a,client=self.shared,pricing_option=option,
            natural_key='p1',current_row_hash='p1',sale_date=date(2026,4,1),expiration_date=date(2026,5,1),total_amount=10)
        ServicePurchase.objects.create(site=self.site,studio=self.b,client=self.shared,pricing_option=option,
            natural_key='p2',current_row_hash='p2',sale_date=date(2026,5,10),total_amount=900)
        status=MembershipMonthStatus.objects.create(site=self.site,studio=self.a,client=self.shared,month=date(2026,5,1),
            status='not_renewed',source_purchase=purchase,membership_value=10)
        response=self.get('analytics-retention-followup')
        self.assertEqual(response.status_code,200,response.data)
        row=response.data['rows'][0]
        self.assertEqual(row['tracked_membership_purchase_count'],1)
        self.assertEqual(row['lifetime_membership_value'],10)
        self.assertEqual(row['post_expiration_attendance_count'],1)
        self.assertEqual(row['post_expiration_revenue'],10)
        history=self.client.get(reverse('analytics-retention-purchase-history',args=[status.pk]),self.params)
        self.assertEqual(history.data['count'],1)
        self.assertEqual(history.data['purchases'][0]['amount'],10)

    def test_inaccessible_source_purchase_does_not_leak_from_authorized_snapshot(self):
        self.grant('can_view_retention_dashboard','can_view_client_profiles','can_view_money')
        option=PricingOption.objects.create(site=self.site,name='Hidden source product',track_retention=True)
        source=ServicePurchase.objects.create(site=self.site,studio=self.b,client=self.shared,pricing_option=option,
            natural_key='hidden-source',current_row_hash='hidden-source',sale_date=date(2026,4,1),expiration_date=date(2026,5,1),total_amount=9876)
        status=MembershipMonthStatus.objects.create(site=self.site,studio=self.a,client=self.shared,month=date(2026,5,1),
            status='not_renewed',source_purchase=source,membership_value=9876)
        response=self.get('analytics-retention-followup')
        self.assertEqual(response.status_code,200,response.data)
        self.assertEqual(response.data['rows'][0]['service'],'N/A')
        self.assertIsNone(response.data['rows'][0]['total_amount'])
        self.assertNotIn('9876',str(response.data))
        history=self.client.get(reverse('analytics-client-history',args=[self.shared.pk]),{'type':'membership'})
        self.assertIsNone(history.data['results'][0]['amount'])
        self.assertIsNone(history.data['results'][0]['service'])
        details=self.client.get(reverse('analytics-retention-followup-activity',args=[status.pk]),self.params)
        self.assertEqual(details.status_code,404)

    def test_aggregate_retention_requires_profile_for_names_and_dialogs(self):
        self.grant('can_view_retention_dashboard')
        MembershipMonthStatus.objects.create(site=self.site,studio=self.a,client=self.shared,month=date(2026,5,1),status='not_renewed')
        response=self.get('analytics-retention')
        self.assertEqual(response.status_code,200,response.data)
        self.assertEqual(response.data['not_renewed_members'],1)
        self.assertEqual(response.data['not_renewed_clients'],[])
        self.assertEqual(self.get('analytics-retention-followup').status_code,403)
        self.assertEqual(self.get('analytics-dashboard-monthly-retention-tables').status_code,403)

    def test_csv_error_path_and_revoked_money(self):
        denied=self.client.get(reverse('analytics-churn-research-dataset'),{'format':'csv'})
        self.assertEqual(denied.status_code,403)
        self.grant('can_view_client_dashboard','can_view_money')
        self.assertEqual(self.get('analytics-client-directory').data['results'][0]['total_spending'],10)
        UserAccessProfile.objects.filter(pk=self.profile.pk).update(can_view_money=False)
        self.assertIsNone(self.get('analytics-client-directory').data['results'][0]['total_spending'])

    def test_export_has_separate_gate_scope_and_money_mask(self):
        self.grant('can_view_client_dashboard')
        self.assertEqual(self.get('analytics-client-export').status_code,403)
        self.grant('can_export_client_data')
        response=self.get('analytics-client-export')
        self.assertEqual(response.status_code,200)
        content=response.content.decode()
        self.assertIn('Shared Client',content)
        self.assertNotIn('Hidden Client',content)
        self.assertNotIn('total_spending',content)
        self.assertEqual(response['Cache-Control'],'private, no-store')
        self.grant('can_view_money')
        response=self.get('analytics-client-export')
        self.assertIn('total_spending',response.content.decode())
        self.assertNotIn('900',response.content.decode())

    def test_rankings_do_not_unlock_directory_or_profiles(self):
        self.grant('can_view_client_rankings')
        response=self.get('analytics-client-directory')
        self.assertEqual(response.status_code,200,response.data)
        self.assertEqual(response.data['results'],[])
        self.assertTrue(response.data['rankings'])
        self.assertEqual(self.client.get(reverse('analytics-client-profile',args=[self.shared.pk])).status_code,403)

    def test_revocation_and_empty_scope(self):
        self.grant('can_view_client_dashboard')
        self.assertEqual(self.get('analytics-client-directory').data['count'],1)
        self.profile.allowed_studios.clear()
        self.assertEqual(self.client.get(reverse('analytics-client-directory'),{'month':'2026-05'}).data['count'],0)
        UserAccessProfile.objects.filter(pk=self.profile.pk).update(can_view_client_dashboard=False)
        self.assertEqual(self.get('analytics-client-directory').status_code,403)

    def test_sqlite_date_field_grouping_and_calendar_closure(self):
        self.grant('can_view_attendance_dashboard','can_view_occupancy_dashboard')
        response=self.get('analytics-attendance')
        self.assertEqual(response.status_code,200,response.data)
        self.assertTrue(response.data['by_date'])
        ScheduledClass.objects.create(site=self.site,studio=self.a,name='Closed',class_date=date(2026,5,10),start_time=time(8),end_time=time(9),capacity=10)
        StudioClosure.objects.create(site=self.site,closure_date=date(2026,5,10),all_day=True)
        response=self.get('analytics-dashboard-occupancy',mode='monthly')
        self.assertEqual(response.data['current']['occupation']['available_classes'],0)

    def test_partial_studio_editor_cannot_run_global_rebuild(self):
        self.grant('can_edit_data')
        with patch('analytics.views.rebuild_attendance_class_matches') as rebuild:
            response=self.client.post(reverse('analytics-class-matches-rebuild'),{},format='json')
        self.assertEqual(response.status_code,403)
        rebuild.assert_not_called()
        self.grant('can_reset_data')
        for name in ('analytics-membership-months-rebuild', 'analytics-client-metrics-rebuild'):
            response=self.client.post(reverse(name),{'site':self.site.pk},format='json')
            self.assertEqual(response.status_code,403)


class ClassificationTests(SimpleTestCase):
    def test_existing_membership_transitions(self):
        for current,previous,historical,expected in [(True,True,False,'retained'),(True,False,True,'reactivated'),
                (True,False,False,'new'),(False,True,False,'not_renewed'),(False,False,False,None)]:
            self.assertEqual(membership_transition(current,previous,historical),expected)

    def test_paid_activity_precedence_is_preserved(self):
        self.assertEqual(post_expiration_activity(1,4),'attending_paid')
        self.assertEqual(post_expiration_activity(0,1),'attending_unpaid')
        self.assertEqual(post_expiration_activity(0,0),'inactive')
