"""Upgrade an existing reviewed ledger without guessing historical tax data."""
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import override_settings
from rest_framework.test import APITransactionTestCase
from . import test_closures
from .models import BankMovement, BankMovementClassification, BankEvent


@override_settings(FINANCE_ENABLED=True)
class FinancialResultMigrationTests(APITransactionTestCase):
    setUp=test_closures.ClosureTests.setUp
    actual=test_closures.ClosureTests.actual

    def test_existing_reviewed_assignments_and_source_survive_tax_schema_upgrade(self):
        movement=self.actual(value='-118')
        movement.source['direction']='debit';movement.save()
        BankMovementClassification.objects.filter(movement=movement).update(movement_kind='expense',expense_period='2026-09-01',description='Reviewed historical expense')
        source=dict(movement.source);events=BankEvent.objects.count()
        old=[('finance','0023_bank_candidate_indexes')];new=[('finance','0026_historical_tax_defaults')]
        executor=MigrationExecutor(connection)
        try:
            executor.migrate(old)
            state=executor.loader.project_state(old).apps
            legacy=state.get_model('finance','BankMovementClassification').objects.get(movement_id=movement.pk)
            self.assertTrue(legacy.reviewed)
            executor=MigrationExecutor(connection);executor.migrate(new)
            current=BankMovementClassification.objects.get(movement_id=movement.pk)
            self.assertTrue(current.reviewed)
            self.assertEqual(current.description,'Reviewed historical expense')
            self.assertEqual(current.expense_period.isoformat(),'2026-09-01')
            self.assertEqual(current.studio_id,self.studio.pk)
            self.assertEqual((current.tax_mode,current.tax_origin),('unknown','unknown'))
            self.assertIsNone(current.tax_rate);self.assertIsNone(current.tax_manual_amount);self.assertIsNone(current.tax_credit_override)
            self.assertEqual(BankMovement.objects.get(pk=movement.pk).source,source)
            self.assertEqual(BankEvent.objects.count(),events)
        finally:
            MigrationExecutor(connection).migrate(new)
