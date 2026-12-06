"""Management results: paid allocations, tax completeness, scopes and no writes."""
from datetime import date
from decimal import Decimal
from django.test import override_settings
from rest_framework.test import APITestCase
from . import test_closures as fixtures
from . import test_mindbody as es_fixtures
from .models import BankMovementClassification, Category, TaxProfile, BankEvent, PaymentEvent


@override_settings(FINANCE_ENABLED=True)
class FinancialResultTests(APITestCase):
    setUp=fixtures.ClosureTests.setUp
    receipt=fixtures.ClosureTests.receipt
    actual=fixtures.ClosureTests.actual

    def setup_tax(self):
        TaxProfile.objects.create(company=self.company,treatment='no_tax')

    def expense(self,total='118.00',mode='rate',tax_rate='18',period='2026-09-01',bank_day='2026-10-02',treatment='operating'):
        category=Category.objects.create(company=self.company,name=f'Category {Category.objects.count()}',default_treatment=treatment,sensitive=True)
        movement=self.actual(value='-'+total,bank_day=bank_day)
        movement.source['direction']='debit';movement.save()
        BankMovementClassification.objects.filter(movement=movement).update(movement_kind='expense',operation_date=None,expense_period=period,category=category,tax_mode=mode,tax_rate=Decimal(tax_rate) if mode=='rate' else None)
        return movement

    def get(self,month='2026-09',**extra):
        response=self.client.get('/api/finance/results/',{'company':self.company.pk,'month':month,**extra})
        self.assertEqual(response.status_code,200,response.data)
        return response.data

    def test_payment_date_partial_payments_fees_and_bank_collections_not_double_counted(self):
        self.setup_tax();r=self.receipt(value='60.00',day='2026-08-31')
        r.sale.source['invoice_total']='100.00';r.sale.save()
        self.receipt(number='2',value='40.00',day='2026-09-01',sale=r.sale)
        self.actual(value='38.60');self.actual(value='500',kind='internal_transfer')
        report=self.get();sep,aug=report['months']
        self.assertEqual([sep['month'],aug['month']],['2026-09','2026-08'])
        self.assertEqual((sep['sales'],aug['sales']),('40.00','60.00'))
        self.assertEqual((sep['fees'],aug['fees']),('1.40','2.10'))
        self.assertEqual(sep['activity'],'38.60');self.assertEqual(sep['final'],'38.60')
        self.assertEqual(sep['excluded']['actual_collection'],1)
        self.assertEqual(sep['excluded']['internal_transfer'],1)

    def test_expense_month_tax_and_sensitive_totals_without_private_detail_permission(self):
        self.setup_tax();self.receipt(value='1000.00');self.expense()
        self.profile.can_view_sensitive_finance=False;self.profile.save()
        result=self.get()['months'][0]
        self.assertEqual(result['costs'],'100.00');self.assertEqual(result['paid'],'18.00')
        self.assertEqual(result['activity'],'865.00');self.assertIsNone(result['final'])
        self.assertEqual(result['categories'][0]['net'],'100.00')
        self.assertTrue(result['categories'][0]['sensitive'])
        self.assertNotIn('Actual receipt',str(result));self.assertNotIn('customer',str(result))
        self.assertEqual(self.get(month='2026-10')['months'][0]['costs'],'0.00')

    def test_unknown_expense_tax_is_not_zero_or_exact_net_and_manual_tax_is_used(self):
        self.setup_tax();self.receipt()
        m=self.expense(mode='unknown')
        result=self.get()['months'][0]
        self.assertEqual(result['expense_gross'],'118.00');self.assertEqual(result['costs_known'],'0.00')
        self.assertIsNone(result['costs']);self.assertIsNone(result['paid']);self.assertIsNone(result['activity'])
        self.assertIsNone(result['categories'][0]['net'])
        BankMovementClassification.objects.filter(movement=m).update(tax_mode='manual',tax_manual_amount=Decimal('15.50'))
        result=self.get()['months'][0]
        self.assertEqual(result['costs'],'102.50');self.assertEqual(result['paid'],'15.50')

    def test_missing_fee_policy_missing_sales_tax_and_unclassified_expense_are_visible(self):
        self.receipt(channel='payment_link');self.expense(mode='no_tax',treatment='review')
        r=self.get()['months'][0]
        self.assertIsNone(r['sales']);self.assertIsNone(r['fees']);self.assertIsNone(r['costs']);self.assertIsNone(r['activity'])
        self.assertEqual(r['issues']['sales_tax_missing'],1)
        self.assertEqual(r['issues']['fee_policy_missing'],1)
        self.assertEqual(r['issues']['expense_treatment_missing'],1)

    def test_cancellation_restates_original_payment_month_without_double_bank_refund(self):
        self.setup_tax();r=self.receipt();r.sale.source['status_kind']='cancelled';r.sale.cancellation_treatment='refund';r.sale.save()
        self.actual(value='100',kind='refund')
        debit=self.actual(value='-100',kind='refund');debit.source['direction']='debit';debit.save()
        result=self.get()['months'][0]
        self.assertEqual(result['sales'],'0.00');self.assertEqual(result['costs'],'0.00')
        self.assertEqual(result['excluded']['customer_refund'],1)
        self.assertIsNone(result['fees']);self.assertEqual(result['issues']['refund_fee_review'],1)

    def test_extraordinary_money_stays_out_of_activity(self):
        self.setup_tax();self.receipt(channel='cash',value='1000')
        self.actual(value='500',kind='extraordinary');self.expense(total='200',mode='no_tax',treatment='extraordinary')
        result=self.get()['months'][0]
        self.assertEqual(result['activity'],'1000.00');self.assertEqual(result['extraIn'],'500.00')
        self.assertEqual(result['extraOut'],'200.00');self.assertEqual(result['final'],'1300.00')

    def test_unknown_extraordinary_tax_does_not_hide_operating_activity(self):
        self.setup_tax();self.receipt(channel='cash',value='1000')
        self.expense(total='200',mode='unknown',treatment='extraordinary')
        result=self.get()['months'][0]
        self.assertEqual(result['costs'],'0.00');self.assertEqual(result['activity'],'1000.00')
        self.assertIsNone(result['extraOut']);self.assertIsNone(result['final'])

    def test_scope_filters_permissions_and_get_no_write(self):
        self.setup_tax();self.receipt();before=(BankEvent.objects.count(),PaymentEvent.objects.count())
        response=self.client.get('/api/finance/results/',{'company':self.company.pk,'month':'2026-01','months':12})
        self.assertEqual(response.status_code,200,response.data);self.assertEqual(len(response.data['months']),12)
        self.assertEqual(response.data['months'][-1]['month'],'2025-02')
        self.assertEqual(response['Cache-Control'],'private, no-store')
        self.assertEqual(before,(BankEvent.objects.count(),PaymentEvent.objects.count()))
        self.assertEqual(self.client.post('/api/finance/results/',{},format='json').status_code,405)
        for query in ({'month':'0000-01'},{'months':24}):
            self.assertEqual(self.client.get('/api/finance/results/',{'company':self.company.pk,'month':'2026-09',**query}).status_code,400)
        self.profile.allowed_studios.add(self.studio)
        self.assertEqual(self.client.get('/api/finance/results/',{'company':self.company.pk,'month':'2026-09'}).status_code,404)
        self.assertFalse(self.client.get('/api/finance/results/companies/').data[0]['company_total_allowed'])
        self.profile.allowed_studios.clear();self.profile.can_view_money=False;self.profile.save()
        self.assertEqual(self.client.get('/api/finance/results/companies/').status_code,403)


