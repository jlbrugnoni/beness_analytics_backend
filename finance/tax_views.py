"""Explicit tax setup and auditable links to existing money movements."""
from decimal import Decimal
from uuid import UUID
from datetime import date
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from .models import (Company,TaxSetup,PurchaseTaxPolicy,TaxSettlement,TaxAdjustment,
                     BankMovement,ConfigurationChange)
from .permissions import FinancePermission
from .access import can_use_finance,configuration_sites
from .configuration import ConfigurationConflict
from .results_views import companies_for
from .policy_views import PolicyViewSet,require_company_settings
from .serializers import ConfigurationSerializer
from . import bank_posting


def month(value):
    try:
        day=date.fromisoformat(value+'-01')
        if not 2<=day.year<=9998:raise ValueError()
        return day
    except (ValueError,TypeError):raise serializers.ValidationError('Use YYYY-MM between years 2 and 9998.')


def field_changed(key,before,after):
    if key in ('default_expense_rate','opening_credit','amount') and before is not None and after is not None:
        return Decimal(str(before))!=Decimal(str(after))
    if key in ('start_month','period') and before and after:return str(before)[:7]!=str(after)[:7]
    return before!=after


def audit_state(obj):
    fields={f.name:getattr(obj,f.attname) for f in obj._meta.concrete_fields if f.name not in ('id','updated_at','created_at')}
    return {k:str(v) if isinstance(v,(Decimal,date,UUID)) else v for k,v in fields.items()}


def audit(user,obj,before=None,extra=None):
    after={**audit_state(obj),**(extra or {})}
    ConfigurationChange.objects.create(actor=user,target_type=obj._meta.model_name,target_id=obj.pk,
        target_label=f'{obj._meta.model_name} / company {obj.company_id}',before=before or {},after=after)
    return after


def setting_data(company):
    from .tax_ledger import default_rate
    obj=TaxSetup.objects.filter(company=company).first();rate=default_rate(company)
    return {'revision':obj.revision if obj else 0,'use_sales_tax_profile':obj.use_sales_tax_profile if obj else False,'default_expense_rate':format(rate.normalize(),'f') if rate else None,
        'start_month':obj.start_month.isoformat()[:7] if obj and obj.start_month else None,
        'opening_credit':str(obj.opening_credit) if obj and obj.opening_credit is not None else None,
        'notes':obj.notes if obj else ''}


class PurchaseTaxPolicySerializer(ConfigurationSerializer):
    class Meta:
        model=PurchaseTaxPolicy
        fields=['id','company','category','treatment','valid_from','valid_until','notes','active','revision','expected_revision']
        read_only_fields=['revision']


class PurchaseTaxPolicyViewSet(PolicyViewSet):
    serializer_class=PurchaseTaxPolicySerializer
    def get_queryset(self):
        return super().get_queryset().filter(company__in=companies_for(self.request.user))
    def authorize_values(self,serializer):
        super().authorize_values(serializer)
        category=serializer.validated_data.get('category',getattr(serializer.instance,'category',None))
        if category:
            from .access import can_manage_category
            if not can_manage_category(self.request.user,category):raise PermissionDenied()


