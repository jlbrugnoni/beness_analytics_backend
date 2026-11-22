from threading import Event,Thread
from unittest import skipUnless
from django.db import connection,connections,transaction
from django.test import TransactionTestCase
from rest_framework.test import APIClient
from django.urls import reverse
from .test_services import WorkflowFixtures


@skipUnless(connection.vendor=='postgresql','Requires independent PostgreSQL transactions.')
class SourceVisibilityTests(WorkflowFixtures,TransactionTestCase):
    def version(self):
        api=APIClient();api.force_authenticate(self.owner)
        response=api.get(reverse('crm-freshness'),{'studio':self.a.pk})
        self.assertEqual(response.status_code,200,response.data);return response.data['version']

    def exercise(self,rollback):
        before=self.version();ready=Event();release=Event();errors=[]
        def writer():
            try:
                with transaction.atomic():
                    self.purchase();ready.set()
                    if not release.wait(10):raise RuntimeError('Reader did not release writer.')
                    if rollback:raise ValueError('Discard uncommitted source changes.')
            except ValueError:
                if not rollback:errors.append('Unexpected rollback')
            except Exception as exc:errors.append(str(exc))
            finally:connections['default'].close();ready.set()
        thread=Thread(target=writer);thread.start()
        try:
            self.assertTrue(ready.wait(10));self.assertFalse(errors,errors)
            self.assertEqual(self.version(),before,'Uncommitted source revisions must not be visible.')
        finally:release.set();thread.join(10)
        self.assertFalse(thread.is_alive());self.assertFalse(errors,errors)
        after=self.version()
        if rollback:self.assertEqual(after,before)
        else:self.assertNotEqual(after,before)

    def test_other_requests_see_the_marker_only_after_commit(self):self.exercise(False)
    def test_other_requests_never_see_a_rolled_back_revision(self):self.exercise(True)
