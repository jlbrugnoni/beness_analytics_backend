"""Management tax assumptions, carry-forward, settlements, history and guards."""
import uuid
from decimal import Decimal
from django.test import override_settings
from rest_framework.test import APITestCase
from . import test_results as fixtures
from .models import TaxSetup,TaxAdjustment,TaxSettlement,TaxProfile,PurchaseTaxPolicy,BankEvent,ConfigurationChange,BankMovementClassification


@override_settings(FINANCE_ENABLED=True)
class TaxLedgerTests(APITestCase):
    receipt=fixtures.FinancialResultTests.receipt
    actual=fixtures.FinancialResultTests.actual
    expense=fixtures.FinancialResultTests.expense
    def setUp(self):
        fixtures.FinancialResultTests.setUp(self)
        self.profile.can_manage_finance_settings=True;self.profile.can_edit_finance=True;self.profile.can_reopen_finance=True;self.profile.save()
        self.setup=TaxSetup.objects.create(company=self.company,start_month='2026-09-01',opening_credit=0,default_expense_rate=18)
        TaxProfile.objects.create(company=self.company,treatment='inclusive',rate=21)
        PurchaseTaxPolicy.objects.create(company=self.company,treatment='offset')

    def result(self,month='2026-09'):
        r=self.client.get('/api/finance/results/',{'company':self.company.pk,'month':month});self.assertEqual(r.status_code,200,r.data);return r.data['months'][0]

    def post(self,action,body):
        return self.client.post(f'/api/finance/tax-ledger/{action}/?company={self.company.pk}',body,format='json')

    def settlement(self,movement,kind='payment',allocations=None):
        movement.refresh_from_db()
        return self.post('settlement',{'movement':movement.pk,'expected_revision':movement.revision,'kind':kind,'allocations':allocations or [{'month':'2026-09','amount':str(abs(Decimal(movement.source['amount'])))}],'note':'Example confirmed tax settlement'})

    def editable_expense(self,total='1050'):
        obj=self.expense(total=total,mode='no_tax',period='2026-09-01')
        BankMovementClassification.objects.filter(movement=obj).update(reviewed=False)
        return obj

    def test_monthly_payable_is_separate_from_profit_and_purchase_tax_is_not_counted_twice(self):
        self.receipt(value='12100',channel='cash');self.expense(total='6050',tax_rate='21')
        r=self.result();self.assertEqual((r['collected'],r['paid'],r['creditable']),('2100.00','1050.00','1050.00'))
        self.assertEqual((r['opening'],r['used'],r['payable'],r['closing']),('0.00','1050.00','1050.00','0.00'))
        self.assertEqual(r['management_tax_difference'],'-1050.00');self.assertEqual(r['final'],'5000.00')
        payment=self.editable_expense();response=self.settlement(payment)
        self.assertEqual(response.status_code,201,response.data)
        r=self.result();self.assertEqual(r['tax_paid_to_date'],'1050.00');self.assertEqual(r['tax_outstanding'],'0.00');self.assertEqual(r['final'],'5000.00')
        self.assertEqual(self.settlement(payment).status_code,409)
        self.assertEqual(TaxSettlement.objects.count(),1)

    def test_credit_carries_to_next_month_and_historical_tax_changes_restate_later_months(self):
        self.receipt(value='6050',channel='cash');expense=self.expense(total='12100',tax_rate='21')
        self.receipt(number='2',value='12100',channel='cash',day='2026-10-01')
        self.assertEqual(self.result()['closing'],'1050.00')
        r=self.result('2026-10');self.assertEqual(r['opening'],'1050.00');self.assertEqual(r['payable'],'1050.00')
        reopened=self.client.post(f'/api/finance/movements/{expense.pk}/reopen/',{'expected_revision':expense.revision},format='json');self.assertEqual(reopened.status_code,200,reopened.data)
        expense.refresh_from_db()
        changed=self.client.post(f'/api/finance/movements/{expense.pk}/assign/',{'expected_revision':expense.revision,'tax_mode':'manual','tax_manual_amount':'1050.00','tax_rate':None},format='json');self.assertEqual(changed.status_code,200,changed.data)
        self.assertEqual(self.result()['closing'],'0.00');self.assertEqual(self.result('2026-10')['payable'],'2100.00')
        self.assertTrue(BankEvent.objects.filter(movement=expense,action='classify').exists())

    def test_unconfirmed_opening_and_eligibility_never_fabricate_credits(self):
        self.setup.opening_credit=None;self.setup.save()
        self.receipt(value='6050',channel='cash');self.expense(total='12100',tax_rate='21')
        r=self.result();self.assertEqual(r['management_tax_difference'],'1050.00');self.assertIsNone(r['opening']);self.assertIsNone(r['closing'])
        PurchaseTaxPolicy.objects.filter(company=self.company).delete()
        r=self.result();self.assertIsNone(r['creditable']);self.assertIsNone(r['borne']);self.assertIsNone(r['final'])
        self.assertEqual(r['issues']['tax_eligibility_pending'],1)

    def test_nonrecoverable_tax_is_cost_below_activity_without_a_false_credit(self):
        TaxProfile.objects.filter(company=self.company).update(treatment='no_tax',rate=None)
        PurchaseTaxPolicy.objects.filter(company=self.company).update(treatment='cost')
        self.receipt(value='1000',channel='cash');self.expense()
        r=self.result();self.assertEqual(r['activity'],'900.00');self.assertEqual(r['borne'],'18.00');self.assertEqual(r['final'],'882.00')
        self.assertEqual(r['creditable'],'0.00');self.assertEqual(r['closing'],'0.00');self.assertEqual(r['management_tax_difference'],'18.00')

    def test_category_rule_precedence_and_bounded_manual_credit_exception(self):
        expense=self.expense();expense.refresh_from_db();category=expense.classification.category
        PurchaseTaxPolicy.objects.create(company=self.company,category=category,treatment='cost')
        self.assertEqual(self.result()['creditable'],'0.00')
        BankMovementClassification.objects.filter(movement=expense).update(reviewed=False)
        response=self.client.post(f'/api/finance/movements/{expense.pk}/assign/',{'expected_revision':expense.revision,'tax_credit_override':'9.00'},format='json')
        self.assertEqual(response.status_code,200,response.data);self.assertEqual(self.result()['creditable'],'9.00');self.assertEqual(self.result()['borne'],'9.00')
        expense.refresh_from_db()
        response=self.client.post(f'/api/finance/movements/{expense.pk}/assign/',{'expected_revision':expense.revision,'tax_credit_override':'19.00'},format='json')
        self.assertEqual(response.status_code,400)

    def test_adjustment_idempotency_void_and_explicit_writeoff_cost(self):
        self.setup.opening_credit=100;self.setup.save()
        key=str(uuid.uuid4());body={'period':'2026-09','kind':'write_off','amount':'10.00','note':'Confirmed management write-off','request_key':key}
        response=self.post('adjustment',body);self.assertEqual(response.status_code,201,response.data)
        self.assertEqual(self.post('adjustment',body).status_code,200)
        self.assertEqual(self.post('adjustment',{**body,'amount':'11.00'}).status_code,409)
        r=self.result();self.assertEqual(r['closing'],'90.00');self.assertEqual(r['tax_writeoff'],'10.00');self.assertEqual(r['final'],'-10.00')
        obj=TaxAdjustment.objects.get();void=self.post('void',{'type':'adjustment','id':obj.pk,'expected_revision':1,'note':'Reverse the test write-off'})
        self.assertEqual(void.status_code,200,void.data);self.assertEqual(self.result()['closing'],'100.00');self.assertEqual(self.result()['final'],'0.00')
        self.assertEqual(self.post('void',{'type':'adjustment','id':obj.pk,'expected_revision':1,'note':'Stale'}).status_code,409)
        self.assertGreaterEqual(ConfigurationChange.objects.filter(target_type='taxadjustment').count(),2)

    def test_writeoff_above_known_credit_does_not_create_phantom_tax_debt(self):
        body={'period':'2026-09','kind':'write_off','amount':'10.00','note':'Test invalid credit write-off','request_key':str(uuid.uuid4())}
        self.assertEqual(self.post('adjustment',body).status_code,201)
        r=self.result();self.assertIsNone(r['payable']);self.assertIsNone(r['closing']);self.assertIsNone(r['final'])
        self.assertEqual(r['issues']['tax_writeoff_exceeds_credit'],1)

    def test_credit_decrease_can_increase_payable_without_becoming_profit_cost(self):
        self.setup.opening_credit=100;self.setup.save()
        response=self.post('adjustment',{'period':'2026-09','kind':'credit_decrease','amount':'110','note':'Correct prior eligible-credit assumption','request_key':str(uuid.uuid4())})
        self.assertEqual(response.status_code,201,response.data)
        r=self.result();self.assertEqual(r['payable'],'10.00');self.assertEqual(r['final'],'0.00')

    def test_refund_consumes_credit_and_must_not_exceed_available_credit(self):
        self.setup.opening_credit=100;self.setup.save()
        movement=self.actual(value='40',kind='refund');BankMovementClassification.objects.filter(movement=movement).update(reviewed=False)
        response=self.settlement(movement,kind='refund');self.assertEqual(response.status_code,201,response.data)
        r=self.result();self.assertEqual(r['closing'],'60.00');self.assertEqual(r['final'],'0.00')
        self.setup.opening_credit=10;self.setup.save()
        r=self.result();self.assertIsNone(r['closing']);self.assertEqual(r['issues']['tax_refund_exceeds_credit'],1)

    def test_settlement_review_lock_source_guards_scope_and_void(self):
        movement=self.expense(total='100',mode='no_tax')
        self.assertEqual(self.settlement(movement).status_code,400)
        BankMovementClassification.objects.filter(movement=movement).update(reviewed=False)
        self.profile.can_edit_finance=False;self.profile.save();self.assertEqual(self.settlement(movement).status_code,403)
        self.profile.can_edit_finance=True;self.profile.save()
        linked=self.settlement(movement);self.assertEqual(linked.status_code,201,linked.data)
        movement.refresh_from_db()
        self.assertEqual(self.client.post(f'/api/finance/movements/{movement.pk}/assign/',{'expected_revision':movement.revision,'movement_kind':'internal_transfer'},format='json').status_code,400)
        reviewed=self.client.post(f'/api/finance/movements/{movement.pk}/assign/',{'expected_revision':movement.revision,'reviewed':True},format='json');self.assertEqual(reviewed.status_code,200,reviewed.data)
        self.assertEqual(self.post('void',{'type':'settlement','id':linked.data['id'],'expected_revision':1,'note':'Must reopen'}).status_code,400)
        movement.refresh_from_db();self.client.post(f'/api/finance/movements/{movement.pk}/reopen/',{'expected_revision':movement.revision},format='json')
        self.profile.can_reopen_finance=False;self.profile.save();self.assertEqual(self.post('void',{'type':'settlement','id':linked.data['id'],'expected_revision':1,'note':'No authority'}).status_code,403)
        self.profile.can_reopen_finance=True;self.profile.save()
        void=self.post('void',{'type':'settlement','id':linked.data['id'],'expected_revision':1,'note':'Unlink test'});self.assertEqual(void.status_code,200,void.data)
        self.assertFalse(TaxSettlement.objects.get().active)

    def test_allocation_bounds_wrong_direction_and_stale_source_are_rejected_or_pending(self):
        movement=self.editable_expense(total='100')
        self.assertEqual(self.settlement(movement,allocations=[{'month':'2026-09','amount':'99'}]).status_code,400)
        self.assertEqual(self.settlement(movement,kind='refund').status_code,400)
        linked=self.settlement(movement,allocations=[{'month':'2026-09','amount':'40'},{'month':'2026-10','amount':'60'}]);self.assertEqual(linked.status_code,201,linked.data)
        movement.source['amount']='-110.00';movement.save()
        r=self.result();self.assertIsNone(r['closing']);self.assertEqual(r['issues']['tax_settlement_changed'],1)

    def test_setup_permission_staleness_history_and_unknown_fields(self):
        url=f'/api/finance/tax-ledger/?company={self.company.pk}'
        prior=ConfigurationChange.objects.count();self.assertEqual(self.client.get(url).status_code,200);self.assertEqual(prior,ConfigurationChange.objects.count())
        body={'expected_revision':1,'default_expense_rate':'21','start_month':None,'opening_credit':None,'notes':'Unconfirmed opening'}
        self.profile.can_manage_finance_settings=False;self.profile.save();self.assertEqual(self.post('setup',body).status_code,403)
        self.profile.can_manage_finance_settings=True;self.profile.save()
        response=self.post('setup',body);self.assertEqual(response.status_code,200,response.data);self.assertIsNone(response.data['opening_credit'])
        self.assertEqual(self.post('setup',body).status_code,409)
        self.assertEqual(self.post('setup',{**body,'expected_revision':2,'opening_credit':'10'}).status_code,400)
        events=self.client.get(f'/api/finance/tax-ledger/events/?company={self.company.pk}')
        self.assertEqual(events.status_code,200,events.data);self.assertTrue(events.data['history'])
        self.profile.allowed_studios.add(self.studio)
        self.assertEqual(self.client.get(url).status_code,404)

    def test_note_only_setup_save_does_not_report_phantom_rate_or_month_changes(self):
        response=self.post('setup',{'expected_revision':1,'default_expense_rate':'18','start_month':'2026-09','opening_credit':'0.00','notes':'Only updating the management note'})
        self.assertEqual(response.status_code,200,response.data)
        events=self.client.get(f'/api/finance/tax-ledger/events/?company={self.company.pk}')
        self.assertEqual([c['field'] for c in events.data['history'][0]['changes']],['notes'])

    def test_policy_overlap_is_scoped_to_category_and_dated_unknown_overrides_company(self):
        expense=self.expense();expense.refresh_from_db();category=expense.classification.category
        url='/api/finance/purchase-tax-policies/'
        body={'company':self.company.pk,'category':category.pk,'treatment':'unknown','valid_from':None,'valid_until':None,'active':True,'notes':'Pending confirmation'}
        r=self.client.post(url,body,format='json');self.assertEqual(r.status_code,201,r.data)
        self.assertIsNone(self.result()['creditable'])
        self.assertEqual(self.client.post(url,{**body,'treatment':'cost'},format='json').status_code,400)
        self.assertEqual(PurchaseTaxPolicy.objects.count(),2)


