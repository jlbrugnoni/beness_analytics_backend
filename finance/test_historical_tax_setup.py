from copy import deepcopy
from decimal import Decimal
from unittest.mock import patch
from django.test import override_settings
from rest_framework.test import APITestCase
from . import test_results as fixtures, test_mindbody as es_fixtures
from .models import (BankMovement,BankMovementClassification,BankEvent,TaxSetup,TaxProfile,
                     PurchaseTaxPolicy,ConfigurationChange,TaxSettlement)
from .historical_tax_setup import CAPABILITIES


@override_settings(FINANCE_ENABLED=True,FINANCE_HISTORICAL_TAX_SETUP_ENABLED=True)
class HistoricalTaxSetupTests(APITestCase):
    setUp=fixtures.FinancialResultTests.setUp
    actual=fixtures.FinancialResultTests.actual
    expense=fixtures.FinancialResultTests.expense
    receipt=fixtures.FinancialResultTests.receipt

    def grant(self):
        for name in CAPABILITIES:setattr(self.profile,name,True)
        self.profile.save()

    def post(self,action,**body):
        return self.client.post('/api/finance/historical-tax-setup/'+action+'/',{'company':self.company.pk,**body},format='json')

    def preview(self):
        r=self.post('preview');self.assertEqual(r.status_code,200,r.data);return r.data

    def test_flag_and_permissions_hide_and_block_even_with_token(self):
        self.assertEqual(self.client.get('/api/finance/historical-tax-setup/').data,{'enabled':False})
        self.grant();p=self.preview()
        self.profile.can_import_finance_migration=False;self.profile.save()
        self.assertEqual(self.post('apply',token=p['token']).status_code,404)
        self.grant()
        with override_settings(FINANCE_HISTORICAL_TAX_SETUP_ENABLED=False):
            self.assertEqual(self.client.get('/api/finance/historical-tax-setup/').data,{'enabled':False})
            self.assertEqual(self.post('apply',token=p['token']).status_code,404)
        self.profile.allowed_studios.add(self.studio)
        self.assertEqual(self.post('preview').status_code,404)

    def test_dr_fills_unknown_preserves_explicit_source_review_and_audits_once(self):
        self.grant();unknown=self.expense(mode='unknown');unknown.reconciled=True;unknown.save()
        known=self.expense(total='110',mode='rate',tax_rate='10')
        known_before=BankMovementClassification.objects.get(movement=known).tax_rate
        before=deepcopy(unknown.source);old_revision=unknown.revision
        p=self.preview()
        self.assertEqual((p['expenses_to_update'],p['explicit_expenses_preserved'],p['reviewed_expenses_included']), (1,1,1))
        self.assertFalse(TaxSetup.objects.filter(company=self.company).exists())
        r=self.post('apply',token=p['token']);self.assertEqual(r.status_code,200,r.data)
        unknown.refresh_from_db();c=unknown.classification
        self.assertEqual((c.tax_mode,c.tax_rate,c.tax_origin),('rate',Decimal('18'),'historical_default'))
        self.assertTrue(c.reviewed);self.assertTrue(unknown.reconciled);self.assertEqual(unknown.source,before)
        self.assertEqual(unknown.revision,old_revision+1)
        self.assertEqual(BankMovementClassification.objects.get(movement=known).tax_rate,known_before)
        self.assertEqual(TaxProfile.objects.get(company=self.company,active=True).treatment,'no_tax')
        self.assertEqual(PurchaseTaxPolicy.objects.get(company=self.company,active=True).treatment,'cost')
        self.assertIsNone(TaxSetup.objects.get(company=self.company).opening_credit)
        event=BankEvent.objects.get(movement=unknown,action='tax_initialize')
        self.assertEqual(event.before['classification']['tax_mode'],'unknown')
        self.assertEqual(event.after['classification']['tax_rate'],'18')
        events=BankEvent.objects.count();audits=ConfigurationChange.objects.count()
        again=self.post('apply',token=p['token']);self.assertTrue(again.data['reused'])
        self.assertEqual((BankEvent.objects.count(),ConfigurationChange.objects.count()),(events,audits))
        self.assertTrue(self.preview()['completed'])

    def test_stale_source_or_config_preview_rejected_and_atomic_failure(self):
        self.grant();obj=self.expense(mode='unknown');p=self.preview()
        obj.source={**obj.source,'amount':'-200'};obj.save()
        self.assertEqual(self.post('apply',token=p['token']).status_code,409)
        self.assertEqual(BankMovementClassification.objects.get(movement=obj).tax_mode,'unknown')
        p=self.preview()
        with patch('finance.historical_tax_setup.audit',side_effect=RuntimeError('Example rollback')):
            with self.assertRaises(RuntimeError):self.post('apply',token=p['token'])
        self.assertEqual(BankMovementClassification.objects.get(movement=obj).tax_mode,'unknown')
        self.assertFalse(TaxSetup.objects.filter(company=self.company).exists())
        self.assertFalse(BankEvent.objects.filter(action='tax_initialize').exists())

    def test_policies_replaced_with_history_category_exceptions_and_invalid_sources_preserved(self):
        self.grant();m=self.expense(mode='unknown');m.source['amount']='invalid';m.save()
        old=TaxProfile.objects.create(company=self.company,treatment='inclusive',rate=5)
        default=PurchaseTaxPolicy.objects.create(company=self.company,treatment='unknown')
        category=BankMovementClassification.objects.get(movement=m).category
        exception=PurchaseTaxPolicy.objects.create(company=self.company,category=category,treatment='cost')
        p=self.preview();self.assertEqual((p['invalid_expenses_skipped'],p['category_purchase_policies_preserved']),(1,1))
        self.assertEqual(self.post('apply',token=p['token']).status_code,200)
        old.refresh_from_db();default.refresh_from_db();exception.refresh_from_db()
        self.assertFalse(old.active);self.assertFalse(default.active);self.assertTrue(exception.active)
        self.assertEqual(ConfigurationChange.objects.filter(target_type='taxprofile').count(),2)
        self.assertEqual(BankMovementClassification.objects.get(movement=m).tax_mode,'unknown')

    def test_dr_management_result_treats_purchase_tax_as_cost_without_double_count(self):
        self.grant();self.receipt(channel='cash',value='1000');self.expense(mode='unknown')
        p=self.preview();self.assertEqual(self.post('apply',token=p['token']).status_code,200)
        r=self.client.get('/api/finance/results/',{'company':self.company.pk,'month':'2026-09'}).data['months'][0]
        self.assertEqual((r['sales'],r['collected'],r['costs'],r['paid'],r['borne'],r['final']),('1000.00','0.00','100.00','18.00','18.00','882.00'))
        self.assertIn('historical_tax_default',r['issues'])


