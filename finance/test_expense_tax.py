"""Tax-inclusive expense behavior and existing operational safety contracts."""
from decimal import Decimal
from django.test import SimpleTestCase, override_settings
from rest_framework.test import APITestCase
from .expense_tax import breakdown
from .models import BankEvent
from . import test_bank_classification as bank_fixtures
from . import test_money_ledger as money_fixtures


class ExpenseTaxMathTests(SimpleTestCase):
    def test_rates_round_net_once_and_preserve_gross(self):
        for gross,rate,net,tax in [('121','21','100.00','21.00'),('118','18','100.00','18.00'),('110','10','100.00','10.00'),('0.03','21','0.02','0.01')]:
            result=breakdown({'direction':'debit','amount':'-'+gross},{'movement_kind':'expense','tax_mode':'rate','tax_rate':rate})
            self.assertEqual((result['net'],result['tax']),(net,tax))
            self.assertEqual(Decimal(result['gross']),Decimal(result['net'])+Decimal(result['tax']))

    def test_unknown_zero_manual_and_nonexpense_are_distinct(self):
        source={'direction':'debit','amount':'-121.00'}
        self.assertIsNone(breakdown(source,{'tax_mode':'unknown'})['net'])
        self.assertEqual(breakdown(source,{'tax_mode':'no_tax'})['net'],'121.00')
        self.assertEqual(breakdown(source,{'tax_mode':'manual','tax_manual_amount':'15.50'})['net'],'105.50')
        self.assertEqual(breakdown(source,{'tax_mode':'manual','tax_manual_amount':'122'})['status'],'invalid')
        self.assertEqual(breakdown(source,{'movement_kind':'refund'})['status'],'not_applicable')
        self.assertEqual(breakdown({'direction':'credit','amount':'121'}, {})['status'],'not_applicable')


