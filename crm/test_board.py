from datetime import date,datetime,timezone as dt_timezone
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from rest_framework.test import APIClient
from core_data.models import AttendanceVisit,Client,UserAccessProfile
from . import services
from .board import board_data
from .models import ClientContactRestriction,ContactRestrictionAssertion,FollowUpActivity,FollowUpAuditEntry,FollowUpCase,WorkflowReceipt
from .test_services import WorkflowFixtures,READ


class BoardTests(WorkflowFixtures,TestCase):
    def setUp(self):
        super().setUp();self.api=APIClient();self.counter=0

    def make(self,day='2026-11-21',hour=None,owner='default',studio=None,name=None):
        self.counter+=1;studio=studio or self.a
        client=Client.objects.create(site=studio.site,name=name or f'Board client {self.counter:03}',mindbody_id=f'board-{self.counter}')
        option=self.trial
        if studio.site_id!=option.site_id:
            from core_data.models import PricingOption
            option=PricingOption.objects.create(site=studio.site,name='Foreign trial',is_trial_class=True)
        AttendanceVisit.objects.create(site=studio.site,visit_studio=studio,client=client,pricing_option=option,
            visit_date='2026-10-03',visit_time_raw='09:00',natural_key=f'board-visit-{self.counter}',current_row_hash=f'board-{self.counter}')
        return services.create_case(request_id=uuid4(),actor=self.manager,client_id=client.pk,studio_id=studio.pk,
            opening_month='2026-10-01',contact_date=day,contact_time=hour,assigned_to_id=self.owner.pk if owner=='default' else owner)

    def board(self,actor=None,**params):
        self.api.force_authenticate(actor or self.manager)
        return self.api.get(reverse('crm-board'),params)

    def all_board(self,**params):return self.board(ownership='all',**params)
    def counts(self,data):return {row['key']:row['count'] for row in data['columns']}
    def ids(self,response):return [row['id'] for row in response.data['results']]

    def test_date_columns_and_counts_are_current_not_reference_month(self):
        old=self.make('2026-11-20');today=self.make();future=self.make('2026-11-22')
        data=self.all_board().data
        self.assertEqual(self.counts(data),{'overdue':1,'today':1,'upcoming':1,'awaiting_confirmation':0})
        self.assertEqual(data['active_total'],3);self.assertEqual(data['needs_review']['count'],0)
        for column,case in [('overdue',old),('today',today),('upcoming',future)]:
            response=self.all_board(column=column);self.assertEqual(self.ids(response),[case.pk]);self.assertEqual(response.data['results'][0]['queue']['column'],column)
        self.assertEqual(self.all_board(month='2026-10').status_code,400)

    def test_passed_time_stays_today_and_optional_time_sorts_last(self):
        no_time=self.make();later=self.make(hour='18:00');early=self.make(hour='08:00')
        self.assertEqual(self.ids(self.all_board()),[early.pk,later.pk,no_time.pk])
        self.assertEqual(self.counts(self.all_board().data)['overdue'],0)

    def test_simultaneous_spanish_and_dominican_studios_use_their_own_midnight(self):
        UserAccessProfile.objects.get(user=self.manager).allowed_studios.add(self.foreign)
        es=self.make(day='2026-11-21',owner=None);do=self.make(day='2026-11-21',owner=None,studio=self.foreign)
        with patch('crm.board.timezone.now',return_value=datetime(2026,11,21,0,30,tzinfo=dt_timezone.utc)):
            response=self.all_board();self.assertEqual(self.ids(response),[es.pk])
            future=self.all_board(column='upcoming');self.assertEqual(self.ids(future),[do.pk])
            clocks={s['id']:s for s in response.data['scope']['studios']}
            self.assertEqual(clocks[self.a.pk]['today'],'2026-11-21');self.assertEqual(clocks[self.foreign.pk]['today'],'2026-11-20')

    def test_spain_dst_transition_uses_iana_zone(self):
        case=self.make(day='2026-10-25',owner=None)
        with patch('crm.board.timezone.now',return_value=datetime(2026,10,24,22,30,tzinfo=dt_timezone.utc)):
            self.assertEqual(self.ids(self.all_board()),[case.pk])
        with patch('crm.board.timezone.now',return_value=datetime(2026,10,25,23,30,tzinfo=dt_timezone.utc)):
            self.assertEqual(self.ids(self.all_board(column='overdue')),[case.pk])

    def test_mine_is_default_and_unassigned_is_explicit_and_all_needs_permission(self):
        mine=self.make();unassigned=self.make(owner=None);colleague=self.make(owner=self.cover.pk)
        response=self.board(self.owner);self.assertEqual(self.ids(response),[mine.pk])
        self.assertEqual(response.data['filters']['ownership'],'mine');self.assertEqual(response.data['ownership_options'],['mine','unassigned'])
        self.assertEqual(self.ids(self.board(self.owner,ownership='unassigned')),[unassigned.pk])
        self.assertEqual(self.board(self.owner,ownership='all').status_code,403)
        self.assertEqual(set(self.ids(self.all_board())),{mine.pk,unassigned.pk,colleague.pk})

    def test_selected_studios_scope_both_results_and_counts(self):
        a=self.make(owner=None);b=self.make(owner=None,studio=self.b)
        response=self.all_board(studio=self.a.pk);self.assertEqual(self.ids(response),[a.pk]);self.assertEqual(response.data['active_total'],1)
        self.assertEqual([s['id'] for s in response.data['scope']['studios']],[self.a.pk])
        self.assertEqual(self.all_board(studio=self.hidden.pk).status_code,404)
        self.assertEqual(self.board(self.owner,studio=self.b.pk).status_code,404)

    def test_entire_site_plus_studio_grants_are_union_without_duplicate_counts(self):
        profile=UserAccessProfile.objects.get(user=self.manager);profile.allowed_sites.add(self.site)
        self.make(owner=None);self.make(owner=None,studio=self.b);self.make(owner=None,studio=self.hidden)
        self.assertEqual(self.all_board().data['active_total'],3)
        self.assertEqual(self.all_board(site=self.site.pk).data['active_total'],3)

    def test_read_permission_is_independent_of_dashboard_money_and_contact(self):
        self.make();response=self.board(self.viewer,ownership='all')
        self.assertEqual(response.status_code,200,response.data);self.assertEqual(response.data['count'],1)
        dashboard=self.user('board-dashboard-only',['can_view_client_dashboard'],[self.a])
        self.assertEqual(self.board(dashboard).status_code,403)
        self.api.force_authenticate(None);self.assertEqual(self.api.get(reverse('crm-board')).status_code,401)

    def test_awaiting_confirmation_stays_in_its_column_and_due_reviews_are_discoverable(self):
        due=self.make();future=self.make()
        for case,day in [(due,'2026-11-20'),(future,'2026-11-25')]:
            services.report_purchase(request_id=uuid4(),actor=self.manager,case_id=case.pk,expected_revision=case.revision,review_date=day,note='Private purchase report')
        response=self.all_board(column='awaiting_confirmation');self.assertEqual(self.ids(response),[due.pk,future.pk])
        self.assertEqual(self.counts(response.data)['overdue'],0);self.assertEqual(response.data['needs_review']['awaiting_due_count'],1)
        review=self.all_board(column='needs_review');self.assertEqual(self.ids(review),[due.pk])
        self.assertEqual(review.data['results'][0]['queue']['review_reason'],'confirmation_due')
        self.assertIsNone(review.data['results'][0]['next_contact']);self.assertNotIn('Private purchase report',str(response.data))

    def test_do_not_contact_never_enters_contact_columns_and_notes_are_not_exposed(self):
        case=self.make()
        services.set_do_not_contact(request_id=uuid4(),actor=self.owner,client_id=case.client_id,studio_id=self.a.pk,note='Private opt out')
        response=self.all_board(column='needs_review');self.assertEqual(self.ids(response),[case.pk])
        self.assertTrue(response.data['results'][0]['queue']['contact_paused']);self.assertEqual(response.data['needs_review']['paused_count'],1)
        self.assertEqual(sum(self.counts(response.data).values()),0);self.assertNotIn('Private opt out',str(response.data))

    def test_removing_restriction_does_not_resume_paused_case(self):
        case=self.make();restriction=services.set_do_not_contact(request_id=uuid4(),actor=self.owner,client_id=case.client_id,studio_id=self.a.pk,note='Private opt out')
        services.remove_do_not_contact(request_id=uuid4(),actor=self.manager,client_id=case.client_id,studio_id=self.a.pk,
            restriction_id=restriction.pk,expected_revision=restriction.revision,note='Requested permission')
        response=self.all_board(column='needs_review');self.assertEqual(self.ids(response),[case.pk])
        row=response.data['results'][0];self.assertFalse(row['restriction_active']);self.assertTrue(row['queue']['contact_paused'])
        self.assertEqual(row['queue']['review_reason'],'restricted_review')

    def test_restriction_from_other_studio_is_sitewide_but_origin_remains_private(self):
        case=self.make();AttendanceVisit.objects.create(site=self.site,visit_studio=self.b,client=case.client,pricing_option=self.trial,visit_date='2026-10-04',natural_key='other-origin',current_row_hash='other-origin')
        self.grant(self.manager,'can_contact_clients','can_view_client_interactions')
        services.set_do_not_contact(request_id=uuid4(),actor=self.manager,client_id=case.client_id,studio_id=self.b.pk,note='Hidden studio note')
        response=self.board(self.owner,column='needs_review');self.assertEqual(self.ids(response),[case.pk])
        self.assertNotIn('Hidden studio note',str(response.data));self.assertNotIn(self.b.name,[s['name'] for s in response.data['scope']['studios']])

    def test_restriction_overrides_awaiting_confirmation_and_counts_once(self):
        case=self.make();case=services.report_purchase(request_id=uuid4(),actor=self.manager,case_id=case.pk,expected_revision=case.revision,review_date='2026-11-20',note='Reported')
        services.set_do_not_contact(request_id=uuid4(),actor=self.owner,client_id=case.client_id,studio_id=self.a.pk,note='Stop')
        data=self.all_board(column='needs_review').data
        self.assertEqual(data['count'],1);self.assertEqual(data['needs_review']['awaiting_due_count'],0)
        self.assertEqual(self.counts(data)['awaiting_confirmation'],0)

    def test_missing_or_mismatched_plan_goes_to_review_not_upcoming(self):
        missing=self.make();mismatch=self.make()
        services._cancel(self.manager,missing,'Synthetic integrity check')
        FollowUpActivity.objects.filter(case=mismatch,status='planned').update(studio=self.b)
        response=self.all_board(column='needs_review');self.assertEqual(set(self.ids(response)),{missing.pk,mismatch.pk})
        self.assertEqual(response.data['needs_review']['missing_plan_count'],2);self.assertEqual(self.counts(response.data)['upcoming'],0)
        for row in response.data['results']:
            self.assertEqual(row['queue']['review_reason'],'missing_plan');self.assertIsNone(row['next_contact'])

    def test_persistent_flag_also_blocks_inconsistent_open_case(self):
        case=self.make()
        # Deliberate cross-model inconsistency: flags must win even without lifecycle repair.
        ClientContactRestriction.objects.create(client=case.client,site=self.site,studio=self.a,created_by=self.owner,reason='Hidden flag')
        self.assertEqual(self.all_board().data['count'],0)
        response=self.all_board(column='needs_review');self.assertEqual(self.ids(response),[case.pk]);self.assertTrue(response.data['results'][0]['queue']['contact_paused'])

    def test_closed_cases_excluded_and_history_is_unchanged(self):
        case=self.make();services.close_case(request_id=uuid4(),actor=self.manager,case_id=case.pk,expected_revision=case.revision,outcome='not_interested',note='Closed')
        response=self.all_board(column='needs_review');self.assertEqual(response.data['active_total'],0);self.assertEqual(response.data['count'],0)
        self.assertEqual(FollowUpCase.objects.count(),1)

    def test_search_and_pagination_are_bounded_stable_and_scope_counts(self):
        cases=[self.make(name='Match') for i in range(3)];self.make(name='Different')
        first=self.all_board(search=' Match ',page_size=2);second=self.all_board(search='Match',page_size=2,page=2)
        self.assertEqual(first.data['active_total'],3);self.assertEqual(first.data['count'],3)
        self.assertEqual(self.ids(first),[case.pk for case in cases[:2]]);self.assertEqual(self.ids(second),[cases[2].pk])
        self.assertTrue(first.data['has_next']);self.assertFalse(second.data['has_next'])
        self.assertEqual(self.all_board(search=cases[1].client.mindbody_id).data['count'],1)
        self.assertEqual(self.all_board(page=100).data['results'],[])

    def test_strict_filters_and_invalid_scope_fail_closed(self):
        for params in [dict(ownership='other'),dict(column='closed'),dict(page='0'),dict(page='bad'),dict(page_size='101'),dict(page='9'*5000),dict(search='a'*201),dict(actor_id=1),dict(site='bad')]:
            self.assertEqual(self.board(**params).status_code,400,params)
        self.api.force_authenticate(self.manager)
        self.assertEqual(self.api.get(reverse('crm-board')+'?ownership=mine&ownership=all').status_code,400)

    def test_revoked_scope_empty_is_not_global_and_revoked_other_permission_denies_all(self):
        self.make();self.revoke(self.manager,'can_view_other_cases');self.assertEqual(self.all_board().status_code,403)
        profile=UserAccessProfile.objects.get(user=self.owner);profile.allowed_studios.clear()
        response=self.board(self.owner);self.assertEqual(response.status_code,200);self.assertEqual(response.data['active_total'],0);self.assertEqual(response.data['scope']['studios'],[])

    def test_transferred_case_masks_opening_context_and_uses_current_plan(self):
        case=self.make();services.transfer_case(request_id=uuid4(),actor=self.manager,case_id=case.pk,expected_revision=case.revision,studio_id=self.b.pk,assigned_to_id=None,note='Private transfer')
        response=self.all_board(studio=self.b.pk);row=response.data['results'][0]
        self.assertFalse(row['opening_context_available']);self.assertIsNone(row['primary_reason']);self.assertIsNone(row['opening_month'])
        self.assertEqual(row['next_contact']['date'],'2026-11-21');self.assertNotIn('Private transfer',str(response.data))

    def test_read_query_count_is_bounded_and_no_reads_write_history(self):
        self.make();request=SimpleNamespace(user=self.manager,query_params={'ownership':'all'})
        board_data(request)
        with CaptureQueriesContext(connection) as small:board_data(request)
        for i in range(7):self.make()
        models=(FollowUpCase,FollowUpActivity,FollowUpAuditEntry,ClientContactRestriction,WorkflowReceipt,ContactRestrictionAssertion)
        before=[m.objects.count() for m in models]
        with CaptureQueriesContext(connection) as large:board_data(request)
        self.assertEqual(len(small),len(large));self.assertLess(len(large),44)  # Six fixed bulk-comparison queries; never per card.
        self.assertEqual(before,[m.objects.count() for m in models])
        # PostgreSQL parenthesizes the branches of a read-only UNION SELECT.
        self.assertTrue(all(q['sql'].lstrip(' (\t\n').upper().startswith('SELECT') for q in large.captured_queries))
        response=self.all_board();self.assertEqual(response['Cache-Control'],'private, no-store')
        self.api.force_authenticate(self.manager);self.assertEqual(self.api.post(reverse('crm-board'),{}).status_code,405)

    def test_operational_summary_matches_current_owner_search_and_studio_filters(self):
        overdue=self.make('2026-11-20',name='Overview target overdue');today=self.make(name='Overview target today')
        unassigned=self.make(owner=None,name='Overview target unassigned');other=self.make(studio=self.b,owner=None,name='Other studio')
        data=self.all_board(studio=self.a.pk,search='Overview target').data
        self.assertEqual(data['summary'],{'overdue':1,'today':2,'needs_review':0,'unassigned':1,'scope':'current_filters'})
        own=self.board(self.owner,studio=self.a.pk,search='Overview target').data
        self.assertEqual(own['summary']['today'],1);self.assertEqual(own['summary']['unassigned'],0)
        self.assertEqual(self.all_board(studio=self.b.pk).data['summary']['unassigned'],1)

    def test_employee_filter_requires_other_case_visibility_and_all_ownership(self):
        self.make()
        self.assertEqual(self.board(self.owner,ownership='all',employee=str(self.owner.pk)).status_code,403)
        self.assertEqual(self.board(employee=str(self.owner.pk)).status_code,400)
        for raw in ['-1','0','abc','9223372036854775808']:
            self.assertEqual(self.all_board(employee=raw).status_code,400)
        self.assertEqual(self.all_board(employee='1&employee=2').status_code,400)

    def test_employee_choices_are_visible_case_owners_not_global_users(self):
        case=self.make();self.make(owner=None);unused=self.user('unused-contact',READ,[self.a])
        data=self.all_board(studio=self.a.pk).data
        self.assertEqual([user['id'] for user in data['employees']],[self.owner.pk])
        filtered=self.all_board(employee=str(self.owner.pk),studio=self.a.pk)
        self.assertEqual(self.ids(filtered),[case.pk]);self.assertEqual(filtered.data['active_total'],1)
        self.assertEqual(filtered.data['summary']['unassigned'],0)
        # Missing or hidden employees both yield an empty scoped result without
        # validating their global existence or exposing their names.
        hidden=self.user('hidden-owner',READ,[self.hidden])
        for user_id in [hidden.pk,unused.pk,999999]:
            response=self.all_board(employee=str(user_id),studio=self.a.pk)
            self.assertEqual(response.status_code,200);self.assertEqual(response.data['active_total'],0)
            self.assertNotIn(hidden.email,str(response.data))

    def test_inactive_former_owners_remain_filterable_for_existing_work(self):
        case=self.make();self.owner.is_active=False;self.owner.save(update_fields=['is_active'])
        data=self.all_board().data
        self.assertEqual(data['employees'][0]['id'],self.owner.pk);self.assertFalse(data['employees'][0]['active'])
        self.assertEqual(self.ids(self.all_board(employee=str(self.owner.pk))),[case.pk])

    def test_employee_filter_keeps_summary_and_pagination_consistent(self):
        cases=[self.make() for _ in range(4)];self.make(owner=None)
        before=(FollowUpCase.objects.count(),FollowUpActivity.objects.count(),FollowUpAuditEntry.objects.count(),WorkflowReceipt.objects.count())
        response=self.all_board(employee=str(self.owner.pk),page_size='2',page='2')
        self.assertEqual(response.status_code,200,response.data);self.assertEqual(response.data['active_total'],4);self.assertEqual(response.data['count'],4)
        self.assertEqual(len(response.data['results']),2);self.assertEqual(response.data['summary']['today'],4)
        self.assertEqual(before,(FollowUpCase.objects.count(),FollowUpActivity.objects.count(),FollowUpAuditEntry.objects.count(),WorkflowReceipt.objects.count()))

    def test_reason_filter_counts_and_pagination_keep_other_filters(self):
        trial=self.make();other=self.make(day='2026-11-22')
        FollowUpCase.objects.filter(pk=other.pk).update(primary_reason='not_renewed_attending_unpaid')
        response=self.all_board(reason='trial',column='today',page_size=1)
        self.assertEqual(response.status_code,200,response.data)
        self.assertEqual(self.ids(response),[trial.pk]);self.assertEqual(response.data['active_total'],1)
        self.assertEqual(response.data['reason_summary']['total'],2)
        counts={item['key']:item['count'] for item in response.data['reason_summary']['reasons']}
        self.assertEqual(counts['trial'],1);self.assertEqual(counts['not_renewed_attending_unpaid'],1)
        other_response=self.all_board(reason='not_renewed_attending_unpaid',column='upcoming')
        self.assertEqual(self.ids(other_response),[other.pk])
        self.assertEqual(self.all_board(reason='invalid').status_code,400)
        self.assertEqual(self.api.get(reverse('crm-board')+'?ownership=all&reason=trial&reason=other').status_code,400)

    def test_reason_facets_never_reveal_hidden_opening_context(self):
        case=self.make()
        services.transfer_case(request_id=uuid4(),actor=self.manager,case_id=case.pk,expected_revision=case.revision,
            studio_id=self.b.pk,assigned_to_id=None,note='Transfer')
        visible=self.all_board(studio=self.b.pk,reason='trial')
        self.assertEqual(visible.data['active_total'],0)
        counts={item['key']:item['count'] for item in visible.data['reason_summary']['reasons']}
        self.assertEqual(counts['trial'],0);self.assertEqual(counts['unavailable'],1)
        hidden=self.all_board(studio=self.b.pk,reason='unavailable')
        self.assertEqual(self.ids(hidden),[case.pk]);self.assertIsNone(hidden.data['results'][0]['primary_reason'])
        # Even numeric-looking malformed JSON cannot bypass the DTO's integer check.
        for malformed in [str(self.b.pk),float(self.b.pk),True,None]:
            FollowUpCase.objects.filter(pk=case.pk).update(opening_snapshot={'origin_studio_id':malformed})
            response=self.all_board(studio=self.b.pk,reason='trial')
            self.assertEqual(response.data['active_total'],0,malformed)

    def test_reason_filter_applies_to_completed_cases(self):
        case=self.make()
        services.close_case(request_id=uuid4(),actor=self.manager,case_id=case.pk,expected_revision=case.revision,
            outcome='followup_completed',note='Complete')
        self.api.force_authenticate(self.manager)
        response=self.api.get(reverse('crm-completed'),{'ownership':'all','reason':'trial'})
        self.assertEqual(response.status_code,200,response.data);self.assertEqual(response.data['count'],1)
        self.assertEqual(response.data['reason_summary']['total'],1)
        response=self.api.get(reverse('crm-completed'),{'ownership':'all','reason':'other'})
        self.assertEqual(response.data['count'],0);self.assertEqual(response.data['reason_summary']['total'],1)