class TaxLedgerViewSet(viewsets.GenericViewSet):
    permission_classes=[IsAuthenticated,FinancePermission]
    http_method_names=['get','post','head','options']
    def finalize_response(self,request,response,*args,**kwargs):
        response=super().finalize_response(request,response,*args,**kwargs);response['Cache-Control']='private, no-store';return response

    def company(self):
        raw=self.request.query_params.get('company','')
        if not raw.isdecimal():raise serializers.ValidationError({'company':'Choose a company.'})
        return get_object_or_404(companies_for(self.request.user),pk=raw)

    def list(self,request):
        company=self.company()
        return Response({'company':company.pk,'setup':setting_data(company),
            'can_manage':configuration_sites(request.user).filter(pk=company.site_id).exists()})

    @action(detail=False,methods=['post'])
    def setup(self,request):
        company=self.company();require_company_settings(request.user,company)
        class Input(serializers.Serializer):
            expected_revision=serializers.IntegerField(min_value=0)
            use_sales_tax_profile=serializers.BooleanField(required=False)
            default_expense_rate=serializers.DecimalField(max_digits=7,decimal_places=4,min_value=Decimal('.0001'),max_value=Decimal('100'),allow_null=True)
            start_month=serializers.CharField(allow_null=True,allow_blank=True)
            opening_credit=serializers.DecimalField(max_digits=18,decimal_places=2,min_value=Decimal('0'),allow_null=True)
            notes=serializers.CharField(max_length=2000,allow_blank=True)
        data=Input(data=request.data);data.is_valid(raise_exception=True);v=data.validated_data
        start=month(v['start_month']) if v['start_month'] else None
        if v['opening_credit'] is not None and start is None:raise serializers.ValidationError({'start_month':'Choose the month of the opening credit.'})
        with transaction.atomic():
            company=Company.objects.select_for_update().get(pk=company.pk)
            if not company.active:raise serializers.ValidationError('Activate this company before changing setup.')
            obj=TaxSetup.objects.filter(company=company).first();before=setting_data(company)
            if v['expected_revision']!=before['revision']:raise ConfigurationConflict()
            obj=obj or TaxSetup(company=company)
            obj.default_expense_rate=v['default_expense_rate'];obj.start_month=start;obj.opening_credit=v['opening_credit'];obj.notes=v['notes']
            obj.use_sales_tax_profile=v.get('use_sales_tax_profile',obj.use_sales_tax_profile)
            obj.revision=before['revision']+1;obj.save();audit(request.user,obj,before)
        return Response(setting_data(company))

    @action(detail=False,methods=['get'])
    def events(self,request):
        company=self.company()
        from .access import can_view_sensitive_detail
        can_bank=can_view_sensitive_detail(request.user) and can_use_finance(request.user,'can_view_finance_bank_accounts')
        can_manage=configuration_sites(request.user).filter(pk=company.site_id).exists()
        if not can_bank and not can_manage:raise PermissionDenied()
        settlements=TaxSettlement.objects.filter(company=company).select_related('movement__account').order_by('-pk') if can_bank else TaxSettlement.objects.none()
        adjustments=TaxAdjustment.objects.filter(company=company).order_by('-pk') if can_manage else TaxAdjustment.objects.none()
        from django.db.models import Q
        lookup=Q(target_type='taxsetup',target_id__in=TaxSetup.objects.filter(company=company).values('pk'))|Q(target_type='purchasetaxpolicy',target_id__in=PurchaseTaxPolicy.objects.filter(company=company).values('pk'))
        if can_manage:lookup|=Q(target_type='taxadjustment',target_id__in=adjustments.values('pk'))
        if can_bank:lookup|=Q(target_type='taxsettlement',target_id__in=settlements.values('pk'))
        fields={'default_expense_rate','start_month','opening_credit','notes','category','treatment','valid_from','valid_until','active','kind','amount','period','allocations','note','void_reason'}
        history=[]
        for e in ConfigurationChange.objects.filter(lookup).select_related('actor').order_by('-created_at','-pk')[:100]:
            history.append({'id':e.pk,'created_at':e.created_at,'type':e.target_type,'actor_name':(' '.join([e.actor.first_name,e.actor.last_name]).strip() or f'#{e.actor_id}') if e.actor else None,
                'changes':[{'field':k,'before':e.before.get(k),'after':e.after.get(k)} for k in sorted(fields) if field_changed(k,e.before.get(k),e.after.get(k))]})
        return Response({'settlements':[{'id':s.pk,'movement':s.movement_id,'movement_date':s.movement.source.get('bank_date'),'movement_amount':s.movement.source.get('amount'),'account_name':s.movement.account.name,'kind':s.kind,'allocations':s.allocations,'note':s.note,'active':s.active,'revision':s.revision} for s in settlements[:100]],
            'adjustments':[{'id':a.pk,'period':a.period.isoformat()[:7],'kind':a.kind,'amount':str(a.amount),'note':a.note,'active':a.active,'revision':a.revision} for a in adjustments[:100]],'history':history})

    @action(detail=False,methods=['post'])
    def settlement(self,request):
        from .posting_views import locked_account
        from .review_workflow import assert_bank_editable
        company=self.company()
        class Allocation(serializers.Serializer):
            month=serializers.CharField()
            amount=serializers.DecimalField(max_digits=18,decimal_places=2,min_value=Decimal('.01'))
        class Input(serializers.Serializer):
            movement=serializers.IntegerField(min_value=1)
            expected_revision=serializers.IntegerField(min_value=1)
            kind=serializers.ChoiceField(choices=['payment','refund'])
            allocations=Allocation(many=True,allow_empty=False)
            note=serializers.CharField(max_length=2000,allow_blank=False)
        data=Input(data=request.data);data.is_valid(raise_exception=True);v=data.validated_data
        if len(v['allocations'])>60:raise serializers.ValidationError('Use at most 60 month allocations.')
        if len({a['month'] for a in v['allocations']})!=len(v['allocations']):raise serializers.ValidationError('Use each month once.')
        for a in v['allocations']:month(a['month'])
        original=get_object_or_404(BankMovement,pk=v['movement'],account__company=company)
        with locked_account(request.user,original.account_id,['can_edit_finance'],bank_only=False) as account:
            obj=BankMovement.objects.select_for_update().get(pk=original.pk)
            if obj.revision!=v['expected_revision']:raise ConfigurationConflict()
            if not obj.active or obj.reconciled:raise serializers.ValidationError('Choose an active, unreconciled movement.')
            assert_bank_editable(obj)
            from .bank_classification import presentation
            if presentation(obj)['missing_fields']:raise serializers.ValidationError('Complete the movement classification before linking; leave it unreviewed until linked.')
            classification=obj.classification
            if v['kind']=='payment' and classification.movement_kind!='expense' or v['kind']=='refund' and classification.movement_kind not in ('refund','extraordinary'):
                raise serializers.ValidationError('Classify tax payments as expenses and tax refunds as refund/reimbursement or extraordinary before linking.')
            expected='debit' if v['kind']=='payment' else 'credit'
            if obj.source.get('direction')!=expected or obj.source.get('currency')!=company.default_currency:raise serializers.ValidationError('Movement direction or currency does not match this settlement.')
            if TaxSettlement.objects.filter(movement=obj,active=True).exists():raise ConfigurationConflict('This movement already settles tax.')
            total=abs(Decimal(obj.source['amount']))
            if sum((a['amount'] for a in v['allocations']),Decimal(0))!=total:raise serializers.ValidationError('Allocations must add up to the full movement amount. Partial or mixed tax/fee amounts require separate review; do not create duplicate movements.')
            before=bank_posting.movement_data(obj)
            item=TaxSettlement.objects.create(company=company,movement=obj,kind=v['kind'],allocations=[{'month':a['month'],'amount':f"{a['amount']:.2f}"} for a in v['allocations']],source_snapshot=obj.source,note=v['note'],actor=request.user)
            audit(request.user,item)
            obj.revision+=1;obj.save(update_fields=['revision','updated_at'])
            event=bank_posting.event(None,request.user,'tax_link',obj,before=before,note=v['note'])
            event.after={**event.after,'tax_settlement':item.pk};event.save(update_fields=['after'])
            bank_posting.advance(account)
        return Response({'id':item.pk,'revision':item.revision},status=201)

    @action(detail=False,methods=['post'])
    def adjustment(self,request):
        company=self.company();require_company_settings(request.user,company)
        class Input(serializers.Serializer):
            request_key=serializers.UUIDField()
            period=serializers.CharField()
            kind=serializers.ChoiceField(choices=['credit_increase','credit_decrease','write_off'])
            amount=serializers.DecimalField(max_digits=18,decimal_places=2,min_value=Decimal('.01'))
            note=serializers.CharField(max_length=2000,allow_blank=False)
        data=Input(data=request.data);data.is_valid(raise_exception=True);v=data.validated_data
        with transaction.atomic():
            company=Company.objects.select_for_update().get(pk=company.pk)
            if not company.active:raise serializers.ValidationError('Activate this company before adding adjustments.')
            period=month(v['period'])
            prior=TaxAdjustment.objects.filter(request_key=v['request_key']).first()
            if prior:
                if (prior.company_id,prior.period,prior.kind,prior.amount,prior.note)!=(company.pk,period,v['kind'],v['amount'],v['note']):raise ConfigurationConflict('This request identifier belongs to another adjustment.')
                return Response({'id':prior.pk,'revision':prior.revision,'reused':True})
            item=TaxAdjustment.objects.create(company=company,period=period,kind=v['kind'],amount=v['amount'],note=v['note'],actor=request.user,request_key=v['request_key']);audit(request.user,item)
        return Response({'id':item.pk,'revision':item.revision},status=201)

    @action(detail=False,methods=['post'])
    def void(self,request):
        company=self.company()
        if not can_use_finance(request.user,'can_reopen_finance'):raise PermissionDenied()
        class Input(serializers.Serializer):
            type=serializers.ChoiceField(choices=['settlement','adjustment'])
            id=serializers.IntegerField(min_value=1)
            expected_revision=serializers.IntegerField(min_value=1)
            note=serializers.CharField(max_length=2000,allow_blank=False)
        data=Input(data=request.data);data.is_valid(raise_exception=True);v=data.validated_data
        if v['type']=='adjustment':require_company_settings(request.user,company)
        with transaction.atomic():
            Company.objects.select_for_update().get(pk=company.pk)
            cls=TaxSettlement if v['type']=='settlement' else TaxAdjustment
            obj=get_object_or_404(cls.objects.select_for_update(),pk=v['id'],company=company)
            if obj.revision!=v['expected_revision'] or not obj.active:raise ConfigurationConflict()
            if v['type']=='settlement':
                from .posting_views import locked_account
                from .review_workflow import assert_bank_editable
                with locked_account(request.user,obj.movement.account_id,['can_edit_finance'],bank_only=False) as account:
                    movement=BankMovement.objects.select_for_update().get(pk=obj.movement_id)
                    assert_bank_editable(movement)
                    before=bank_posting.movement_data(movement)
                    movement.revision+=1;movement.save(update_fields=['revision','updated_at'])
                    bank_posting.event(None,request.user,'tax_unlink',movement,before=before,note=v['note']);bank_posting.advance(account)
            before=audit_state(obj);obj.active=False;obj.revision+=1;obj.save();audit(request.user,obj,before,{'void_reason':v['note']})
        return Response({'id':obj.pk,'revision':obj.revision,'active':False})