@override_settings(FINANCE_ENABLED=True,FINANCE_HISTORICAL_TAX_SETUP_ENABLED=True)
class SpainHistoricalTaxSetupTests(APITestCase):
    setUp=es_fixtures.MindbodyFinanceTests.setUp
    row=es_fixtures.MindbodyFinanceTests.row
    report=es_fixtures.MindbodyFinanceTests.report

    def test_spain_management_profile_overrides_source_tax_zero_without_rewriting_analytics(self):
        from core_data.models import SaleRawRow
        for cap in CAPABILITIES:setattr(self.profile,cap,True)
        self.profile.save()
        self.report([self.row(amount=121,method='Efectivo')])
        raw=SaleRawRow.objects.get();source=deepcopy(raw.normalized_payload)
        client=self.client
        preview=client.post('/api/finance/historical-tax-setup/preview/',{'company':self.company.pk},format='json')
        self.assertEqual(preview.status_code,200,preview.data)
        response=client.post('/api/finance/historical-tax-setup/apply/',{'company':self.company.pk,'token':preview.data['token']},format='json')
        self.assertEqual(response.status_code,200,response.data)
        result=client.get('/api/finance/results/',{'company':self.company.pk,'month':'2026-10'}).data
        self.assertEqual(result['sales_tax_basis'],'owner_approved_management_profile')
        d=result['months'][0]
        self.assertEqual((d['sales_gross'],d['sales'],d['collected']),('121.00','100.00','21.00'))
        raw.refresh_from_db();self.assertEqual(raw.normalized_payload,source)
        self.assertEqual(TaxSetup.objects.get(company=self.company).default_expense_rate,Decimal('21'))
        self.assertEqual(PurchaseTaxPolicy.objects.get(company=self.company,active=True).treatment,'offset')


from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import skipUnless
from django.db import connection,close_old_connections
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient,APITransactionTestCase


@skipUnless(connection.vendor=='postgresql','One-time setup concurrency requires PostgreSQL.')
@override_settings(FINANCE_ENABLED=True,FINANCE_HISTORICAL_TAX_SETUP_ENABLED=True)
class HistoricalTaxSetupRaceTests(APITransactionTestCase):
    setUp=fixtures.FinancialResultTests.setUp
    actual=fixtures.FinancialResultTests.actual
    expense=fixtures.FinancialResultTests.expense

    def test_concurrent_apply_is_one_atomic_migration_with_idempotent_retry(self):
        for cap in CAPABILITIES:setattr(self.profile,cap,True)
        self.profile.save();movement=self.expense(mode='unknown')
        preview=self.client.post('/api/finance/historical-tax-setup/preview/',{'company':self.company.pk},format='json')
        self.assertEqual(preview.status_code,200,preview.data)
        barrier=Barrier(2);user_id=self.user.pk;company_id=self.company.pk;token=preview.data['token']
        def run():
            close_old_connections()
            try:
                client=APIClient();client.force_authenticate(get_user_model().objects.get(pk=user_id));barrier.wait(timeout=10)
                r=client.post('/api/finance/historical-tax-setup/apply/',{'company':company_id,'token':token},format='json')
                return r.status_code,r.data
            finally:close_old_connections()
        with ThreadPoolExecutor(max_workers=2) as pool:responses=list(pool.map(lambda _:run(),range(2)))
        self.assertEqual([r[0] for r in responses],[200,200],responses)
        self.assertEqual(sorted(r[1]['reused'] for r in responses),[False,True])
        self.assertEqual(BankEvent.objects.filter(movement=movement,action='tax_initialize').count(),1)
        self.assertEqual(TaxProfile.objects.filter(company=self.company,active=True).count(),1)
        self.assertEqual(PurchaseTaxPolicy.objects.filter(company=self.company,active=True).count(),1)
