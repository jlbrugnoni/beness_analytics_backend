"""Read-only company management results. No snapshot rebuilds or source writes.

Unknown is distinct from zero. Revenue is paid sales evidence; actual bank/cash
collections remain the independent closure side and are never added again here.
"""
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from django.db.models import Q
from .models import (BankMovement, FinancialReceipt, FinancialSale, Category,
                     FeePolicy, TaxProfile, BankDecision, PaymentDecision, SalesDecision, TaxSetup)
from .bank_classification import snapshot, effective_kind
from .expense_tax import breakdown
from .closures import estimate, money

ZERO = Decimal(0)
CENT = Decimal('.01')


def decimal(value):
    try:
        result = Decimal(str(value))
        return result if result.is_finite() else None
    except (InvalidOperation, TypeError, ValueError):
        return None


def shift(month, offset):
    year, number = map(int, month.split('-'))
    index = year * 12 + number - 1 + offset
    return f'{index // 12:04d}-{index % 12 + 1:02d}'


def sales_tax(gross, day, policies):
    matching = [p for p in policies if (not p.valid_from or p.valid_from <= day) and
                (not p.valid_until or day <= p.valid_until)]
    if len(matching) != 1:
        return None
    policy = matching[0]
    if policy.treatment in ('no_tax', 'exempt'):
        return ZERO
    if policy.treatment == 'inclusive' and policy.rate is not None and 0 <= policy.rate <= 100:
        return gross - (gross / (1 + policy.rate / 100)).quantize(CENT, rounding=ROUND_HALF_UP)
    return None


def sales_rows(company, first, last, tax_policies, provisional=False):
    """Internal rows contain no customer descriptions; never returned as raw data."""
    if company.site.country_code == 'ES':
        from . import mindbody
        from .models import MindbodySaleAssignment
        from .mapping import source_rules
        from core_data.models import Studio
        from .models import TaxSetup
        management_profile=provisional or TaxSetup.objects.filter(company=company,use_sales_tax_profile=True).exists()
        groups=mindbody.source_groups(company)
        assignments={a.code:a for a in MindbodySaleAssignment.objects.filter(company=company,code__in=groups)}
        rules=source_rules(company);names=dict(Studio.objects.filter(site_id=company.site_id).values_list('pk','name'))
        for code, group in groups.items():
            sale=mindbody.serialize(company,code,group,assignments.get(code),rules,names)
            source = sale['source']; day = source.get('date')
            if not day or not first <= day <= last:
                continue
            gross = decimal(source.get('paid_total'))
            problems = []
            structural = {'invalid_source_rows', 'invalid_source_amount', 'source_date_conflict',
                          'source_customer_conflict', 'item_payment_mismatch', 'refund_requires_review'}
            if structural.intersection(sale['missing_fields']) or gross is None or gross < 0:
                yield {'day': day, 'studio': sale['studio'], 'issues': ['sales_source_invalid'], 'excluded': True}
                continue
            # The adapter deduplicates complete split-method item slices. Tax must
            # be explicitly present and valid on the underlying normalized rows.
            # build_source retains the explicit item tax for valid imports; invalid
            # imports are excluded above, including a missing normalized tax field.
            taxes = [decimal(item.get('tax')) for item in sale['items']]
            explicit=all(decimal(r['normalized_payload'].get('_tax')) is not None for r in group['rows'])
            tax = sum(taxes, ZERO) if explicit and taxes and all(t is not None and t >= 0 for t in taxes) else None
            if tax is not None and tax > gross:
                tax = None
            if management_profile:
                tax=sales_tax(gross,date.fromisoformat(day),tax_policies)
                if tax is None and provisional:tax=gross-(gross/Decimal('1.21')).quantize(CENT,rounding=ROUND_HALF_UP)
                problems.append('sales_tax_management_default')
            if tax is None: problems.append('sales_tax_missing')
            if not sale['reviewed']: problems.append('sales_review')
            payments=sale['payments']
            parts={i:decimal(p['amount']) for i,p in enumerate(payments)}
            if not parts or any(v is None or v<0 for v in parts.values()) or sum(parts.values(),ZERO)!=gross:
                yield {'day':day,'studio':sale['studio'],'issues':['sales_source_invalid'],'excluded':True}
                continue
            taxes_by_payment=allocate(tax,parts) if tax is not None else {}
            for i,payment in enumerate(payments):
                yield {'day':day,'gross':parts[i],'tax':taxes_by_payment.get(i, ZERO) if tax is not None else None,
                       'issues':problems,'studio':payment['studio'],
                       'payments':[(payment['channel'],parts[i])],'provider':'mindbody'}
        return
    receipts = FinancialReceipt.objects.filter(company=company, active=True,
        source__date__gte=first, source__date__lte=last).select_related('sale')
    for receipt in receipts:
        source = receipt.source; day = source.get('date'); gross = decimal(source.get('amount'))
        problems = []
        if source.get('currency') != company.default_currency or receipt.provider != 'alegra' or gross is None or gross <= 0:
            yield {'day': day, 'studio':receipt.studio_id or (receipt.sale.studio_id if receipt.sale else None), 'issues': ['sales_source_invalid'], 'excluded': True}
            continue
        sale = receipt.sale
        if sale and sale.source.get('status_kind') == 'cancelled':
            # Remove the original paid allocation once. Bank refund is not another
            # revenue reduction. Other cancellation treatments require review.
            yield {'day': day, 'studio':receipt.studio_id or sale.studio_id, 'issues': ['cancellation_review'] if sale.cancellation_treatment != 'refund' else ['refund_fee_review'], 'excluded': True}
            continue
        if not sale or not sale.active or sale.source.get('status_kind') != 'paid' or receipt.link_issue:
            problems.append('payment_link')
        if not receipt.reviewed: problems.append('sales_review')
        tax = sales_tax(gross, date.fromisoformat(day), tax_policies)
        if tax is None: problems.append('sales_tax_missing')
        yield {'day': day, 'gross': gross, 'tax': tax, 'issues': problems,
               'payments': [(receipt.channel, gross)], 'studio': receipt.studio_id or (sale.studio_id if sale else None), 'provider': 'alegra'}