@override_settings(FINANCE_ENABLED=True)
class SpainResultTests(APITestCase):
    setUp=es_fixtures.MindbodyFinanceTests.setUp
    row=es_fixtures.MindbodyFinanceTests.row
    report=es_fixtures.MindbodyFinanceTests.report

    def get(self,month='2026-10'):
        response=self.client.get('/api/finance/results/',{'company':self.company.pk,'month':month})
        self.assertEqual(response.status_code,200,response.data)
        return response.data['months'][0]

    def test_latest_mindbody_report_explicit_tax_and_split_payments_count_item_tax_once(self):
        self.report([self.row(amount=121,_tax=21,_paid_total=60),self.row(amount=121,_tax=21,_paid_total=61,method='Efectivo')])
        r=self.get();self.assertEqual(r['sales_gross'],'121.00');self.assertEqual(r['sales'],'100.00');self.assertEqual(r['collected'],'21.00')
        self.assertEqual(r['issues']['fee_policy_missing'],1)
        self.report([self.row(amount=242,_tax=42,method='Efectivo')])
        r=self.get();self.assertEqual(r['sales'],'200.00');self.assertEqual(r['fees'],'0.00')
        self.assertEqual(r['provenance']['mindbody_sales'],1)

    def test_missing_tax_is_not_guessed_as_zero_and_other_company_same_site_blocked(self):
        from .models import Company
        payload=self.row(amount=121);payload.pop('_tax')
        self.report([payload]);r=self.get();self.assertIsNone(r['sales']);self.assertEqual(r['issues']['sales_tax_missing'],1)
        Company.objects.create(site=self.site,name='Another authority',default_currency='EUR')
        self.assertEqual(self.client.get('/api/finance/results/',{'company':self.company.pk,'month':'2026-10'}).status_code,400)
