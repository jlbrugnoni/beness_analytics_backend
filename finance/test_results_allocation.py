"""Studio totals conserve company cents; privacy and incomplete inputs stay explicit."""
from decimal import Decimal
from datetime import date
from . import test_results as fixtures
from rest_framework.test import APITestCase
from django.test import override_settings
from .models import BankMovementClassification, Category, TaxAdjustment
from .results import allocate


@override_settings(FINANCE_ENABLED=True)
class StudioResultsTests(APITestCase):
    setUp=fixtures.FinancialResultTests.setUp
    receipt=fixtures.FinancialResultTests.receipt
    actual=fixtures.FinancialResultTests.actual
    setup_tax=fixtures.FinancialResultTests.setup_tax
    get=fixtures.FinancialResultTests.get

    def expense(self,**kwargs):
        movement=fixtures.FinancialResultTests.expense(self,**kwargs)
        movement.refresh_from_db()
        return movement

    def shared(self,total='100.00',mode='no_tax'):
        movement=self.expense(total=total,mode=mode)
        BankMovementClassification.objects.filter(movement=movement).update(administration=True,studio=None)
        return movement

    def revenue(self,a='75.00',b='25.00'):
        self.setup_tax()
        self.receipt(value=a,channel='cash')
        other=self.receipt(number='2',value=b)
        other.studio=self.other_studio;other.save()
        return other

    def studio_result(self,studio):
        return self.get(studio=studio.pk)['months'][0]

    def details(self,category,**query):
        response=self.client.get('/api/finance/results/expense-details/',{'company':self.company.pk,'month':'2026-09','category':category,**query})
        self.assertEqual(response.status_code,200,response.data)
        return response.data

    def test_gross_sales_weight_before_fees_expense_month_and_conservation(self):
        self.revenue();self.shared()
        company=self.get()['months'][0];a=self.studio_result(self.studio);b=self.studio_result(self.other_studio)
        self.assertEqual((a['costs'],b['costs']),('75.00','25.00'))
        self.assertEqual((a['administration_costs_known'],b['administration_costs_known']),('75.00','25.00'))
        for field in ('sales','sales_gross','fees','costs','expense_gross','activity','paid','borne','final'):
            self.assertEqual(Decimal(a[field])+Decimal(b[field]),Decimal(company[field]),field)
        self.assertEqual(self.get(month='2026-10',studio=self.studio.pk)['months'][0]['costs'],'0.00')

    def test_rounding_deterministic_daily_fees_and_tax_conserve_cents(self):
        self.setup_tax();self.receipt(value='0.14');r=self.receipt(number='2',value='0.14');r.studio=self.other_studio;r.save()
        self.shared(total='0.03',mode='rate')
        c=self.get()['months'][0];a=self.studio_result(self.studio);b=self.studio_result(self.other_studio)
        for field in ('sales','fees','costs','expense_gross','paid'):
            self.assertEqual(Decimal(a[field])+Decimal(b[field]),Decimal(c[field]),field)
        self.assertEqual(allocate(Decimal('.01'),{2:Decimal(1),1:Decimal(1)}),{1:Decimal('.01'),2:Decimal('0')})

    def test_zero_sales_shared_expense_stays_pending_including_category(self):
        self.setup_tax();m=self.shared()
        a=self.studio_result(self.studio)
        self.assertIsNone(a['costs']);self.assertIsNone(a['activity'])
        self.assertEqual(a['issues']['administration_allocation_pending'],1)
        self.assertIsNone(a['categories'][0]['net'])
        detail=self.details(m.classification.category_id,studio=self.studio.pk)
        self.assertTrue(detail['allocation_pending']);self.assertEqual(detail['results'],[])

    def test_unassigned_revenue_never_reweights_only_visible_studios(self):
        r=self.revenue();r.studio=None;r.sale.studio=None;r.sale.save();r.save();self.shared()
        self.profile.allowed_studios.add(self.studio)
        a=self.studio_result(self.studio)
        self.assertIsNone(a['sales']);self.assertIsNone(a['costs'])
        self.assertEqual(a['issues']['sales_studio_missing'],1)
        self.assertNotIn('25.00',str(a))
        self.assertEqual(self.client.get('/api/finance/results/',{'company':self.company.pk,'month':'2026-09'}).status_code,404)
        self.assertEqual(self.client.get('/api/finance/results/',{'company':self.company.pk,'month':'2026-09','studio':self.other_studio.pk}).status_code,404)
        options=self.client.get('/api/finance/results/companies/').data[0]
        self.assertEqual([s['id'] for s in options['studios']],[self.studio.pk])

    def test_category_default_shared_and_zero_weight_studio_gets_no_cost(self):
        self.setup_tax();self.receipt(channel='cash');m=self.expense(mode='no_tax')
        Category.objects.filter(pk=m.classification.category_id).update(default_allocation='administration')
        BankMovementClassification.objects.filter(movement=m).update(studio=None)
        self.assertEqual(self.studio_result(self.studio)['costs'],'118.00')
        self.assertEqual(self.studio_result(self.other_studio)['costs'],'0.00')

    def test_sensitive_details_hidden_but_aggregate_chart_available(self):
        self.revenue();m=self.shared()
        self.profile.can_view_sensitive_finance=False;self.profile.save()
        detail=self.details(m.classification.category_id)
        self.assertTrue(detail['restricted_details']);self.assertEqual(detail['count'],0)
        self.assertEqual(detail['results'],[])
        self.assertEqual(self.get()['months'][0]['costs'],'100.00')

    def test_details_scope_original_date_and_allocated_value_no_other_studio(self):
        self.revenue();m=self.shared();category=m.classification.category_id
        # Synthetic fixture account authority is explicit.
        self.profile.can_view_finance_bank_accounts=True;self.profile.save()
        detail=self.details(category,studio=self.studio.pk)
        self.assertEqual(detail['count'],1)
        row=detail['results'][0]
        self.assertEqual((row['date'],row['period'],row['net']),('2026-10-02','2026-09-01','75.00'))
        self.assertEqual(row['allocation'],'administration')
        self.profile.allowed_studios.add(self.studio)
        detail=self.details(category,studio=self.studio.pk)
        self.assertTrue(detail['restricted_details']);self.assertEqual(detail['results'],[])

    def test_details_subcategory_pagination_unknown_tax_and_read_only(self):
        self.revenue();m=self.expense(mode='unknown')
        category=m.classification.category
        child=Category.objects.create(company=self.company,parent=category,name='Child',default_treatment='operating')
        BankMovementClassification.objects.filter(movement=m).update(subcategory=child)
        detail=self.details(category.pk,subcategory=child.pk,limit=1)
        self.assertEqual(detail['count'],1);self.assertIsNone(detail['results'][0]['net'])
        self.assertEqual(self.details(category.pk,subcategory=0)['count'],0)
        self.assertEqual(self.details(category.pk,subcategory=child.pk,offset=1)['results'],[])
        self.assertEqual(self.client.post('/api/finance/results/expense-details/',{}).status_code,405)

    def test_explicit_studio_assignment_wins_over_category_default_and_correction_reweights(self):
        r=self.revenue();m=self.shared()
        direct=self.expense(total='20',mode='no_tax')
        Category.objects.filter(pk=direct.classification.category_id).update(default_allocation='administration')
        self.assertEqual(self.studio_result(self.studio)['costs'],'95.00')
        # Corrected payment assignment recalculates the original expense month, with no allocation writes.
        r.studio=self.studio;r.save()
        self.assertEqual(self.studio_result(self.studio)['costs'],'120.00')
        self.assertEqual(self.studio_result(self.other_studio)['costs'],'0.00')

    def test_company_writeoff_allocated_once_and_ledger_not_repeated_per_studio(self):
        import uuid
        self.revenue()
        TaxAdjustment.objects.create(company=self.company,period=date(2026,9,1),kind='write_off',amount=Decimal('4'),note='Synthetic writeoff',request_key=uuid.uuid4())
        company=self.get()['months'][0];a=self.studio_result(self.studio);b=self.studio_result(self.other_studio)
        self.assertEqual((a['tax_writeoff'],b['tax_writeoff']),('3.00','1.00'))
        self.assertEqual(Decimal(a['final'])+Decimal(b['final']),Decimal(company['final']))
        self.assertIsNone(a['opening']);self.assertIsNone(a['payable'])

    def test_unclassified_and_no_subcategory_details_are_accessible_without_cross_category_leak(self):
        self.revenue();m=self.expense(mode='no_tax')
        BankMovementClassification.objects.filter(movement=m).update(category=None)
        data=self.details(0,subcategory=0)
        self.assertEqual(data['count'],1);self.assertIsNone(data['results'][0]['net'])
        response=self.client.get('/api/finance/results/expense-details/',{'company':self.company.pk,'month':'2026-09','category':999999})
        self.assertEqual(response.status_code,404)

    def test_partial_credit_rounding_never_exceeds_studio_tax(self):
        self.revenue(a='50',b='50');m=self.shared(total='0.04',mode='no_tax')
        BankMovementClassification.objects.filter(movement=m).update(tax_mode='manual',tax_manual_amount=Decimal('.02'),tax_credit_override=Decimal('.01'))
        a=self.studio_result(self.studio);b=self.studio_result(self.other_studio)
        for d in (a,b):
            self.assertEqual(Decimal(d['creditable'])+Decimal(d['borne']),Decimal(d['paid']))
            self.assertGreaterEqual(Decimal(d['borne']),0)
        self.assertEqual(Decimal(a['creditable'])+Decimal(b['creditable']),Decimal('.01'))

    def test_invalid_detail_source_is_not_fabricated_zero(self):
        self.revenue();m=self.expense(mode='no_tax')
        m.source['amount']='invalid';m.save()
        row=self.details(m.classification.category_id)['results'][0]
        self.assertIsNone(row['gross']);self.assertIsNone(row['net'])

    def test_before_and_after_administration_bridge_uses_sales_before_fees(self):
        self.revenue();self.shared();self.expense(total='10',mode='no_tax')
        a=self.studio_result(self.studio);b=self.studio_result(self.other_studio)
        self.assertEqual((a['direct_costs'],a['activity_before_administration'],a['administration_costs'],a['activity']),('10.00','65.00','75.00','-10.00'))
        self.assertEqual((b['activity_before_administration'],b['administration_costs'],b['activity']),('24.12','25.00','-0.88'))
        for d in (a,b):
            self.assertEqual(Decimal(d['activity_before_administration'])-Decimal(d['administration_costs']),Decimal(d['activity']))

    def test_unknown_shared_tax_only_blocks_after_administration(self):
        self.revenue();self.shared(mode='unknown')
        d=self.studio_result(self.studio)
        self.assertEqual(d['activity_before_administration'],'75.00')
        self.assertEqual(d['direct_costs'],'0.00')
        self.assertIsNone(d['administration_costs']);self.assertIsNone(d['activity'])

    def test_unknown_direct_cost_blocks_before_administration(self):
        self.revenue();self.expense(mode='unknown');self.shared()
        d=self.studio_result(self.studio)
        self.assertIsNone(d['direct_costs']);self.assertIsNone(d['activity_before_administration'])
        self.assertEqual(d['administration_costs'],'75.00');self.assertIsNone(d['activity'])

    def test_no_sales_allocation_pending_does_not_fabricate_after_result(self):
        self.setup_tax();self.shared()
        d=self.studio_result(self.studio)
        self.assertEqual(d['activity_before_administration'],'0.00')
        self.assertIsNone(d['administration_costs']);self.assertIsNone(d['activity'])

    def test_missing_allocation_is_pending_gross_not_zero(self):
        self.setup_tax();self.shared()
        d=self.studio_result(self.studio)
        self.assertIsNone(d['costs_gross'])
        self.assertIsNone(d['categories'][0]['gross'])
        self.assertIsNone(d['categories'][0]['items'][0]['gross'])

    def test_recorded_operating_total_excludes_extraordinary_expense(self):
        self.revenue();self.expense(total='118',mode='unknown')
        self.expense(total='200',mode='unknown',treatment='extraordinary')
        d=self.get()['months'][0]
        self.assertEqual(d['expense_gross'],'318.00')
        self.assertEqual(d['costs_gross'],'118.00')
        self.assertEqual(sum(Decimal(c['gross']) for c in d['categories']),Decimal('118'))