@override_settings(FINANCE_ENABLED=True)
class ExpenseTaxAPITests(APITestCase):
    def setUp(self):
        bank_fixtures.BankClassificationTests.setUp(self)
        from .models import TaxSetup
        # Explicitly disabled defaults exercise the original unknown-input contract.
        TaxSetup.objects.create(company=self.company,default_expense_rate=None)

    records=bank_fixtures.BankClassificationTests.records
    post=bank_fixtures.BankClassificationTests.post
    preview=bank_fixtures.BankClassificationTests.preview
    upload=bank_fixtures.BankClassificationTests.upload
    commit=bank_fixtures.BankClassificationTests.commit
    processing=bank_fixtures.BankClassificationTests.processing
    assign=bank_fixtures.BankClassificationTests.assign

    def test_imported_tax_is_unknown_without_changing_operational_review(self):
        self.records()
        response=self.assign(self.debit,category=self.category.pk,subcategory=self.subcategory.pk,studio=self.studio.pk,expense_period='2026-09-01',reviewed=True)
        self.assertEqual(response.status_code,200,response.data)
        self.assertTrue(response.data['classification']['reviewed'])
        self.assertEqual(response.data['expense_tax']['status'],'unknown')
        self.assertIsNone(response.data['expense_tax']['net'])

    def test_rate_and_manual_updates_preserve_source_and_audit_inputs(self):
        self.records();source=dict(self.debit.source)
        response=self.assign(self.debit,tax_mode='rate',tax_rate='18')
        self.assertEqual(response.status_code,200,response.data)
        self.assertEqual(response.data['expense_tax']['tax'],'3.05')
        self.debit.refresh_from_db();self.assertEqual(self.debit.source,source)
        event=BankEvent.objects.get(action='classify')
        self.assertEqual(event.before['classification']['tax_mode'],'unknown')
        self.assertEqual(Decimal(event.after['classification']['tax_rate']),Decimal('18'))
        response=self.assign(self.debit,tax_mode='manual',tax_manual_amount='2.50')
        self.assertEqual(response.status_code,200,response.data)
        self.assertIsNone(response.data['classification']['tax_rate'])
        self.assertEqual(response.data['expense_tax']['net'],'17.50')
        self.debit.refresh_from_db()
        response=self.assign(self.debit,tax_mode='unknown')
        self.assertEqual(response.status_code,200,response.data)
        self.assertIsNone(response.data['classification']['tax_manual_amount'])
        self.assertIsNone(response.data['expense_tax']['net'])

    def test_invalid_tax_and_credit_tax_are_rejected_atomically(self):
        self.records()
        for values in [dict(tax_mode='rate'),dict(tax_mode='rate',tax_rate='0'),dict(tax_mode='rate',tax_rate='101'),dict(tax_mode='rate',tax_rate='NaN'),dict(tax_mode='manual',tax_manual_amount='20.01'),dict(tax_mode='manual',tax_manual_amount='-1'),dict(tax_mode='no_tax',tax_rate='18')]:
            response=self.assign(self.debit,**values)
            self.assertEqual(response.status_code,400,response.data)
        self.assertEqual(self.assign(self.credit,tax_mode='no_tax').status_code,400)
        self.assertFalse(BankEvent.objects.filter(action='classify').exists())
        self.debit.refresh_from_db();self.assertEqual(self.debit.revision,1)

    def test_permissions_review_locks_stale_edits_and_read_only_computed_fields(self):
        self.records()
        self.profile.can_edit_finance=False;self.profile.save()
        self.assertEqual(self.assign(self.debit,tax_mode='no_tax').status_code,403)
        self.profile.can_edit_finance=True;self.profile.save()
        response=self.assign(self.debit,tax_mode='no_tax',category=self.category.pk,subcategory=self.subcategory.pk,studio=self.studio.pk,expense_period='2026-09-01',reviewed=True)
        self.assertEqual(response.status_code,200,response.data)
        # Correct revision still cannot bypass the reviewed lock.
        self.debit.refresh_from_db()
        self.assertEqual(self.assign(self.debit,tax_mode='rate',tax_rate='18').status_code,400)
        self.profile.can_reopen_finance=True;self.profile.save()
        self.assertEqual(self.client.post(f'/api/finance/movements/{self.debit.pk}/reopen/',{'expected_revision':self.debit.revision},format='json').status_code,200)
        self.assertEqual(self.assign(self.debit,tax_mode='rate',tax_rate='18').status_code,409)
        self.debit.refresh_from_db()
        self.assertEqual(self.assign(self.debit,expense_tax={'net':'0'}).status_code,400)
        self.assertEqual(self.assign(self.debit,tax_mode='rate',tax_rate='18').status_code,200)

    def test_overlap_preserves_tax_and_source_correction_recomputes_percentage(self):
        from .test_bank_posting import BASE
        self.records();self.assertEqual(self.assign(self.debit,tax_mode='rate',tax_rate='18').status_code,200)
        self.post();self.debit.refresh_from_db()
        self.assertEqual(self.debit.classification.tax_mode,'rate')
        changed=self.preview(BASE.replace('20.00,180.00','118.00,180.00'))
        self.assertEqual(self.commit(changed).status_code,200)
        plan=self.processing(changed);row=next(r for r in plan['rows']['results'] if r['source']['direction']=='debit')
        response=self.client.post(f'/api/finance/bank-imports/{changed}/resolve/',{'expected_plan':plan['token'],'decision_id':row['decision_id'],'expected_revision':row['revision'],'action':'correct','note':'Correct total','movement_id':self.debit.pk,'expected_movement_revision':self.debit.revision},format='json')
        self.assertEqual(response.status_code,200,response.data)
        detail=self.client.get(f'/api/finance/movements/{self.debit.pk}/').data
        self.assertEqual(detail['expense_tax']['net'],'100.00');self.assertEqual(detail['expense_tax']['tax'],'18.00')

    def test_manual_tax_invalidated_by_source_correction_stays_pending(self):
        from .test_bank_posting import BASE
        self.records();self.assertEqual(self.assign(self.debit,tax_mode='manual',tax_manual_amount='15.00').status_code,200)
        changed=self.preview(BASE.replace('20.00,180.00','10.00,180.00'))
        self.assertEqual(self.commit(changed).status_code,200)
        plan=self.processing(changed);row=next(r for r in plan['rows']['results'] if r['source']['direction']=='debit')
        self.debit.refresh_from_db()
        response=self.client.post(f'/api/finance/bank-imports/{changed}/resolve/',{'expected_plan':plan['token'],'decision_id':row['decision_id'],'expected_revision':row['revision'],'action':'correct','note':'Correct source total','movement_id':self.debit.pk,'expected_movement_revision':self.debit.revision},format='json')
        self.assertEqual(response.status_code,200,response.data)
        detail=self.client.get(f'/api/finance/movements/{self.debit.pk}/').data
        self.assertEqual(detail['classification']['tax_manual_amount'],'15.00')
        self.assertEqual(detail['expense_tax']['status'],'invalid')
        self.assertIsNone(detail['expense_tax']['net'])
        event=BankEvent.objects.get(action='correct',movement=self.debit)
        self.assertEqual(event.before['source']['amount'],'-20.00')
        self.assertEqual(event.after['source']['amount'],'-10.00')

    def test_scoped_reads_do_not_mutate_tax_and_hidden_account_cannot_be_edited(self):
        from .models import BankMovement
        self.records();count=BankEvent.objects.count()
        for _ in range(2):
            detail=self.client.get(f'/api/finance/movements/{self.debit.pk}/')
            self.assertEqual(detail.status_code,200)
        self.assertEqual(BankEvent.objects.count(),count)
        self.debit.refresh_from_db();self.assertEqual(self.debit.revision,1)
        foreign=BankMovement.objects.create(account=self.foreign,provider='caixa',fingerprint='a'*64,source={'direction':'debit','amount':'-121.00'})
        result=self.client.post(f'/api/finance/movements/{foreign.pk}/assign/',{'expected_revision':1,'tax_mode':'no_tax'},format='json')
        self.assertEqual(result.status_code,404)

    def test_changing_expense_to_internal_transfer_clears_tax(self):
        self.records();self.assertEqual(self.assign(self.debit,tax_mode='rate',tax_rate='18').status_code,200)
        self.debit.refresh_from_db()
        response=self.assign(self.debit,movement_kind='internal_transfer')
        self.assertEqual(response.status_code,200,response.data)
        self.assertEqual(response.data['classification']['tax_mode'],'unknown')
        self.assertEqual(response.data['expense_tax']['status'],'not_applicable')