def build_activity(company, month, count=2, studio_id=None, provisional=False):
    periods = [shift(month, -i) for i in range(count)]
    first = periods[-1] + '-01'; last = shift(month, 1) + '-01'
    # All comparisons below use an inclusive final day, without timezone coercion.
    from datetime import timedelta
    end = (date.fromisoformat(last) - timedelta(days=1)).isoformat()
    policies = list(FeePolicy.objects.filter(company=company, active=True))
    tax_policies = list(TaxProfile.objects.filter(company=company, active=True))
    categories = {c.pk: c for c in Category.objects.filter(company=company).select_related('parent')}
    from .models import PurchaseTaxPolicy,TaxSettlement
    from .tax_ledger import credit
    purchase_policies=list(PurchaseTaxPolicy.objects.filter(company=company,active=True))
    setup=TaxSetup.objects.filter(company=company).first()
    default_rate=setup.default_expense_rate if setup and setup.default_expense_rate is not None else Decimal('18' if company.site.country_code=='DO' else '21')
    settlements={s.movement_id:s for s in TaxSettlement.objects.filter(company=company,active=True)}
    buckets = {p: {'issues': Counter(), 'excluded': Counter(), 'source_counts': Counter(),
        'gross': ZERO, 'net': ZERO, 'collected': ZERO, 'sales_tax_unknown': 0,
        'expense_gross': ZERO, 'paid': ZERO, 'eligible':ZERO, 'borne':ZERO, 'eligibility_unknown':0, 'expense_tax_unknown': 0,
        'costs': ZERO, 'direct_pending': 0, 'administration_pending': 0, 'operating_pending': 0, 'extra_out': ZERO, 'extra_in': ZERO, 'groups': {},
        'fee_cells': defaultdict(lambda: ZERO), 'fees_unknown': False} for p in periods}
    source_rows = list(sales_rows(company, first, end, tax_policies, provisional=provisional))
    allocation = allocation_context(company, periods, source_rows, provisional=provisional)
    scoped_fees = studio_fees(source_rows, policies, studio_id) if studio_id else {}
    scoped_known_fees = studio_fees(source_rows, policies, studio_id,known_only=True) if studio_id and provisional else {}
    from core_data.models import Studio
    valid_studios = set(Studio.objects.filter(site_id=company.site_id).values_list('pk', flat=True))
    if studio_id:
        for row in source_rows:
            if row.get('studio') not in valid_studios and (not row.get('excluded') or 'sales_source_invalid' in row['issues']):
                bucket=buckets.get((row.get('day') or '')[:7])
                if bucket is not None:bucket['issues']['sales_studio_missing']=1;bucket['fees_unknown']=True
    for row in source_rows:
        if studio_id and row.get('studio') != studio_id:
            continue
        b = buckets.get((row.get('day') or '')[:7])
        if b is None: continue
        b['issues'].update(row['issues'])
        if row.get('excluded'):
            b['excluded']['sales_source'] += 1
            continue
        b['source_counts'][row['provider'] + '_payments' if row['provider']=='alegra' else 'mindbody_sales'] += 1
        b['gross'] += row['gross']
        if row['tax'] is None and provisional:
            row={**row,'tax':ZERO if company.site.country_code=='DO' else row['gross']-(row['gross']/Decimal('1.21')).quantize(CENT,rounding=ROUND_HALF_UP)}
            b['issues']['management_sales_tax_estimated']+=1
        if row['tax'] is None: b['sales_tax_unknown'] += 1
        else:
            b['net'] += row['gross'] - row['tax']; b['collected'] += row['tax']
        for channel, amount in row['payments']:
            if amount is None or amount < 0:
                b['issues']['sales_source_invalid'] += 1; b['fees_unknown'] = True
            else: b['fee_cells'][(row['day'], channel)] += amount
    # Missing invoices/payments are coverage warnings, never manufactured revenue.
    linked = FinancialReceipt.objects.filter(company=company, active=True).values('sale_id')
    for sale in FinancialSale.objects.filter(company=company, active=True, source__status_kind='paid',
            source__date__gte=first, source__date__lte=end).exclude(pk__in=linked.exclude(sale_id=None)):
        if company.site.country_code == 'DO' and (not studio_id or sale.studio_id == studio_id): buckets[sale.source['date'][:7]]['issues']['invoice_without_payments'] += 1
    movements = BankMovement.objects.filter(account__company=company, active=True).filter(
        Q(classification__expense_period__gte=first, classification__expense_period__lt=last) |
        Q(classification__expense_period__isnull=True, source__bank_date__gte=first, source__bank_date__lte=end) |
        Q(source__direction='credit', classification__operation_date__gte=first, classification__operation_date__lt=last)
    ).select_related('classification')
    for obj in movements:
        source = obj.source; direction = source.get('direction'); c = snapshot(obj)
        kind = effective_kind(direction, c.get('movement_kind'))
        day = (c.get('expense_period') if direction=='debit' else c.get('operation_date')) or source.get('bank_date')
        b = buckets.get((day or '')[:7])
        if b is None: continue
        category = categories.get(c.get('category')); leaf = categories.get(c.get('subcategory')) or category
        shared = direction == 'debit' and kind == 'expense' and is_shared(c, leaf)
        if studio_id:
            if shared:
                if allocation[(day or '')[:7]] is None:
                    b['issues']['administration_allocation_pending'] = 1
                    b['administration_pending'] += 1
                    b['operating_pending'] += 1
                    b['expense_tax_unknown'] += 1
                    group,item=category_bucket(b,category,leaf)
                    group['pending']+=1;item['pending']+=1
                    group['recorded_pending']=True;item['recorded_pending']=True
                    continue
                if not allocation[(day or '')[:7]].get(studio_id):continue
            elif c.get('studio') != studio_id:
                if not c.get('studio') and direction == 'debit' and kind == 'expense':
                    b['issues']['expense_studio_missing'] = 1
                    b['direct_pending'] += 1
                    b['operating_pending'] += 1
                if not c.get('studio') and direction == 'credit' and kind in ('extraordinary','refund'):
                    b['issues']['extraordinary_studio_missing'] = 1
                continue
        portion = lambda amount: allocate(amount, allocation[(day or '')[:7]]).get(studio_id, ZERO) if studio_id and shared else amount
        value = decimal(source.get('amount'))
        if value is None or source.get('currency') != company.default_currency:
            b['issues']['movement_source_invalid'] += 1
            b['administration_pending' if shared else 'direct_pending'] += 1
            continue
        value = portion(abs(value))
        if obj.pk in settlements:
            settlement=settlements[obj.pk]
            b['excluded']['tax_settlement']+=1
            if settlement.source_snapshot!=source:b['issues']['movement_source_invalid']+=1
            continue
        if kind == 'internal_transfer': b['excluded']['internal_transfer'] += 1; continue
        if direction == 'credit':
            if kind == 'extraordinary': b['extra_in'] += value
            elif kind == 'refund': b['issues']['reimbursement_link_pending'] += 1
            else: b['excluded']['actual_collection'] += 1
            continue
        if kind == 'refund':
            b['excluded']['customer_refund'] += 1; b['issues']['customer_refund_link_pending'] += 1; continue
        if kind != 'expense': b['issues']['movement_type'] += 1; continue
        if not c.get('expense_period'): b['issues']['expense_period_missing'] += 1
        if not c.get('reviewed'): b['issues']['expense_review'] += 1
        if c.get('tax_origin')=='company_default':b['issues']['tax_default_estimate']+=1
        if c.get('tax_origin')=='historical_default':b['issues']['historical_tax_default']+=1
        tax = breakdown(source, c)
        if provisional and tax['status']!='complete':
            tax=breakdown(source,{**c,'tax_mode':'rate','tax_rate':default_rate,'tax_manual_amount':None})
            b['issues']['management_expense_tax_estimated']+=1
        complete = tax['status']=='complete'
        full_tax=tax.copy()
        if complete and studio_id and shared:
            tax = {**tax, 'tax': money(portion(Decimal(tax['tax']))), 'net': money(portion(Decimal(tax['net'])))}
            value = Decimal(tax['net']) + Decimal(tax['tax'])
        b['source_counts']['expense_movements'] += 1; b['expense_gross'] += value
        if complete:
            b['paid'] += Decimal(tax['tax'])
            credit_values=c
            if provisional:
                credit_values={**c,'expense_period':c.get('expense_period') or day[:7]+'-01','tax_mode':'manual','tax_manual_amount':full_tax['tax']}
            eligible,borne=credit(source,credit_values,company,purchase_policies,categories)
            if provisional and eligible is None:
                full_tax=Decimal(breakdown(source,credit_values)['tax'])
                eligible,borne=(ZERO,full_tax) if company.site.country_code=='DO' else (full_tax,ZERO)
                b['issues']['management_tax_treatment_assumed']+=1
            if eligible is None:b['eligibility_unknown']+=1;b['issues']['tax_eligibility_pending']+=1
            else:
                if studio_id and shared:
                    tax_shares=allocate(eligible+borne,allocation[(day or '')[:7]])
                    eligible=allocate(eligible,tax_shares).get(studio_id,ZERO)
                    borne=Decimal(tax['tax'])-eligible
                b['eligible']+=eligible;b['borne']+=borne
        else: b['expense_tax_unknown'] += 1; b['issues']['expense_tax_missing'] += 1
        category = categories.get(c.get('category')); leaf = categories.get(c.get('subcategory')) or category
        treatment = leaf.effective_treatment if leaf else 'review'
        if treatment == 'extraordinary':
            if complete: b['extra_out'] += Decimal(tax['net'])
            else: b['issues']['extraordinary_tax_missing'] += 1
            continue
        if treatment != 'operating':
            b['issues']['expense_treatment_missing'] += 1
            if provisional:
                treatment='operating'
                b['issues']['management_unclassified_as_operating']+=1
        if not complete or treatment != 'operating': b['operating_pending'] += 1
        if not complete or treatment != 'operating' or not c.get('expense_period'):
            b['administration_pending' if shared else 'direct_pending'] += 1
        if complete and treatment == 'operating':
            b['costs'] += Decimal(tax['net'])
            b.setdefault('administration_costs', ZERO); b.setdefault('direct_costs', ZERO)
            b['administration_costs' if shared else 'direct_costs'] += Decimal(tax['net'])
        group,item=category_bucket(b,category,leaf)
        group['gross'] += value
        item['gross'] += value
        if complete and treatment == 'operating':
            net = Decimal(tax['net']); group['known_net'] += net; item['known_net'] += net
        else: group['pending'] += 1; item['pending'] += 1
    # Unresolved import decisions are coverage warnings at the source period.
    pending = [(BankDecision.objects.filter(posting__batch__account__company=company, posting__status='active', resolution='pending'), 'row__parsed__bank_date', 'pending_bank_import'),
               (PaymentDecision.objects.filter(posting__batch__company=company, posting__status='active', resolution='pending'), 'row__source__date', 'pending_payment_import'),
               (SalesDecision.objects.filter(posting__batch__company=company, posting__status='active', resolution='pending'), 'invoice__source__date', 'pending_sales_import')]
    for qs, field, reason in pending:
        for day in qs.filter(**{field+'__gte':first,field+'__lte':end}).values_list(field,flat=True).iterator(chunk_size=1000):
            bucket=buckets.get(str(day or '')[:7])
            if bucket is not None:bucket['issues'][reason] = 1 if studio_id else bucket['issues'][reason]+1
    output=[]
    for p in periods:
        b=buckets[p]; fees=ZERO
        for (day, channel), gross in b['fee_cells'].items():
            if not channel:
                fee=None
            else: fee,_=estimate(gross,channel,date.fromisoformat(day),policies)
            if fee is None: b['fees_unknown']=True; b['issues']['fee_policy_missing']+=1
            else: fees+=fee
        if studio_id:
            fees = scoped_fees.get(p, ZERO)
            if fees is None:b['fees_unknown'] = True
            if allocation[p] is None:b['issues']['allocation_source_pending'] = 1
        sales = None if b['sales_tax_unknown'] or any(b['issues'][k] for k in ('sales_source_invalid','invoice_without_payments','pending_sales_import','pending_payment_import','cancellation_review','sales_studio_missing')) else b['net']
        costs = None if b['operating_pending'] or any(b['issues'][k] for k in ('expense_period_missing','movement_source_invalid','expense_studio_missing')) else b['costs']
        known_fees=fees
        fees = None if b['fees_unknown'] or b['issues']['refund_fee_review'] else fees
        direct_costs = None if b['direct_pending'] else b.get('direct_costs', ZERO)
        administration_costs = None if b['administration_pending'] else b.get('administration_costs', ZERO)
        before_administration = sales-fees-direct_costs if all(v is not None for v in (sales,fees,direct_costs)) else None
        activity = sales-fees-costs if all(v is not None for v in (sales,fees,costs)) else None
        if any(b['issues'][k] for k in ('sales_source_invalid','invoice_without_payments','pending_payment_import','pending_sales_import','pending_bank_import','cancellation_review','reimbursement_link_pending','customer_refund_link_pending')): activity=None; before_administration=None
        if provisional:
            # These estimates use posted valid evidence only, without inventing missing invoices/imports.
            sales=b['net'];costs=b['costs']
            direct_costs=b.get('direct_costs',ZERO);administration_costs=b.get('administration_costs',ZERO)
            if fees is None:
                fees=scoped_known_fees.get(p,ZERO) if studio_id else known_fees
                fees=fees if fees is not None else ZERO
                b['issues']['management_unestimated_fees_excluded']=1
            before_administration=sales-fees-direct_costs
            activity=sales-fees-costs
            if b['issues']['expense_period_missing']:b['issues']['management_bank_month_used']=b['issues']['expense_period_missing']
            if b['issues']['administration_allocation_pending'] or b['issues']['expense_studio_missing']:
                b['issues']['management_unallocated_expenses_excluded']=1
        paid = None if b['expense_tax_unknown'] else b['paid']
        # Credit eligibility belongs to Step 4. Only a known zero tax cost can be
        # stated now; any actual purchase tax keeps the final result pending.
        borne = b['borne'] if paid is not None and not b['eligibility_unknown'] else None
        creditable = b['eligible'] if paid is not None and not b['eligibility_unknown'] else None
        if provisional:
            paid=b['paid'];borne=b['borne'];creditable=b['eligible']
        after = activity-borne if activity is not None and borne is not None else None
        extra_out = None if b['issues']['extraordinary_tax_missing'] else b['extra_out']
        final = after+b['extra_in']-extra_out if after is not None and extra_out is not None and (provisional or not b['issues']['extraordinary_studio_missing']) else None
        groups=[]
        for group in b['groups'].values():
            items=[]
            for item in group['items'].values():
                items.append({**item,'net':money(item['known_net']) if not item['pending'] else None,'known_net':money(item['known_net']),'gross':None if item.get('recorded_pending') else money(item['gross'])})
            groups.append({**group,'items':items,'net':money(group['known_net']) if not group['pending'] else None,'known_net':money(group['known_net']),'gross':None if group.get('recorded_pending') else money(group['gross'])})
        output.append({'month':p,'sales':money(sales),'sales_gross':money(b['gross']),'sales_known':money(b['net']),
            'collected':money(b['collected']) if not b['sales_tax_unknown'] else None,'fees':money(fees),
            'activity_before_administration':money(before_administration),
            'direct_costs':money(direct_costs),'administration_costs':money(administration_costs),
            'direct_costs_known':money(b.get('direct_costs', ZERO)), 'administration_costs_known':money(b.get('administration_costs', ZERO)),
            'administration_allocation_status':'pending' if allocation[p] is None else 'gross_sales_weighted',
            'costs_gross':None if any(g.get('recorded_pending') for g in b['groups'].values()) or b['issues']['expense_studio_missing'] else money(sum((g['gross'] for g in b['groups'].values()),ZERO)),
            'costs':money(costs),'costs_known':money(b['costs']),'expense_gross':money(b['expense_gross']),
            'paid':money(paid),'paid_known':money(b['paid']),'activity':money(activity),'after_tax':money(after),
            'extraIn':None if not provisional and b['issues']['extraordinary_studio_missing'] else money(b['extra_in']),'extraOut':money(extra_out),'final':money(final),'borne':money(borne),
            'creditable':money(creditable),'opening':None,'used':None,'payable':None,'closing':None,
            'categories':sorted(groups,key=lambda g:(g['name'] or '').casefold()),
            'issues':{k:v for k,v in b['issues'].items() if v},'excluded':dict(b['excluded']),
            'provenance':dict(b['source_counts']),'provisional':bool(provisional or any(b['issues'].values()) or borne is None or (fees is not None and fees > ZERO)),
            'source_coverage_verified':False})
    return {'company':company.pk,'studio':studio_id,'currency':company.default_currency,'sales_source':'mindbody' if company.site.country_code=='ES' else 'alegra',
            'months':output,'fee_basis':'daily_payment_method_estimate','sales_tax_basis':'management_company_policy_or_agreed_rate' if provisional else (('owner_approved_management_profile' if TaxSetup.objects.filter(company=company,use_sales_tax_profile=True).exists() else 'mindbody_report') if company.site.country_code=='ES' else 'dated_tax_profile'),
            'tax_balance_status':'step_4_pending','source_coverage_verified':False}


