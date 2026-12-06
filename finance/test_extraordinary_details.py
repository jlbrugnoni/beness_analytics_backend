from decimal import Decimal
from django.test import override_settings
from rest_framework.test import APITestCase
from . import test_results as fixtures
from .models import BankMovementClassification,TaxSettlement,Category


@override_settings(FINANCE_ENABLED=True)
class ExtraordinaryDetailsTests(APITestCase):
    setUp=fixtures.FinancialResultTests.setUp
    receipt=fixtures.FinancialResultTests.receipt
    actual=fixtures.FinancialResultTests.actual
    expense=fixtures.FinancialResultTests.expense

    def details(self,kind,month='2026-09',**query):
        r=self.client.get('/api/finance/results/extraordinary-details/',{'company':self.company.pk,'month':month,'kind':kind,**query})
        self.assertEqual(r.status_code,200,r.data);return r.data

    def test_outflows_match_summary_and_use_expense_month_with_tax_estimates(self):
        a=self.expense(total='110',mode='rate',tax_rate='10',treatment='extraordinary')
        b=self.expense(total='118',mode='unknown',treatment='extraordinary')
        self.expense(total='50',mode='no_tax')
        detail=self.details('outflow')
        self.assertEqual({r['id'] for r in detail['results']},{a.pk,b.pk})
        self.assertEqual(sum(Decimal(r['net']) for r in detail['results']),Decimal('200.00'))
        self.assertTrue(next(r for r in detail['results'] if r['id']==b.pk)['estimated'])
        self.assertEqual(self.details('outflow',month='2026-10')['count'],0)
        summary=self.client.get('/api/finance/results/',{'company':self.company.pk,'month':'2026-09'}).data['months'][0]['management']
        self.assertEqual(summary['extraOut'],'200.00')
        self.assertEqual(self.details('outflow',limit=1)['count'],2)
        self.assertEqual(len(self.details('outflow',limit=1,offset=1)['results']),1)

    def test_inflows_use_operation_month_and_exclude_collections_refunds_transfers(self):
        movement=self.actual(value='500',kind='extraordinary',bank_day='2026-10-01',operation='2026-09-30')
        self.actual(value='100');self.actual(value='200',kind='refund');self.actual(value='300',kind='internal_transfer')
        d=self.details('inflow')
        self.assertEqual(d['count'],1);row=d['results'][0]
        self.assertEqual((row['id'],row['gross'],row['net'],row['period']),(movement.pk,'500.00','500.00','2026-09-30'))
        self.assertEqual(self.details('inflow',month='2026-10')['count'],0)

    def test_sensitive_sources_and_account_scope_remain_restricted(self):
        movement=self.expense(mode='no_tax',treatment='extraordinary')
        self.profile.can_view_sensitive_finance=False;self.profile.save()
        detail=self.details('outflow')
        self.assertTrue(detail['restricted_details']);self.assertEqual(detail['results'],[])
        self.assertEqual(detail['count'],0)
        self.profile.can_view_sensitive_finance=True;self.profile.save()
        self.profile.allowed_studios.add(self.studio)
        self.assertEqual(self.client.get('/api/finance/results/extraordinary-details/',{'company':self.company.pk,'month':'2026-09','kind':'outflow'}).status_code,404)
        self.assertEqual(self.client.get('/api/finance/results/extraordinary-details/',{'company':self.company.pk,'month':'2026-09','kind':'outflow','studio':self.other_studio.pk}).status_code,404)
        own=self.details('outflow',studio=self.studio.pk)
        self.assertTrue(own['restricted_details']);self.assertEqual(own['results'],[])

    def test_tax_settlements_are_not_duplicated_in_extraordinary_details(self):
        movement=self.expense(total='100',mode='no_tax',treatment='extraordinary')
        TaxSettlement.objects.create(company=self.company,movement=movement,kind='payment',allocations=[{'month':'2026-09','amount':'100.00'}],source_snapshot=movement.source,note='Example')
        self.assertEqual(self.details('outflow')['count'],0)
        self.assertEqual(self.client.post('/api/finance/results/extraordinary-details/',{}).status_code,405)
        self.assertEqual(self.client.get('/api/finance/results/extraordinary-details/',{'company':self.company.pk,'month':'2026-09','kind':'refund'}).status_code,400)
