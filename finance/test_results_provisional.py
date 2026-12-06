"""Usable monthly estimates retain net operating figures and explicit source warnings."""
from copy import deepcopy
from decimal import Decimal
from django.test import override_settings
from rest_framework.test import APITestCase
from . import test_results as fixtures, test_mindbody as es_fixtures
from .models import Account,BankMovement,BankMovementClassification,Category,PurchaseTaxPolicy,TaxProfile


@override_settings(FINANCE_ENABLED=True)
class ProvisionalResultTests(APITestCase):
    setUp=fixtures.FinancialResultTests.setUp
    receipt=fixtures.FinancialResultTests.receipt
    actual=fixtures.FinancialResultTests.actual
    expense=fixtures.FinancialResultTests.expense

    def result(self,month='2026-09',studio=None):
        query={'company':self.company.pk,'month':month}
        if studio:query['studio']=studio.pk
        r=self.client.get('/api/finance/results/',query);self.assertEqual(r.status_code,200,r.data)
        return r.data['months'][0]

    def test_missing_invoice_period_category_and_tax_are_warnings_not_month_blockers(self):
        self.receipt(value='200',channel='cash',day='2026-10-01')
        missing=self.receipt(number='2',value='50',channel='cash',day='2026-10-01');missing.active=False;missing.save()
        movement=self.expense(mode='unknown',treatment='review')
        BankMovementClassification.objects.filter(movement=movement).update(expense_period=None)
        source=deepcopy(movement.source);revision=movement.revision
        strict=self.result('2026-10');d=strict['management']
        self.assertIsNone(strict['sales']);self.assertIsNone(strict['costs'])
        self.assertEqual((d['sales'],d['costs'],d['activity'],d['borne'],d['final']),('200.00','100.00','100.00','18.00','82.00'))
        self.assertTrue(d['provisional'])
        for key in ('invoice_without_payments','expense_period_missing','expense_treatment_missing','management_expense_tax_estimated','management_bank_month_used','management_unclassified_as_operating'):
            self.assertIn(key,d['issues'])
        movement.refresh_from_db();c=movement.classification
        self.assertEqual(movement.source,source);self.assertEqual(movement.revision,revision)
        self.assertIsNone(c.expense_period);self.assertEqual(c.tax_mode,'unknown')
        detail=self.client.get('/api/finance/results/expense-details/',{'company':self.company.pk,'month':'2026-10','category':c.category_id,'basis':'provisional'}).data
        self.assertEqual(detail['results'][0]['net'],'100.00');self.assertTrue(detail['results'][0]['estimated'])
        self.assertEqual(detail['results'][0]['expense_month_used'],'2026-10')

    def test_known_expense_tax_exceptions_are_respected(self):
        self.receipt(value='500',channel='cash')
        self.expense(total='110',mode='rate',tax_rate='10');self.expense(total='25',mode='no_tax');self.expense(total='118',mode='unknown')
        d=self.result()['management']
        self.assertEqual((d['costs'],d['paid'],d['borne'],d['activity'],d['final']),('225.00','28.00','28.00','275.00','247.00'))

    def test_extraordinary_tax_is_not_counted_twice_or_added_to_operating_cost(self):
        self.receipt(value='500',channel='cash');self.expense(mode='unknown');self.expense(total='236',mode='unknown',treatment='extraordinary')
        d=self.result()['management']
        self.assertEqual((d['costs'],d['activity'],d['extraOut'],d['borne'],d['final']),('100.00','400.00','200.00','54.00','146.00'))

    def test_missing_fee_policy_keeps_known_fees_and_warns_about_excluded_unknown_fees(self):
        self.receipt(value='100');self.receipt(number='2',value='100',channel='')
        strict=self.result();d=strict['management']
        self.assertIsNone(strict['fees']);self.assertEqual(d['fees'],'3.50')
        self.assertEqual(d['activity'],'196.50');self.assertIn('management_unestimated_fees_excluded',d['issues'])

    def test_studio_weights_use_all_posted_company_sales_despite_link_warnings(self):
        self.receipt(value='75',channel='cash');r=self.receipt(number='2',value='25');r.studio=self.other_studio;r.link_issue='invoice_missing';r.save()
        movement=self.expense(total='100',mode='no_tax')
        BankMovementClassification.objects.filter(movement=movement).update(studio=None,administration=True)
        company=self.result()['management'];a=self.result(studio=self.studio)['management'];b=self.result(studio=self.other_studio)['management']
        self.assertEqual((a['administration_costs'],b['administration_costs']),('75.00','25.00'))
        self.assertEqual(Decimal(a['final'])+Decimal(b['final']),Decimal(company['final']))
        self.profile.allowed_studios.add(self.studio)
        response=self.client.get('/api/finance/results/',{'company':self.company.pk,'month':'2026-09','studio':self.other_studio.pk})
        self.assertEqual(response.status_code,404)
        own=self.result(studio=self.studio)['management']
        self.assertEqual(own['administration_costs'],'75.00')

    def test_default_csv_uses_same_provisional_result_and_strict_export_remains_available(self):
        import csv,io
        self.profile.can_export_finance=True;self.profile.save()
        self.receipt(value='200',channel='cash');self.expense(mode='unknown')
        params={'company':self.company.pk,'month':'2026-09'}
        response=self.client.get('/api/finance/results/export/',params)
        self.assertEqual(response.status_code,200,response.content[:100])
        rows=list(csv.DictReader(io.StringIO(response.content.decode('utf-8-sig'))))
        row=next(r for r in rows if r['month']=='2026-09' and r['metric']=='final_management_result')
        self.assertEqual((row['amount'],row['status']),('82.00','provisional'))
        response=self.client.get('/api/finance/results/export/',{**params,'basis':'strict'})
        rows=list(csv.DictReader(io.StringIO(response.content.decode('utf-8-sig'))))
        self.assertEqual(next(r for r in rows if r['month']=='2026-09' and r['metric']=='final_management_result')['amount'],'')


@override_settings(FINANCE_ENABLED=True)
class SpainProvisionalResultTests(APITestCase):
    setUp=es_fixtures.MindbodyFinanceTests.setUp
    row=es_fixtures.MindbodyFinanceTests.row
    report=es_fixtures.MindbodyFinanceTests.report

    def test_agreed_21_percent_estimate_preserves_mindbody_source_and_net_operation(self):
        from core_data.models import SaleRawRow
        self.report([self.row(amount=121,method='Efectivo')])
        source=deepcopy(SaleRawRow.objects.get().normalized_payload)
        account=Account.objects.create(company=self.company,name='Example bank',currency='EUR')
        category=Category.objects.create(company=self.company,name='Example cost',default_treatment='operating')
        m=BankMovement.objects.create(account=account,provider='manual',fingerprint='x'*64,source={'direction':'debit','bank_date':'2026-10-06','currency':'EUR','amount':'-121'})
        BankMovementClassification.objects.create(movement=m,movement_kind='expense',studio=self.studio,expense_period='2026-10-01',category=category)
        r=self.client.get('/api/finance/results/',{'company':self.company.pk,'month':'2026-10'})
        self.assertEqual(r.status_code,200,r.data)
        d=r.data['months'][0]['management']
        self.assertEqual((d['sales'],d['costs'],d['collected'],d['paid'],d['borne'],d['activity'],d['final']),('100.00','100.00','21.00','21.00','0.00','0.00','0.00'))
        self.assertEqual(SaleRawRow.objects.get().normalized_payload,source)