def _build_strict(company,month,count=2,studio_id=None):
    if studio_id:
        report=build_activity(company,month,count,studio_id=studio_id)
        for d in report['months']:
            d['management_tax_difference']=money(decimal(d['paid'])-decimal(d['collected'])) if d['paid'] is not None and d['collected'] is not None else None
        from .models import TaxAdjustment
        if TaxAdjustment.objects.filter(company=company,active=True,kind='write_off',period__gte=shift(month,1-count)+'-01',period__lt=shift(month,1)+'-01').exists():
            company_report=_build_strict(company,month,count)
            policies=list(TaxProfile.objects.filter(company=company,active=True))
            source_rows=list(sales_rows(company,shift(month,1-count)+'-01',shift(month,1)+'-01',policies))
            weights=allocation_context(company,[d['month'] for d in report['months']],source_rows)
            for d,company_month in zip(report['months'],company_report['months']):
                writeoff=decimal(company_month.get('tax_writeoff')) or ZERO
                if not writeoff:continue
                if weights[d['month']] is None or company_month['issues'].get('tax_writeoff_exceeds_credit'):
                    d['issues']['administration_allocation_pending']=1
                    d['after_tax']=d['final']=None
                    continue
                cost=allocate(writeoff,weights[d['month']]).get(studio_id,ZERO)
                d['tax_writeoff']=money(cost)
                if d['after_tax'] is not None:d['after_tax']=money(decimal(d['after_tax'])-cost)
                if d['final'] is not None:d['final']=money(decimal(d['final'])-cost)
        # Credits and settlements belong to the legal company, never duplicate them per studio.
        report['tax_balance_status']='company_only'
        return report
    from .tax_ledger import apply
    from .models import TaxSetup
    from rest_framework.exceptions import ValidationError
    setup=TaxSetup.objects.filter(company=company).first()
    history_count=count
    if setup and setup.start_month and setup.opening_credit is not None:
        y,m=map(int,month.split('-'));delta=(y-setup.start_month.year)*12+m-setup.start_month.month+1
        history_count=max(count,delta)
    if history_count>600:raise ValidationError('Choose a tax opening month within 600 months of the selected period.')
    report=apply(company,build_activity(company,month,history_count))
    report['months']=report['months'][:count]
    return report