@override_settings(FINANCE_ENABLED=True)
class NewExpenseDefaultsTests(APITestCase):
    from . import test_money_ledger as money
    setUp=money.MoneyLedgerTests.setUp
    payload=money.MoneyLedgerTests.payload
    create=money.MoneyLedgerTests.create

    def test_new_manual_expenses_use_defaults_without_backfilling_existing_or_overwriting_explicit_unknown(self):
        from .models import BankMovement
        old=BankMovement.objects.create(account=self.cash,provider='manual',fingerprint='x'*64,source={'direction':'debit','amount':'-118.00','currency':'DOP','bank_date':'2026-09-01'})
        BankMovementClassification.objects.create(movement=old,movement_kind='expense')
        new,_=self.create(direction='debit',amount='118.00')
        self.assertEqual(new.classification.tax_rate,Decimal('18'));self.assertEqual(new.classification.tax_origin,'company_default')
        old.refresh_from_db();self.assertEqual(old.classification.tax_mode,'unknown')
        unknown,_=self.create(direction='debit',tax_mode='unknown')
        self.assertEqual(unknown.classification.tax_mode,'unknown')
        TaxSetup.objects.create(company=self.company,default_expense_rate=21)
        custom,_=self.create(direction='debit',amount='121.00')
        self.assertEqual(custom.classification.tax_rate,Decimal('21'))
        new.refresh_from_db();self.assertEqual(new.classification.tax_rate,Decimal('18'))

    def test_spain_default_and_default_disable_are_explicit(self):
        from .tax_ledger import default_rate
        self.assertEqual(default_rate(self.spain),Decimal('21'))
        TaxSetup.objects.create(company=self.spain,default_expense_rate=None)
        self.assertIsNone(default_rate(self.spain))

    def test_stale_default_is_rejected_but_idempotent_retry_survives_setting_change(self):
        body=self.payload(direction='debit',amount='118.00',expected_expense_tax_default_rate='18')
        response=self.client.post('/api/finance/movements/',body,format='json')
        self.assertEqual(response.status_code,201,response.data)
        TaxSetup.objects.create(company=self.company,default_expense_rate=21)
        repeat=self.client.post('/api/finance/movements/',body,format='json')
        self.assertEqual(repeat.status_code,200,repeat.data);self.assertTrue(repeat.data['reused'])
        stale=self.client.post('/api/finance/movements/',{**body,'request_key':str(uuid.uuid4())},format='json')
        self.assertEqual(stale.status_code,409,stale.data)

    def test_review_explicitly_confirms_the_default_without_changing_the_total(self):
        obj,_=self.create(direction='debit',amount='118.00',category=self.category.pk,subcategory=self.sub.pk,reviewed=True)
        self.assertEqual(obj.classification.tax_origin,'default_reviewed')
        self.assertEqual(obj.source['amount'],'-118.00')
