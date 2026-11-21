"""Real transaction/connection races. Explicitly PostgreSQL-only, never SQLite proof."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import skipUnless
from uuid import uuid4

from django.db import close_old_connections, connection, connections
from django.test import TransactionTestCase
from rest_framework.exceptions import APIException

from . import services
from .models import ClientContactRestriction, ContactRestrictionAssertion, FollowUpCase, WorkflowReceipt
from .test_services import WorkflowFixtures


@skipUnless(connection.vendor=='postgresql','Requires the disposable PostgreSQL test database.')
class PostgresWorkflowRaces(WorkflowFixtures,TransactionTestCase):
    def race(self,*calls):
        barrier=Barrier(len(calls))
        def worker(function):
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                result=function()
                return ('ok',result.pk,result.revision,getattr(result,'_crm_replayed',False))
            except APIException as error:
                return (type(error).__name__,error.status_code)
            finally:
                connections['default'].close()
        with ThreadPoolExecutor(max_workers=len(calls)) as pool:
            futures=[pool.submit(worker,function) for function in calls]
            return [future.result(timeout=30) for future in futures]

    def create_args(self):
        return dict(actor=self.manager,client_id=self.client.pk,studio_id=self.a.pk,
            opening_month='2026-10-01',contact_date='2026-11-22',assigned_to_id=self.owner.pk)

    def contact_args(self,case):
        return dict(actor=self.owner,case_id=case.pk,expected_revision=case.revision,activity_id=case.activities.get(status='planned').pk,
            channel='call',direction='outbound',outcome='no_answer',next_step='schedule',contact_date='2026-11-25')

    def invariant(self,case):
        case.refresh_from_db();plans=list(case.activities.filter(status='planned'))
        self.assertEqual(len(plans),1 if case.status=='open' else 0)
        if plans:
            self.assertEqual(plans[0].studio_id,case.responsible_studio_id)
            self.assertEqual(plans[0].assigned_to_id,case.assigned_to_id)
        self.assertFalse(WorkflowReceipt.objects.filter(completed_at__isnull=True).exists())

    def test_same_contact_request_concurrently_replays_one_committed_attempt(self):
        case=self.make_case();key=uuid4();payload=self.contact_args(case)
        results=self.race(lambda:services.record_contact(request_id=key,**payload),lambda:services.record_contact(request_id=key,**payload))
        self.assertEqual([r[0] for r in results],['ok','ok'],results)
        self.assertEqual(sorted(r[3] for r in results),[False,True])
        self.assertEqual(case.activities.filter(status='completed').count(),1);self.invariant(case)

    def test_two_create_requests_cannot_create_parallel_active_cases(self):
        payload=self.create_args()
        results=self.race(lambda:services.create_case(request_id=uuid4(),**payload),lambda:services.create_case(request_id=uuid4(),**payload))
        self.assertEqual(sorted(r[0] for r in results),['Conflict','ok'],results)
        self.assertEqual(FollowUpCase.objects.count(),1);self.invariant(FollowUpCase.objects.get())

    def test_two_eligible_employees_cannot_both_claim_one_case(self):
        case=self.make_case(assigned=False)
        self.grant(self.owner,'can_view_other_cases');self.grant(self.cover,'can_claim_followup_cases')
        results=self.race(lambda:services.claim_case(request_id=uuid4(),actor=self.owner,case_id=case.pk,expected_revision=case.revision),
            lambda:services.claim_case(request_id=uuid4(),actor=self.cover,case_id=case.pk,expected_revision=case.revision))
        self.assertEqual(sorted(r[0] for r in results),['Conflict','ok'],results);self.invariant(case)
        self.assertIn(case.assigned_to_id,[self.owner.pk,self.cover.pk])

    def test_recording_and_closing_do_not_create_a_contact_plan_on_a_closed_case(self):
        case=self.make_case();payload=self.contact_args(case)
        results=self.race(lambda:services.record_contact(request_id=uuid4(),**payload),lambda:services.close_case(request_id=uuid4(),actor=self.manager,
            case_id=case.pk,expected_revision=case.revision,outcome='not_interested',note='Client declined'))
        self.assertEqual(sorted(r[0] for r in results),['Conflict','ok'],results);self.invariant(case)
        self.assertIn(case.activities.filter(status='completed').count(),[0,1])

    def test_transfer_and_recording_preserve_studio_owner_and_history_boundaries(self):
        case=self.make_case();payload=self.contact_args(case)
        results=self.race(lambda:services.record_contact(request_id=uuid4(),**payload),lambda:services.transfer_case(request_id=uuid4(),actor=self.manager,
            case_id=case.pk,expected_revision=case.revision,studio_id=self.b.pk,assigned_to_id=None,note='Transfer'))
        self.assertEqual(sum(r[0]=='ok' for r in results),1,results)
        self.assertTrue(all(r[0] in ('ok','Conflict','NotFound') for r in results),results);self.invariant(case)
        self.assertFalse(case.activities.filter(status='completed').exclude(studio=self.a).exists())

    def test_new_optout_always_wins_over_competing_scheduling(self):
        case=self.make_case()
        results=self.race(lambda:services.set_do_not_contact(request_id=uuid4(),actor=self.owner,client_id=self.client.pk,studio_id=self.a.pk,note='Stop outreach'),
            lambda:services.schedule_contact(request_id=uuid4(),actor=self.owner,case_id=case.pk,expected_revision=case.revision,contact_date='2026-11-28'))
        self.assertEqual(results[0][0],'ok',results);self.assertIn(results[1][0],('ok','Conflict'))
        self.invariant(case);self.assertEqual(case.status,'restricted_review')
        self.assertEqual(ClientContactRestriction.objects.filter(removed_at__isnull=True).count(),1)

    def test_new_stop_request_cannot_be_lost_to_a_concurrent_old_removal(self):
        self.make_case()
        old=services.set_do_not_contact(request_id=uuid4(),actor=self.owner,client_id=self.client.pk,studio_id=self.a.pk,note='Original stop request')
        results=self.race(lambda:services.set_do_not_contact(request_id=uuid4(),actor=self.owner,client_id=self.client.pk,studio_id=self.a.pk,note='New stop request'),
            lambda:services.remove_do_not_contact(request_id=uuid4(),actor=self.manager,client_id=self.client.pk,studio_id=self.a.pk,
                restriction_id=old.pk,expected_revision=old.revision,note='Withdraw original request'))
        self.assertEqual(results[0][0],'ok',results);self.assertIn(results[1][0],('ok','Conflict','NotFound'))
        self.assertEqual(ClientContactRestriction.objects.filter(removed_at__isnull=True).count(),1)
        self.assertEqual(ContactRestrictionAssertion.objects.count(),2)
        self.invariant(FollowUpCase.objects.get())

    def test_client_row_lock_observably_blocks_a_competing_workflow_until_commit(self):
        from queue import Queue
        import time
        from django.db import transaction
        from core_data.models import Client
        case=self.make_case();pid_queue=Queue()
        def mutate():
            close_old_connections()
            try:
                with connections['default'].cursor() as cursor:
                    cursor.execute('SELECT pg_backend_pid()');pid_queue.put(cursor.fetchone()[0])
                return services.schedule_contact(request_id=uuid4(),actor=self.owner,case_id=case.pk,
                    expected_revision=case.revision,contact_date='2026-11-26').revision
            finally:
                connections['default'].close()
        with ThreadPoolExecutor(max_workers=1) as pool:
            with transaction.atomic():
                Client.objects.select_for_update().get(pk=case.client_id)
                future=pool.submit(mutate);pid=pid_queue.get(timeout=5)
                deadline=time.monotonic()+3;waiting=False
                while time.monotonic()<deadline:
                    with connection.cursor() as cursor:
                        cursor.execute('SELECT pg_stat_clear_snapshot()')
                        cursor.execute('SELECT wait_event_type FROM pg_stat_activity WHERE pid=%s',[pid])
                        row=cursor.fetchone()
                    if row and row[0]=='Lock':waiting=True;break
                    if future.done():break
                    time.sleep(0.01)
                self.assertTrue(waiting,'Competing transaction did not wait for the locked client row.')
                self.assertFalse(future.done())
            self.assertGreater(future.result(timeout=10),case.revision)
        self.invariant(case)