def allocate(total, weights):
    """Largest-remainder cents; stable studio-id tie break conserves company totals."""
    if total is None or weights is None or sum(weights.values(), ZERO) <= 0:
        return {}
    sign = -1 if total < 0 else 1
    cents = int((abs(total) / CENT).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
    denominator = sum(weights.values(), ZERO)
    exact = {key: Decimal(cents)*weight/denominator for key, weight in weights.items()}
    whole = {key: int(value) for key, value in exact.items()}
    remainder = cents-sum(whole.values())
    order = sorted(exact, key=lambda key: (-(exact[key]-whole[key]), key))
    for key in order[:remainder]: whole[key] += 1
    return {key: Decimal(value)*CENT*sign for key,value in whole.items()}


def is_shared(classification, leaf):
    # Explicit Administration assignment wins; category defaults also identify shared costs.
    return bool(classification.get('administration') or (not classification.get('studio') and leaf and leaf.effective_allocation == 'administration'))


def allocation_context(company, periods, rows, provisional=False):
    from core_data.models import Studio
    studio_ids = set(Studio.objects.filter(site_id=company.site_id).values_list('pk',flat=True))
    weights = {period:{key:ZERO for key in studio_ids} for period in periods}
    pending = set()
    for row in rows:
        period = (row.get('day') or '')[:7]
        if period not in weights:continue
        if row.get('excluded'):
            if not provisional and ('sales_source_invalid' in row['issues'] or 'cancellation_review' in row['issues']):pending.add(period)
            continue
        if row.get('studio') not in studio_ids or (not provisional and 'payment_link' in row['issues']):
            pending.add(period);continue
        weights[period][row['studio']] += row['gross']
    first=periods[-1]+'-01';last=shift(periods[0],1)+'-01'
    if not provisional and company.site.country_code=='DO':
        linked=FinancialReceipt.objects.filter(company=company,active=True,sale_id__isnull=False).values('sale_id')
        for day in FinancialSale.objects.filter(company=company,active=True,source__status_kind='paid',source__date__gte=first,source__date__lt=last).exclude(pk__in=linked).values_list('source__date',flat=True):pending.add(day[:7])
    for qs,field in ((PaymentDecision.objects.filter(posting__batch__company=company,posting__status='active',resolution='pending'),'row__source__date'),
                     (SalesDecision.objects.filter(posting__batch__company=company,posting__status='active',resolution='pending'),'invoice__source__date')):
        for day in qs.filter(**{field+'__gte':first,field+'__lt':last}).values_list(field,flat=True):
            if not provisional:pending.add(str(day or '')[:7])
    return {period:None if period in pending or sum(values.values(),ZERO)<=0 else values for period,values in weights.items()}


def studio_fees(rows, policies, studio_id,known_only=False):
    cells=defaultdict(lambda:defaultdict(lambda:ZERO)); totals=defaultdict(lambda:ZERO)
    for row in rows:
        if row.get('excluded'):continue
        for channel,gross in row['payments']:
            if gross is None or gross<0:
                if not known_only and row.get('studio')==studio_id:totals[row['day'][:7]]=None
                continue
            cells[(row['day'],channel)][row.get('studio') or 0]+=gross
    for (day,channel),weights in cells.items():
        if not weights.get(studio_id):continue
        period=day[:7]
        fee,_=estimate(sum(weights.values(),ZERO),channel,date.fromisoformat(day),policies) if channel else (None,None)
        if fee is None:
            if not known_only:totals[period]=None
        elif totals[period] is not None:totals[period]+=allocate(fee,weights).get(studio_id,ZERO)
    return totals


def expense_details(company, month, user, studio_id=None, category_id=None, item_id=None, offset=0, limit=50, provisional=False, section="operating"):
    """Read-only drill-down. Never disclose hidden account/source or salary facts."""
    from .access import can_view_sensitive_detail, can_view_full_account
    from .models import TaxSettlement
    categories={c.pk:c for c in Category.objects.filter(company=company).select_related('parent')}
    rows=list(sales_rows(company,month+'-01',shift(month,1)+'-01',list(TaxProfile.objects.filter(company=company,active=True))))
    weights=allocation_context(company,[month],rows,provisional=provisional)[month] if studio_id else None
    settlements=set(TaxSettlement.objects.filter(company=company,active=True).values_list('movement_id',flat=True))
    inflow=section=='inflow'
    date_filter=(Q(classification__operation_date__gte=month+'-01',classification__operation_date__lt=shift(month,1)+'-01')|Q(classification__operation_date__isnull=True,source__bank_date__gte=month+'-01',source__bank_date__lt=shift(month,1)+'-01')) if inflow else (Q(classification__expense_period__gte=month+'-01',classification__expense_period__lt=shift(month,1)+'-01')|Q(classification__expense_period__isnull=True,source__bank_date__gte=month+'-01',source__bank_date__lt=shift(month,1)+'-01'))
    candidates=BankMovement.objects.filter(account__company=company,active=True,source__direction='credit' if inflow else 'debit').filter(date_filter).select_related('classification','account','account__company','classification__studio','created_from__batch','historical_row__batch').prefetch_related('account__studios').order_by('source__bank_date','pk')
    output=[];restricted=False;pending=False;sensitive=can_view_sensitive_detail(user)
    setup=TaxSetup.objects.filter(company=company).first()
    rate=setup.default_expense_rate if setup and setup.default_expense_rate is not None else Decimal('18' if company.site.country_code=='DO' else '21')
    for obj in candidates:
        c=snapshot(obj);category=categories.get(c.get('category'));leaf=categories.get(c.get('subcategory')) or category
        if obj.pk in settlements:continue
        if inflow:
            if effective_kind('credit',c.get('movement_kind'))!='extraordinary':continue
        else:
            if effective_kind('debit',c.get('movement_kind'))!='expense':continue
            extraordinary=bool(leaf and leaf.effective_treatment=='extraordinary')
            if (section=='outflow')!=extraordinary:continue
        if category_id is not None and (c.get('category') or 0)!=category_id:continue
        if item_id is not None and (c.get('subcategory') or 0)!=item_id:continue
        shared=not inflow and is_shared(c,leaf)
        if studio_id:
            if shared:
                if weights is None:pending=True;continue
                if not weights.get(studio_id):continue
            elif c.get('studio')!=studio_id:continue
        if (leaf and leaf.effective_sensitive and not sensitive) or not can_view_full_account(user,obj.account):
            restricted=True;continue
        tax=breakdown(obj.source,c)
        estimated=provisional and (not c.get('operation_date')) if inflow else provisional and (tax['status']!='complete' or not c.get('expense_period') or not leaf or leaf.effective_treatment not in ('operating','extraordinary') or c.get('tax_origin') in ('historical_default','company_default'))
        if not inflow and provisional and tax['status']!='complete':tax=breakdown(obj.source,{**c,'tax_mode':'rate','tax_rate':rate})
        portion=lambda value:allocate(value,weights).get(studio_id,ZERO) if studio_id and shared else value
        valid_currency=obj.source.get('currency')==company.default_currency
        net=portion(Decimal(tax['net'])) if valid_currency and tax['status']=='complete' and (provisional or leaf and leaf.effective_treatment==('extraordinary' if section=='outflow' else 'operating')) else None
        raw_gross=decimal(obj.source.get('amount')) if valid_currency else None
        gross=(portion(Decimal(tax['net']))+portion(Decimal(tax['tax']))) if valid_currency and tax['status']=='complete' else portion(abs(raw_gross)) if raw_gross is not None else None
        if inflow:net=gross
        period=c.get('operation_date') if inflow else c.get('expense_period')
        output.append({'id':obj.pk,'date':obj.source.get('bank_date'),'period':period,
            'description':c.get('description',''),'bank_concept':obj.source.get('description',''),
            'account':obj.account.name,'origin':'migration' if obj.historical_row_id else 'manual' if obj.manual_key else 'imported',
            'report':obj.created_from.batch.file_name if obj.created_from_id else obj.historical_row.batch.file_name if obj.historical_row_id else None,
            'studio':obj.classification.studio.name if c.get('studio') else None,
            'category':category.name if category else None,'subcategory':leaf.name if leaf and leaf!=category else None,
            'allocation':'administration' if shared else 'direct','gross':money(gross),'net':money(net),
            'reviewed':c.get('reviewed',False),'estimated':bool(estimated),'expense_month_used':str(period or obj.source.get('bank_date') or '')[:7]})
    return {'results':output[offset:offset+limit],'count':len(output),'offset':offset,'limit':limit,
            'restricted_details':restricted,'allocation_pending':pending}


def category_bucket(bucket, category, leaf):
    gid=category.pk if category else None
    group=bucket['groups'].setdefault(gid,{'id':gid,'name':category.name if category else None,
        'sensitive':category.effective_sensitive if category else False,'known_net':ZERO,'gross':ZERO,'pending':0,'items':{}})
    key=leaf.pk if leaf and leaf!=category else None
    item=group['items'].setdefault(key,{'id':key,'name':leaf.name if key else None,'known_net':ZERO,'gross':ZERO,'pending':0})
    return group,item



def build(company,month,count=2,studio_id=None):
    """Preserve strict diagnostics, and expose a usable, explicitly provisional projection."""
    report=_build_strict(company,month,count,studio_id)
    estimated=build_activity(company,month,count,studio_id,provisional=True)
    from .models import TaxAdjustment
    writeoffs=defaultdict(lambda:ZERO)
    for item in TaxAdjustment.objects.filter(company=company,active=True,kind='write_off',period__gte=shift(month,1-count)+'-01',period__lt=shift(month,1)+'-01'):
        writeoffs[item.period.isoformat()[:7]]+=item.amount
    weights={}
    if studio_id and writeoffs:
        policies=list(TaxProfile.objects.filter(company=company,active=True))
        rows=list(sales_rows(company,shift(month,1-count)+'-01',shift(month,1)+'-01',policies,provisional=True))
        weights=allocation_context(company,[d['month'] for d in estimated['months']],rows,provisional=True)
    for strict,d in zip(report['months'],estimated['months']):
        cost=writeoffs[d['month']]
        if studio_id and cost:
            if weights.get(d['month']) is None:
                cost=ZERO;d['issues']['management_unallocated_expenses_excluded']=1
            else:cost=allocate(cost,weights[d['month']]).get(studio_id,ZERO)
        d['tax_writeoff']=money(cost)
        d['management_tax_difference']=money(decimal(d['paid'])-decimal(d['collected']))
        if d['after_tax'] is not None:d['after_tax']=money(decimal(d['after_tax'])-cost)
        if d['final'] is not None:d['final']=money(decimal(d['final'])-cost)
        d['provisional']=True
        d['result_basis']='provisional_management'
        strict['management']=d
    report['display_basis']='provisional_management'
    return report


def management_view(report):
    """The statement, charts and CSV use the same non-mutating projection."""
    return {**report,'months':[{**d,**d.get('management',{})} for d in report['months']],
            'display_basis':'provisional_management'}
