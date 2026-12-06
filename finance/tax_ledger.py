"""Monthly management tax comparison and confirmed credit carry-forward."""
from collections import defaultdict
from datetime import date
from decimal import Decimal
from .models import TaxSetup, PurchaseTaxPolicy, TaxSettlement, TaxAdjustment, BankMovement
from .expense_tax import breakdown
from .closures import money
from .results import shift, decimal


def default_rate(company):
    setup=TaxSetup.objects.filter(company=company).first()
    return setup.default_expense_rate if setup else {'ES':Decimal('21'),'DO':Decimal('18')}.get(company.site.country_code)


def default_inputs(company):
    rate=default_rate(company)
    return {'tax_mode':'rate','tax_rate':rate,'tax_manual_amount':None,'tax_origin':'company_default'} if rate else {}


def credit(source, c, company, policies, categories):
    result=breakdown(source,c)
    if result['status']!='complete':return None,None
    paid=Decimal(result['tax'])
    override=c.get('tax_credit_override')
    if override is not None:
        value=decimal(override)
        return (value,paid-value) if value is not None and 0<=value<=paid else (None,None)
    if paid==0:return Decimal(0),Decimal(0)
    day=date.fromisoformat(c['expense_period']) if c.get('expense_period') else None
    if not day:return None,None
    parent=categories.get(c.get('category'));child=categories.get(c.get('subcategory'))
    for category_id in dict.fromkeys([c.pk for c in (child,parent) if c]+[None]):
        matches=[p for p in policies if p.category_id==category_id and (not p.valid_from or p.valid_from<=day) and (not p.valid_until or day<=p.valid_until)]
        if not matches:continue
        if len(matches)!=1:return None,None
        return (paid,Decimal(0)) if matches[0].treatment=='offset' else (Decimal(0),paid) if matches[0].treatment=='cost' else (None,None)
    return None,None


def apply(company, report):
    from .results import build_activity
    setup=TaxSetup.objects.filter(company=company).first()
    target=report['months'][0]['month'];earliest=report['months'][-1]['month']
    confirmed=bool(setup and setup.start_month and setup.opening_credit is not None)
    start=setup.start_month.isoformat()[:7] if confirmed else earliest
    start=min(start,earliest)
    y,m=map(int,target.split('-'));sy,sm=map(int,start.split('-'));count=(y-sy)*12+m-sm+1
    if count>600:
        from rest_framework.exceptions import ValidationError
        raise ValidationError('Choose a tax opening month within 600 months of the selected period.')
    history=build_activity(company,target,count) if count>len(report['months']) else report
    changes=defaultdict(list)
    for item in TaxAdjustment.objects.filter(company=company,active=True,period__gte=start+'-01',period__lt=shift(target,1)+'-01'):
        changes[item.period.isoformat()[:7]].append(item)
    settled=defaultdict(lambda:{'payment':Decimal(0),'refund':Decimal(0),'invalid':False})
    for item in TaxSettlement.objects.filter(company=company,active=True).select_related('movement'):
        movement=item.movement
        valid=movement.active and movement.source==item.source_snapshot
        for allocation in item.allocations:
            p=allocation['month'];settled[p][item.kind]+=Decimal(allocation['amount']);settled[p]['invalid']|=not valid
    carry=None;by_month={};blocking=None
    for d in reversed(history['months']):
        p=d['month'];issues=d['issues'];paid=decimal(d['paid']);collected=decimal(d['collected']);eligible=decimal(d['creditable']);borne=decimal(d['borne'])
        adjustment=sum((a.amount*(1 if a.kind=='credit_increase' else -1) for a in changes[p]),Decimal(0))
        writeoff=sum((a.amount for a in changes[p] if a.kind=='write_off'),Decimal(0))
        if confirmed and p==setup.start_month.isoformat()[:7]:carry=setup.opening_credit;blocking=None
        opening=carry if confirmed and p>=setup.start_month.isoformat()[:7] else None
        valid=opening is not None and eligible is not None and collected is not None and not settled[p]['invalid']
        if any(issues.get(k) for k in ('pending_bank_import','pending_sales_import','pending_payment_import','sales_source_invalid','movement_source_invalid','invoice_without_payments','cancellation_review','customer_refund_link_pending','reimbursement_link_pending')):valid=False
        used=payable=closing=None
        invalid_writeoff=False
        if valid and writeoff>max(opening+eligible+adjustment+writeoff,Decimal(0)):
            issues['tax_writeoff_exceeds_credit']=1;invalid_writeoff=True;valid=False
        if valid:
            available=opening+eligible+adjustment
            used=min(max(available,Decimal(0)),collected)
            payable=max(collected-available,Decimal(0))
            closing=max(available-collected,Decimal(0))-settled[p]['refund']
            if closing<0:
                issues['tax_refund_exceeds_credit']=1;closing=None
        carry=closing
        if confirmed and p>=setup.start_month.isoformat()[:7] and closing is None and blocking is None:blocking=p
        if settled[p]['invalid']:issues['tax_settlement_changed']=1
        outstanding=max(payable-settled[p]['payment'],Decimal(0)) if payable is not None else None
        overpayment=max(settled[p]['payment']-payable,Decimal(0)) if payable is not None else None
        if overpayment:issues['tax_payment_exceeds_balance']=1
        if opening is None:
            reason='tax_prior_period_pending' if confirmed and p>setup.start_month.isoformat()[:7] else 'tax_before_opening_month' if confirmed else 'tax_opening_unconfirmed'
            issues[reason]=1
        after=decimal(d['activity'])-borne-writeoff if d['activity'] is not None and borne is not None and not invalid_writeoff else None
        final=after+decimal(d['extraIn'])-decimal(d['extraOut']) if after is not None and d['extraOut'] is not None else None
        d.update(tax_blocking_month=blocking,opening=money(opening),used=money(used),payable=money(payable),closing=money(closing),
                 tax_adjustment=money(adjustment),tax_writeoff=money(writeoff),tax_paid_to_date=money(settled[p]['payment']),
                 tax_refunded_to_date=money(settled[p]['refund']),tax_outstanding=money(outstanding),tax_overpayment=money(overpayment),
                 management_tax_difference=money(paid-collected) if paid is not None and collected is not None else None,
                 after_tax=money(after),final=money(final),provisional=bool(d['provisional'] or issues or closing is None))
        by_month[p]=d
    report['months']=[by_month[d['month']] for d in report['months']]
    report['tax_balance_status']='management_estimate';report['settlement_basis']='linked_posted_movements_to_date'
    return report
