"""Aggregate statement export. Reuses the report projection, never raw expense rows."""
import csv
import io
from decimal import Decimal
from django.http import HttpResponse
from .catalog_transfer import safe_cell


def export_report(company, studio_name, report):
    output=io.StringIO(newline='');writer=csv.writer(output)
    writer.writerow(['company','studio','currency','month','section','metric','category','subcategory','amount','status','provisional','issues'])
    for month in report['months']:
        context=[safe_cell(company.name),safe_cell(studio_name or 'Company total'),report['currency'],month['month']]
        def row(section,metric,value,category='',subcategory='',negative=False,recorded=False):
            amount='' if value is None else format(Decimal(value)*(-1 if negative else 1),'.2f')
            writer.writerow(context+[section,metric,safe_cell(category),safe_cell(subcategory),amount,
                'pending' if value is None else 'recorded' if recorded else 'provisional' if report.get('display_basis')=='provisional_management' else 'known','true' if month['provisional'] else 'false',
                ';'.join(sorted(month['issues']))])
        row('recorded_totals','sales_payments_recorded_gross',month['sales_gross'],recorded=True)
        row('recorded_totals','expenses_recorded_gross',month['expense_gross'],recorded=True)
        row('recorded_totals','operating_expenses_recorded_gross',month['costs_gross'],negative=True,recorded=True)
        row('income','sales',month['sales'])
        row('income','withheld_processing_fees_estimated',month['fees'],negative=True)
        for category in month['categories']:
            row('recorded_expenses','category_total_gross',category['gross'],category['name'] or 'Unclassified',negative=True,recorded=True)
            row('expenses','category_total',category['net'],category['name'] or 'Unclassified',negative=True)
            for item in category['items']:
                row('recorded_expense_breakdown','subcategory_total_gross',item['gross'],category['name'] or 'Unclassified',item['name'] or 'No subcategory',negative=True,recorded=True)
                row('expense_breakdown','subcategory_total',item['net'],category['name'] or 'Unclassified',item['name'] or 'No subcategory',negative=True)
        row('expenses','total_net_operating_expenses',month['costs'],negative=True)
        if report.get('studio'):
            row('studio_comparison','direct_operating_expenses',month['direct_costs'],negative=True)
            row('studio_comparison','result_before_administration',month['activity_before_administration'])
            row('studio_comparison','allocated_administration',month['administration_costs'],negative=True)
            row('studio_comparison','result_after_administration',month['activity'])
        else:row('operating_result','operating_activity_result',month['activity'])
        for metric,key in [('tax_collected_on_sales','collected'),('tax_paid_on_expenses','paid'),('tax_paid_minus_collected','management_tax_difference'),('nonrecoverable_purchase_tax','borne')]:
            row('tax_analysis',metric,month.get(key))
        row('final_result','operating_activity_result',month['activity'])
        row('final_result','nonrecoverable_tax_adjustment',month['borne'],negative=True)
        if Decimal(month.get('tax_writeoff') or '0'):
            row('final_result','other_tax_adjustments',month['tax_writeoff'],negative=True)
        row('final_result','result_after_tax_cost',month['after_tax'])
        row('final_result','extraordinary_inflows',month['extraIn'])
        row('final_result','extraordinary_outflows',month['extraOut'],negative=True)
        row('final_result','final_management_result',month['final'])
    response=HttpResponse('\ufeff'+output.getvalue(),content_type='text/csv; charset=utf-8')
    scope=f"studio-{report['studio']}" if report.get('studio') else 'company'
    response['Content-Disposition']=f'attachment; filename="finance-results-{company.pk}-{scope}-{report["months"][0]["month"]}.csv"'
    return response
