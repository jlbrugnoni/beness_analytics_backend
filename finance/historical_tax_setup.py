"""Opt-in one-time management defaults. Imported money and operational review stay intact."""
from decimal import Decimal
from django.conf import settings
from django.core import signing
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from .permissions import FinancePermission
from .access import can_use_finance, can_view_full_account, configuration_sites
from .models import (Company, Account, BankMovement, BankMovementClassification, BankEvent,
                     TaxSetup, TaxProfile, PurchaseTaxPolicy, TaxSettlement)
from .bank_classification import effective_kind
from .bank_posting import fingerprint, movement_data
from .configuration import ConfigurationConflict
from .expense_tax import inputs
from .results import decimal
from .tax_views import audit, audit_state

SALT='finance.historical-tax-defaults.v1'
CAPABILITIES=('can_import_finance_migration','can_manage_finance_settings','can_edit_finance',
              'can_reopen_finance','can_view_finance_bank_accounts','can_view_sensitive_finance')


def available(user):
    return bool(getattr(settings,'FINANCE_HISTORICAL_TAX_SETUP_ENABLED',False) and
                all(can_use_finance(user,cap) for cap in CAPABILITIES))


def target(user,company_id):
    if not available(user):raise NotFound()
    company=get_object_or_404(Company.objects.select_related('site').filter(site__in=configuration_sites(user)),pk=company_id,active=True)
    if (company.site.country_code,company.default_currency) not in (('DO','DOP'),('ES','EUR')):
        raise serializers.ValidationError('Use an active Dominican or Spanish company.')
    accounts=list(company.accounts.select_related('company').prefetch_related('studios'))
    if any(not can_view_full_account(user,a) for a in accounts):raise PermissionDenied('All company accounts must be visible.')
    return company,accounts


def inspect(company,user):
    rate=Decimal('18') if company.site.country_code=='DO' else Decimal('21')
    setup=TaxSetup.objects.filter(company=company).first()
    settlements=set(TaxSettlement.objects.filter(company=company,active=True).values_list('movement_id',flat=True))
    movements=list(BankMovement.objects.filter(account__company=company,active=True).select_related('classification','account').order_by('pk'))
    candidates=[];preserved=skipped=reviewed=reconciled=0;gross=Decimal(0);state=[]
    for obj in movements:
        c=getattr(obj,'classification',None)
        state.append((obj.pk,obj.revision,obj.source,obj.reconciled,inputs(c) if c else None))
        if obj.source.get('direction')!='debit' or effective_kind('debit',c.movement_kind if c else None)!='expense' or obj.pk in settlements:continue
        if c and c.tax_mode!='unknown':preserved+=1;continue
        value=decimal(obj.source.get('amount'))
        if value is None or obj.source.get('currency')!=company.default_currency:skipped+=1;continue
        candidates.append(obj);gross+=abs(value)
        reviewed+=bool(c and c.reviewed);reconciled+=obj.reconciled
    profiles=list(TaxProfile.objects.filter(company=company,active=True).order_by('pk'))
    policies=list(PurchaseTaxPolicy.objects.filter(company=company,active=True).order_by('pk'))
    state={'movements':state,'sales_policies':[audit_state(p) for p in profiles],
        'purchase_policies':[audit_state(p) for p in policies],'settlements':sorted(settlements),
        'setup':audit_state(setup) if setup else None,'company_revision':company.revision,'actor':user.pk}
    plan_key=fingerprint(state)
    summary={'company':company.pk,'company_name':company.name,'country':company.site.country_code,'currency':company.default_currency,
        'completed':bool(setup and setup.historical_defaults_applied_at),
        'applied_at':setup.historical_defaults_applied_at if setup else None,
        'expense_rate':str(rate),'sales_rate':'0' if company.site.country_code=='DO' else '21',
        'purchase_tax_treatment':'cost' if company.site.country_code=='DO' else 'offset',
        'expenses_to_update':len(candidates),'expense_total_to_update':f'{gross:.2f}',
        'reviewed_expenses_included':reviewed,'reconciled_expenses_included':reconciled,
        'explicit_expenses_preserved':preserved,'invalid_expenses_skipped':skipped,
        'sales_policies_to_replace':len(profiles),
        'company_purchase_policies_to_replace':sum(p.category_id is None for p in policies),
        'category_purchase_policies_preserved':sum(p.category_id is not None for p in policies)}
    return summary,plan_key,candidates,profiles,policies


