"""Validate real PostgreSQL read snapshots against concurrent source corrections."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest import skipUnless
from unittest.mock import patch
from django.db import connection, close_old_connections, transaction
from django.test import override_settings
from rest_framework.test import APIClient, APITransactionTestCase
from django.contrib.auth import get_user_model
from . import results, test_results, test_closures
from .models import BankMovementClassification, FinancialReceipt, FinancialSale, TaxProfile


@skipUnless(connection.vendor=='postgresql','Read snapshot consistency requires PostgreSQL.')
@override_settings(FINANCE_ENABLED=True)
class FinancialResultSnapshotTests(APITransactionTestCase):
    setUp=test_closures.ClosureTests.setUp
    receipt=test_closures.ClosureTests.receipt
    actual=test_closures.ClosureTests.actual
    expense=test_results.FinancialResultTests.expense

    def test_concurrent_correction_never_mixes_old_revenue_with_new_expense(self):
        TaxProfile.objects.create(company=self.company,treatment='no_tax')
        receipt=self.receipt(channel='cash');expense=self.expense()
        read_sales=Event();write_done=Event();original=results.allocation_context
        def paused(*args,**kwargs):
            read_sales.set()
            if not write_done.wait(10):raise RuntimeError('Concurrent correction did not finish.')
            return original(*args,**kwargs)
        def reader():
            close_old_connections()
            try:
                client=APIClient();client.force_authenticate(get_user_model().objects.get(pk=self.user.pk))
                response=client.get('/api/finance/results/',{'company':self.company.pk,'month':'2026-09'})
                return response.status_code,response.data
            finally:close_old_connections()
        with ThreadPoolExecutor(max_workers=1) as pool,patch('finance.results.allocation_context',side_effect=paused):
            future=pool.submit(reader)
            try:
                self.assertTrue(read_sales.wait(10))
                with transaction.atomic():
                    FinancialReceipt.objects.filter(pk=receipt.pk).update(source={**receipt.source,'amount':'200.00'})
                    FinancialSale.objects.filter(pk=receipt.sale_id).update(source={**receipt.sale.source,'invoice_total':'200.00'})
                    BankMovementClassification.objects.filter(movement=expense).update(tax_mode='no_tax',tax_rate=None)
            finally:write_done.set()
            status,payload=future.result(timeout=15)
        self.assertEqual(status,200,payload)
        old=payload['months'][0]
        self.assertEqual((old['sales'],old['costs'],old['activity']),('100.00','100.00','0.00'))
        self.assertEqual((old['management']['sales'],old['management']['costs']),('100.00','100.00'))
        new=self.client.get('/api/finance/results/',{'company':self.company.pk,'month':'2026-09'}).data['months'][0]
        self.assertEqual((new['sales'],new['costs'],new['activity']),('200.00','118.00','82.00'))
        self.assertEqual((new['management']['sales'],new['management']['costs']),('200.00','118.00'))
