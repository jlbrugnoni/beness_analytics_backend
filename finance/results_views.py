"""Read-only management results; company weights precede studio scope projection."""
from contextlib import contextmanager
from datetime import date
from django.shortcuts import get_object_or_404
from django.db import connection, transaction
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from core_data.access import user_has_global_access, get_or_create_user_access_profile
from .access import scoped_companies, can_use_finance
from .permissions import FinancePermission
from .models import Company, Category
from .views import visible_studios
from . import results


def result_companies_for(user):
    return scoped_companies(Company.objects.select_related('site'),user)


def companies_for(user):
    # Tax setup/history consumers retain their company-wide access contract.
    companies=result_companies_for(user)
    return companies if company_total_allowed(user) else companies.none()


def company_total_allowed(user):
    return user_has_global_access(user) or not get_or_create_user_access_profile(user).allowed_studios.exists()


class ResultFilters(serializers.Serializer):
    company=serializers.IntegerField(min_value=1)
    studio=serializers.IntegerField(min_value=1,required=False)
    month=serializers.RegexField(r'^\d{4}-(0[1-9]|1[0-2])$')
    months=serializers.ChoiceField(choices=[2,6,12],default=2)

    def validate_month(self,value):
        try:
            date.fromisoformat(value+'-01')
            if not 2<=int(value[:4])<=9998:raise ValueError()
        except ValueError:raise serializers.ValidationError('Use a month between years 2 and 9998.')
        return value


class ExportFilters(ResultFilters):
    basis=serializers.ChoiceField(choices=['provisional','strict'],default='provisional')


class ExtraordinaryFilters(ResultFilters):
    kind=serializers.ChoiceField(choices=['inflow','outflow'])
    basis=serializers.ChoiceField(choices=['provisional','strict'],default='provisional')
    offset=serializers.IntegerField(min_value=0,default=0)
    limit=serializers.IntegerField(min_value=1,max_value=100,default=50)


class DetailFilters(ResultFilters):
    basis=serializers.ChoiceField(choices=['provisional','strict'],default='strict')
    category=serializers.IntegerField(min_value=0,required=False)
    subcategory=serializers.IntegerField(min_value=0,required=False)
    offset=serializers.IntegerField(min_value=0,default=0)
    limit=serializers.IntegerField(min_value=1,max_value=100,default=50)


@contextmanager
def read_snapshot():
    nested=connection.in_atomic_block
    with transaction.atomic():
        if connection.vendor=='postgresql' and not nested:
            with connection.cursor() as cursor:
                cursor.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        yield


class FinancialResultViewSet(viewsets.GenericViewSet):
    permission_classes=[IsAuthenticated,FinancePermission]
    http_method_names=['get','head','options']

    def finalize_response(self,request,response,*args,**kwargs):
        response=super().finalize_response(request,response,*args,**kwargs)
        response['Cache-Control']='private, no-store'
        return response

    @action(detail=False,methods=['get'])
    def companies(self,request):
        studios=list(visible_studios(request.user).order_by('name').values('id','site_id','name'))
        return Response([{'id':c.pk,'name':c.name,'currency':c.default_currency,'country':c.site.country_code,
            'company_total_allowed':company_total_allowed(request.user),
            'studios':[s for s in studios if s['site_id']==c.site_id]}
            for c in result_companies_for(request.user) if (c.site.country_code,c.default_currency) in (('DO','DOP'),('ES','EUR'))])

    def filters(self,request,details=False,exporting=False,extraordinary=False):
        data=(DetailFilters if details else ExportFilters if exporting else ExtraordinaryFilters if extraordinary else ResultFilters)(data=request.query_params)
        data.is_valid(raise_exception=True)
        if set(request.query_params)-set(data.fields):raise serializers.ValidationError('Unsupported result filter.')
        v=data.validated_data
        company=get_object_or_404(result_companies_for(request.user),pk=v['company'])
        if (company.site.country_code,company.default_currency) not in (('DO','DOP'),('ES','EUR')):
            raise serializers.ValidationError('This company is not supported yet.')
        if company.site.country_code=='ES' and Company.objects.filter(site_id=company.site_id,active=True).exclude(pk=company.pk).exists():
            raise serializers.ValidationError('Choose one authoritative finance company for this Mindbody site.')
        if v.get('studio'):
            get_object_or_404(visible_studios(request.user),pk=v['studio'],site_id=company.site_id)
        elif not company_total_allowed(request.user):
            from rest_framework.exceptions import NotFound
            raise NotFound('Choose an allowed studio.')
        if details:
            category=None
            if v.get('category'):category=get_object_or_404(Category,pk=v['category'],company=company,parent__isnull=True)
            if v.get('subcategory'):
                child=get_object_or_404(Category,pk=v['subcategory'],company=company)
                if not category or child.parent_id!=category.pk:raise serializers.ValidationError('Choose a subcategory within this category.')
        return company,v

    def list(self,request):
        company,v=self.filters(request)
        with read_snapshot():report=results.build(company,v['month'],int(v['months']),studio_id=v.get('studio'))
        return Response(report)

    @action(detail=False,methods=['get'],url_path='expense-details')
    def expense_details(self,request):
        company,v=self.filters(request,details=True)
        if 'category' not in v:raise serializers.ValidationError('Choose an expense category for details.')
        with read_snapshot():
            detail=results.expense_details(company,v['month'],request.user,studio_id=v.get('studio'),
                category_id=v.get('category'),item_id=v.get('subcategory'),offset=v['offset'],limit=v['limit'],provisional=v['basis']=='provisional')
        return Response(detail)

    @action(detail=False,methods=['get'],url_path='extraordinary-details')
    def extraordinary_details(self,request):
        company,v=self.filters(request,extraordinary=True)
        with read_snapshot():
            detail=results.expense_details(company,v['month'],request.user,studio_id=v.get('studio'),offset=v['offset'],limit=v['limit'],provisional=v['basis']=='provisional',section=v['kind'])
        return Response(detail)

    @action(detail=False,methods=['get'],url_path='export')
    def export(self,request):
        from rest_framework.exceptions import PermissionDenied
        from .results_csv import export_report
        if not can_use_finance(request.user,'can_export_finance'):raise PermissionDenied('Financial export permission is required.')
        company,v=self.filters(request,exporting=True)
        with read_snapshot():
            report=results.build(company,v['month'],int(v['months']),studio_id=v.get('studio'))
            if v['basis']=='provisional':report=results.management_view(report)
            else:report={**report,'display_basis':'strict_calculation'}
            studio=visible_studios(request.user).get(pk=v['studio']).name if v.get('studio') else None
            return export_report(company,studio,report)