class HistoricalTaxSetupViewSet(viewsets.GenericViewSet):
    permission_classes=[IsAuthenticated,FinancePermission]
    http_method_names=['get','post','head','options']

    def finalize_response(self,request,response,*args,**kwargs):
        response=super().finalize_response(request,response,*args,**kwargs);response['Cache-Control']='private, no-store';return response

    def list(self,request):
        if not available(request.user):return Response({'enabled':False})
        return Response({'enabled':True})

    @action(detail=False,methods=['post'])
    def preview(self,request):
        class Input(serializers.Serializer):company=serializers.IntegerField(min_value=1)
        data=Input(data=request.data)
        if set(request.data)-set(data.fields):raise serializers.ValidationError('Unsupported setup fields.')
        data.is_valid(raise_exception=True)
        company,_=target(request.user,data.validated_data['company'])
        summary,key,*_=inspect(company,request.user)
        return Response({**summary,'token':signing.dumps({'company':company.pk,'actor':request.user.pk,'key':key},salt=SALT)})

    @action(detail=False,methods=['post'])
    def apply(self,request):
        class Input(serializers.Serializer):
            company=serializers.IntegerField(min_value=1)
            token=serializers.CharField(max_length=2000)
        data=Input(data=request.data)
        if set(request.data)-set(data.fields):raise serializers.ValidationError('Unsupported setup fields.')
        data.is_valid(raise_exception=True);v=data.validated_data
        company,accounts=target(request.user,v['company'])
        try:plan=signing.loads(v['token'],salt=SALT,max_age=3600)
        except signing.BadSignature:raise serializers.ValidationError('Preview expired or invalid. Generate a new preview.')
        if plan.get('company')!=company.pk or plan.get('actor')!=request.user.pk:raise serializers.ValidationError('Preview belongs to a different company or user.')
        with transaction.atomic():
            company=Company.objects.select_for_update().select_related('site').get(pk=company.pk)
            # All normal financial writers take the company lock first.
            target(request.user,company.pk)
            list(Account.objects.select_for_update().filter(company=company).order_by('pk'))
            setup=TaxSetup.objects.filter(company=company).first()
            if setup and setup.historical_defaults_applied_at:
                if setup.historical_defaults_plan==plan['key']:return Response({'completed':True,'reused':True,'company':company.pk})
                raise ConfigurationConflict('Historical tax defaults were already applied to this company.')
            summary,key,candidates,profiles,policies=inspect(company,request.user)
            if key!=plan['key']:raise ConfigurationConflict('Records or settings changed. Generate a new preview.')
            now=timezone.now();changes=[];new=[];events=[];changed_accounts=set();objects=[]
            for obj in candidates:
                before=movement_data(obj);c=getattr(obj,'classification',None)
                if c is None:c=BankMovementClassification(movement=obj);obj.classification=c;new.append(c)
                else:changes.append(c)
                c.tax_mode='rate';c.tax_rate=Decimal(summary['expense_rate']);c.tax_manual_amount=None;c.tax_origin='historical_default'
                obj.revision+=1;obj.updated_at=now;objects.append(obj);changed_accounts.add(obj.account_id)
                events.append(BankEvent(actor=request.user,action='tax_initialize',movement=obj,before=before,
                    after=movement_data(obj),note='Owner-approved historical management tax default; source and operational review preserved.'))
            if new:BankMovementClassification.objects.bulk_create(new,batch_size=200)
            if changes:BankMovementClassification.objects.bulk_update(changes,['tax_mode','tax_rate','tax_manual_amount','tax_origin'],batch_size=200)
            if objects:BankMovement.objects.bulk_update(objects,['revision','updated_at'],batch_size=200)
            if events:BankEvent.objects.bulk_create(events,batch_size=200)
            from django.db.models import F
            Account.objects.filter(pk__in=changed_accounts).update(ledger_revision=F('ledger_revision')+1)
            for obj in profiles+[p for p in policies if p.category_id is None]:
                old=audit_state(obj);obj.active=False;obj.revision+=1;obj.save();audit(request.user,obj,old)
            sales=TaxProfile.objects.create(company=company,treatment='no_tax' if summary['sales_rate']=='0' else 'inclusive',rate=None if summary['sales_rate']=='0' else Decimal('21'),
                notes='Owner-approved management sales-tax assumption, all periods; original imported sales unchanged.')
            audit(request.user,sales)
            purchase=PurchaseTaxPolicy.objects.create(company=company,treatment=summary['purchase_tax_treatment'],notes='Owner-approved management purchase-tax default, all periods; explicit category rules preserved.')
            audit(request.user,purchase)
            before=audit_state(setup) if setup else {}
            if setup is None:setup=TaxSetup(company=company)
            else:setup.revision+=1
            setup.default_expense_rate=Decimal(summary['expense_rate']);setup.use_sales_tax_profile=True
            setup.historical_defaults_applied_at=now;setup.historical_defaults_plan=key;setup.save()
            audit(request.user,setup,before,extra={'historical_tax_setup':summary,'expense_records_updated':len(candidates)})
            return Response({'completed':True,'reused':False,'company':company.pk,'expenses_updated':len(candidates),
                'explicit_expenses_preserved':summary['explicit_expenses_preserved'],'applied_at':now})
