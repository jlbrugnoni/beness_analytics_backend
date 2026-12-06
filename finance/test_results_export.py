import csv
import io
from django.test import override_settings
from rest_framework.test import APITestCase
from . import test_results as fixtures
from .models import BankMovementClassification


@override_settings(FINANCE_ENABLED=True)
class ResultExportTests(APITestCase):
    setUp=fixtures.FinancialResultTests.setUp
    receipt=fixtures.FinancialResultTests.receipt
    actual=fixtures.FinancialResultTests.actual
    expense=fixtures.FinancialResultTests.expense
    setup_tax=fixtures.FinancialResultTests.setup_tax

    def export(self,**extra):
        return self.client.get('/api/finance/results/export/',{'company':self.company.pk,'month':'2026-09','basis':'strict',**extra})

    def allow(self):
        self.profile.can_export_finance=True;self.profile.save()

    def read(self,response):
        self.assertEqual(response.status_code,200)
        self.assertTrue(response.content.startswith(b'\xef\xbb\xbf'))
        self.assertEqual(response['Cache-Control'],'private, no-store')
        return list(csv.DictReader(io.StringIO(response.content.decode('utf-8-sig'))))

    def test_permission_scope_and_no_raw_sensitive_expense_export(self):
        self.setup_tax();self.receipt();self.expense()
        self.assertEqual(self.export().status_code,403)
        self.allow();self.profile.can_view_sensitive_finance=False;self.profile.save()
        rows=self.read(self.export())
        self.assertNotIn('Actual receipt',str(rows));self.assertNotIn('customer',str(rows).lower())
        self.assertEqual(next(r for r in rows if r['month']=='2026-09' and r['metric']=='total_net_operating_expenses')['amount'],'-100.00')
        self.profile.allowed_studios.add(self.studio)
        self.assertEqual(self.export().status_code,404)
        self.assertEqual(self.export(studio=self.other_studio.pk).status_code,404)
        scoped=self.read(self.export(studio=self.studio.pk))
        self.assertTrue(all(r['studio']==self.studio.name for r in scoped))
        self.assertNotIn('Actual receipt',str(scoped))

    def test_unknown_is_blank_with_pending_and_excel_formula_names_escaped(self):
        self.setup_tax();self.receipt();movement=self.expense(mode='unknown')
        category=movement.classification.category
        # The helper caches its initial classification; load actual category through DB.
        category=BankMovementClassification.objects.get(movement=movement).category
        category.name='=HYPERLINK("example")';category.save()
        self.allow();rows=self.read(self.export())
        selected=[r for r in rows if r['month']=='2026-09']
        cost=next(r for r in selected if r['metric']=='total_net_operating_expenses')
        self.assertEqual((cost['amount'],cost['status']),('','pending'))
        self.assertTrue(next(r for r in selected if r['metric']=='category_total')['category'].startswith("'="))
        self.assertEqual([rows[0]['month'],rows[-1]['month']],['2026-09','2026-08'])

    def test_studio_bridge_export_matches_api_and_rejects_other_filters(self):
        self.setup_tax();self.receipt(channel='cash');self.expense(mode='no_tax')
        self.allow();rows=self.read(self.export(studio=self.studio.pk))
        report=self.client.get('/api/finance/results/',{'company':self.company.pk,'month':'2026-09','studio':self.studio.pk}).data['months'][0]
        for metric,key in [('result_before_administration','activity_before_administration'),('result_after_administration','activity'),('final_management_result','final')]:
            row=next(r for r in rows if r['month']=='2026-09' and r['metric']==metric)
            self.assertEqual(row['amount'],report[key])
        self.assertEqual(self.export(category=1).status_code,400)

    def test_incomplete_invoice_and_unknown_tax_keep_recorded_totals_in_export(self):
        self.setup_tax();self.receipt(channel='cash')
        missing=self.receipt(number='2',value='50',channel='cash')
        missing.active=False;missing.save()
        self.expense(mode='unknown')
        self.allow()
        report=self.client.get('/api/finance/results/',{'company':self.company.pk,'month':'2026-09'}).data['months'][0]
        self.assertIsNone(report['sales']);self.assertIsNone(report['costs']);self.assertIsNone(report['final'])
        self.assertEqual((report['sales_gross'],report['expense_gross']),('100.00','118.00'))
        self.assertEqual(report['issues']['invoice_without_payments'],1)
        self.assertEqual(report['issues']['expense_tax_missing'],1)
        rows=[r for r in self.read(self.export()) if r['month']=='2026-09']
        recorded={r['metric']:r for r in rows if r['section']=='recorded_totals'}
        self.assertEqual((recorded['sales_payments_recorded_gross']['amount'],recorded['sales_payments_recorded_gross']['status']),('100.00','recorded'))
        self.assertEqual((recorded['expenses_recorded_gross']['amount'],recorded['expenses_recorded_gross']['status']),('118.00','recorded'))
        self.assertTrue(all(r['status']=='pending' and r['amount']=='' for r in rows if r['metric'] in ('sales','total_net_operating_expenses','final_management_result')))

    def test_recorded_category_subcategory_and_total_survive_unknown_tax(self):
        self.setup_tax();self.receipt(channel='cash');movement=self.expense(mode='unknown')
        from .models import Category
        parent=BankMovementClassification.objects.get(movement=movement).category
        child=Category.objects.create(company=self.company,parent=parent,name='Child expense',default_treatment='operating')
        BankMovementClassification.objects.filter(movement=movement).update(subcategory=child)
        report=self.client.get('/api/finance/results/',{'company':self.company.pk,'month':'2026-09'}).data['months'][0]
        self.assertEqual(report['costs_gross'],'118.00');self.assertIsNone(report['costs'])
        self.assertEqual(report['categories'][0]['gross'],'118.00');self.assertIsNone(report['categories'][0]['net'])
        self.assertEqual(report['categories'][0]['items'][0]['gross'],'118.00');self.assertIsNone(report['categories'][0]['items'][0]['net'])
        self.allow();rows=[r for r in self.read(self.export()) if r['month']=='2026-09']
        for metric in ('operating_expenses_recorded_gross','category_total_gross','subcategory_total_gross'):
            row=next(r for r in rows if r['metric']==metric)
            self.assertEqual((row['amount'],row['status']),('-118.00','recorded'))