@override_settings(FINANCE_ENABLED=True)
class ManualExpenseTaxTests(APITestCase):
    setUp=money_fixtures.MoneyLedgerTests.setUp
    payload=money_fixtures.MoneyLedgerTests.payload
    create=money_fixtures.MoneyLedgerTests.create

    def test_manual_expense_tax_survives_older_client_edit_and_revalidates_new_amount(self):
        obj,body=self.create(direction='debit',amount='121.00',tax_mode='manual',tax_manual_amount='21.00')
        self.assertEqual(obj.classification.tax_manual_amount,Decimal('21'))
        older={key:value for key,value in body.items() if not key.startswith('tax_')}
        response=self.client.post(f'/api/finance/movements/{obj.pk}/edit-entry/',{**older,'amount':'150.00','expected_revision':obj.revision},format='json')
        self.assertEqual(response.status_code,200,response.data)
        self.assertEqual(response.data['expense_tax']['net'],'129.00')
        obj.refresh_from_db()
        response=self.client.post(f'/api/finance/movements/{obj.pk}/edit-entry/',{**older,'amount':'20.00','expected_revision':obj.revision},format='json')
        self.assertEqual(response.status_code,400,response.data)
        obj.refresh_from_db();self.assertEqual(obj.source['amount'],'-150.00')

    def test_manual_full_edit_can_change_tax_mode_without_resending_obsolete_inputs(self):
        obj,body=self.create(direction='debit',amount='121.00',tax_mode='rate',tax_rate='21')
        payload={key:value for key,value in body.items() if not key.startswith('tax_')}
        response=self.client.post(f'/api/finance/movements/{obj.pk}/edit-entry/',{**payload,'tax_mode':'manual','tax_manual_amount':'15.00','expected_revision':obj.revision},format='json')
        self.assertEqual(response.status_code,200,response.data)
        self.assertIsNone(response.data['classification']['tax_rate'])
        self.assertEqual(response.data['expense_tax']['net'],'106.00')
