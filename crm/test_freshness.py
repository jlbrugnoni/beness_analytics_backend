from datetime import date
from uuid import uuid4
from unittest.mock import patch
from django.db import transaction,DatabaseError
from django.test import TestCase,override_settings
from django.urls import reverse
from rest_framework.test import APIClient
from core_data.models import ReportImport,ServicePurchase,CustomUser,AttendanceVisit,PricingOption
from core_data.importers import import_sales_by_service_report,SALES_BY_SERVICE_REQUIRED_HEADERS
from core_data.test_analytics_import_guards import excel_serial,xlsx_upload
from . import services
from .models import SourceState,FollowUpCase
from .source import batch_source_changes,note_studios
from .test_services import WorkflowFixtures


class FreshnessTests(WorkflowFixtures,TestCase):
    def setUp(self):
        super().setUp();self.case=self.make_case();self.api=APIClient();self.api.force_authenticate(self.owner)

    def state(self,actor=None,**params):
        self.api.force_authenticate(actor or self.owner)
        response=self.api.get(reverse('crm-freshness'),params or {'studio':self.a.pk})
        self.assertEqual(response.status_code,200,response.data);return response.data

    def context(self,**params):
        self.api.force_authenticate(self.owner)
        return self.api.get(reverse('crm-contact-context',args=[self.case.pk]),params or {'studio':self.a.pk})

    def row(self,expiry=date(2026,12,31),amount='100',client=None):
        return ['Class pack',client or self.client.mindbody_id,self.client.name,'Classes','',excel_serial(date(2026,11,1)),excel_serial(date(2026,11,1)),
            '0',excel_serial(expiry),amount,amount,'0','1']

    def upload(self,rows):
        return import_sales_by_service_report(xlsx_upload('crm-source.xlsx',SALES_BY_SERVICE_REQUIRED_HEADERS,rows),self.site,self.owner,studio=self.a)

    def test_freshness_is_readonly_scoped_and_does_not_expose_import_names_or_counts(self):
        before=self.counts();response=self.api.get(reverse('crm-freshness'),{'studio':self.a.pk})
        self.assertEqual(response.status_code,200);self.assertIn('no-store',response['Cache-Control'])
        self.assertEqual(set(response.data),{'version','checked_at','changed_at'});self.assertEqual(self.counts(),before)
        token=response.data['version'];self.purchase(studio=self.hidden)
        self.assertEqual(self.state()['version'],token)
        hidden_option=PricingOption.objects.create(site=self.site,name='Only used in hidden studio')
        self.purchase(studio=self.hidden,option=hidden_option)
        self.assertEqual(self.state()['version'],token)
        self.purchase();self.assertNotEqual(self.state()['version'],token)
        self.api.force_authenticate(self.owner);self.assertIn(self.api.get(reverse('crm-freshness'),{'studio':self.hidden.pk}).status_code,[403,404])

    def test_global_revision_has_no_access_without_client_capabilities(self):
        user=self.user('no-crm',[],[self.a]);self.api.force_authenticate(user)
        self.assertEqual(self.api.get(reverse('crm-freshness')).status_code,403)

    def test_new_scope_gets_its_own_token_and_empty_scope_is_stable(self):
        self.assertNotEqual(self.state(self.manager,studio=self.a.pk)['version'],self.state(self.manager,studio=self.b.pk)['version'])
        self.assertEqual(self.state(self.manager,studio=self.b.pk)['version'],self.state(self.manager,studio=self.b.pk)['version'])

    def test_failing_transaction_rolls_back_both_evidence_and_revision(self):
        before=self.state()['version'];count=ServicePurchase.objects.count()
        with self.assertRaises(RuntimeError):
            with transaction.atomic():
                self.purchase();raise RuntimeError('failed import')
        self.assertEqual(self.state()['version'],before);self.assertEqual(ServicePurchase.objects.count(),count)

    def test_studio_day_rollover_invalidates_read_only_evidence_without_imports(self):
        before=self.state()['version'];counts=self.counts()
        with patch('crm.services.local_date',return_value=date(2026,11,22)):
            self.assertNotEqual(self.state()['version'],before)
        self.assertEqual(self.counts(),counts)

    def test_batch_updates_each_affected_studio_once_and_never_writes_cases(self):
        revision=SourceState.objects.get(studio=self.a).revision;before=self.counts()
        @batch_source_changes
        def upload():
            for _ in range(8):self.purchase()
        upload();self.assertEqual(SourceState.objects.get(studio=self.a).revision,revision+1);self.assertEqual(self.counts(),before)

    def test_marker_failure_aborts_the_entire_import_and_can_be_retried(self):
        token=self.state()['version'];count=ServicePurchase.objects.count();imports=ReportImport.objects.count()
        with patch('crm.source.SourceState.objects.filter',side_effect=DatabaseError('marker unavailable')):
            with self.assertRaises(DatabaseError):self.upload([self.row()])
        self.assertEqual(ServicePurchase.objects.count(),count);self.assertEqual(ReportImport.objects.count(),imports);self.assertEqual(self.state()['version'],token)
        self.upload([self.row()]);self.assertEqual(ServicePurchase.objects.count(),count+1)

    def test_actual_repeat_import_and_correction_refresh_evidence_without_duplicating_crm(self):
        before=self.counts();self.upload([self.row()]);token=self.state()['version'];purchase=ServicePurchase.objects.get(client=self.client)
        self.upload([self.row()]);self.assertEqual(ServicePurchase.objects.filter(client=self.client).count(),1)
        self.assertEqual(self.counts(),before)
        self.upload([self.row(expiry=date(2027,1,31))]);purchase.refresh_from_db()
        self.assertEqual(purchase.expiration_date,date(2027,1,31));self.assertNotEqual(self.state()['version'],token)
        self.assertEqual(self.context().data['resolution']['state'],'supported');self.assertEqual(self.counts(),before)

    def test_older_partial_import_does_not_replace_later_evidence_or_duplicate_records(self):
        newer=self.row();newer[5]=excel_serial(date(2026,11,20));newer[6]=excel_serial(date(2026,11,20))
        self.upload([newer]);newest=ServicePurchase.objects.get(client=self.client)
        before=self.counts();self.upload([self.row(expiry=date(2026,11,30))])
        self.assertEqual(ServicePurchase.objects.filter(client=self.client).count(),2)
        self.assertEqual(self.context().data['resolution']['suggested_purchase_id'],newest.pk)
        self.upload([self.row(expiry=date(2026,11,30))]);self.assertEqual(ServicePurchase.objects.filter(client=self.client).count(),2)
        self.assertEqual(self.counts(),before)

    def test_board_and_monthly_dashboard_include_the_source_version_they_read(self):
        response=self.api.get(reverse('crm-board'),{'studio':self.a.pk});self.assertEqual(response.status_code,200,response.data)
        self.assertEqual(response.data['freshness']['version'],self.state()['version']);self.assertFalse(response.data['freshness']['needs_refresh'])
        self.grant(self.owner,'can_view_client_dashboard')
        response=self.api.get(reverse('analytics-client-monthly-overview'),{'studio':self.a.pk,'month':'2026-11'})
        self.assertEqual(response.status_code,200,response.data);self.assertEqual(response.data['freshness']['version'],self.state()['version'])

    def test_bulk_attendance_restore_publishes_only_real_changes(self):
        from core_data.attendance_reconstruction import restore_reconstructed_attendance
        visit=AttendanceVisit.objects.get(client=self.client);visit.is_active=False;visit.removed_reason='missing_from_latest_import';visit.save()
        before=self.state()['version'];counts=self.counts()
        restore_reconstructed_attendance(site_id=self.site.pk,apply=False)
        self.assertEqual(self.state()['version'],before)
        restore_reconstructed_attendance(site_id=self.site.pk,apply=True)
        self.assertNotEqual(self.state()['version'],before);visit.refresh_from_db();self.assertTrue(visit.is_active)
        self.assertEqual(self.counts(),counts)

    def test_price_option_correction_removes_suggestion_and_changes_revision(self):
        purchase=self.purchase();token=self.state()['version'];self.assertEqual(self.context().data['resolution']['state'],'supported')
        self.pack.is_trial_class=True;self.pack.save()
        self.assertNotEqual(self.state()['version'],token);self.assertEqual(self.context().data['resolution']['state'],'not_supported')
        self.case.refresh_from_db();self.assertEqual(self.case.status,'open')

    def test_removed_import_for_purchase_predating_objective_does_not_create_a_false_review_alert(self):
        purchase=self.purchase(day=date(2026,9,1));report=ReportImport.objects.create(report_type='sales_by_service',status='completed',studio=self.a,file_name='older-source.xlsx')
        purchase.first_seen_import=report;purchase.last_seen_import=None;purchase.save()
        data=self.context().data['resolution'];self.assertEqual(data['state'],'not_supported');self.assertEqual(data['reason'],'no_new_evidence')

    def test_moved_record_invalidates_both_original_and_destination_studios(self):
        purchase=self.purchase();a=self.state(self.manager,studio=self.a.pk)['version'];b=self.state(self.manager,studio=self.b.pk)['version']
        purchase.studio=self.b;purchase.save()
        self.assertNotEqual(self.state(self.manager,studio=self.a.pk)['version'],a);self.assertNotEqual(self.state(self.manager,studio=self.b.pk)['version'],b)

    def test_case_read_reports_import_race_instead_of_claiming_freshness(self):
        from .freshness import freshness
        calls=[]
        def read(request):
            calls.append(1);data=freshness(request)
            if len(calls)==1:note_studios([self.a.pk])
            return data
        with patch('crm.freshness.freshness',side_effect=read):data=self.context().data
        self.assertTrue(data['freshness']['needs_refresh'])

    def close_purchase(self,purchase):
        self.case=services.close_case(request_id=uuid4(),actor=self.owner,case_id=self.case.pk,expected_revision=self.case.revision,outcome='purchased_renewed',purchase_id=purchase.pk)

    def test_deleted_closure_source_keeps_case_history_and_original_evidence(self):
        purchase=self.purchase();self.close_purchase(purchase);snapshot=self.case.closing_evidence.copy();before=self.counts()
        purchase.delete();self.case.refresh_from_db()
        self.assertEqual(self.case.status,'closed');self.assertIsNone(self.case.closing_purchase_id);self.assertEqual(self.case.closing_evidence,snapshot)
        self.assertEqual(self.context().data['closure_evidence'],{'state':'removed','needs_review':True});self.assertEqual(self.counts(),before)
        self.case.full_clean()

    def test_corrected_closure_source_flags_review_without_reopening_or_contact(self):
        purchase=self.purchase();self.close_purchase(purchase);before=self.counts()
        self.assertEqual(self.context().data['closure_evidence']['state'],'available')
        purchase.total_amount=150;purchase.save()
        self.assertEqual(self.context().data['closure_evidence'],{'state':'changed','needs_review':True})
        self.case.refresh_from_db();self.assertEqual(self.case.status,'closed');self.assertEqual(self.counts(),before)
        self.assertFalse(self.case.activities.filter(status__in=['planned','completed']).exists())

    def test_historical_closure_details_do_not_leak_hidden_studio_evidence(self):
        purchase=self.purchase(studio=self.hidden);self.grant(self.owner,'can_view_cross_studio_confirmation');self.close_purchase(purchase)
        data=self.context().data
        self.assertEqual(data['closure_evidence'],{'state':'outside_scope','needs_review':False})
        self.assertNotIn('closing_evidence',data);self.assertNotIn('signature',str(data));self.assertNotIn(purchase.pricing_option.name,str(data['closure_evidence']))

    def test_corrected_cross_site_relation_cannot_be_presented_as_valid_closure_evidence(self):
        purchase=self.purchase();self.close_purchase(purchase)
        self.pack.site=self.other_site;self.pack.save()
        self.assertEqual(self.context().data['closure_evidence']['state'],'changed')

    def test_legacy_snapshot_is_explicit_and_reopening_preserves_history(self):
        purchase=self.purchase();self.close_purchase(purchase)
        FollowUpCase.objects.filter(pk=self.case.pk).update(closing_evidence={'schema_version':1,'purchase_id':purchase.pk,'studio_id':self.a.pk,'captured_at_close':False})
        self.assertEqual(self.context().data['closure_evidence']['state'],'legacy')
        self.case.refresh_from_db();old=self.case.closing_evidence.copy()
        reopened=services.reopen_case(request_id=uuid4(),actor=self.manager,case_id=self.case.pk,expected_revision=self.case.revision,contact_date=date(2026,11,22),note='Authorized manual review')
        self.assertEqual(reopened.closing_evidence,{})
        self.assertEqual(reopened.audit_entries.filter(event='reopened').get().before['closing_evidence'],old)

    @override_settings(ENABLE_ANALYTICS_RESET=True)
    def test_actual_report_rollback_can_remove_closing_purchase_without_altering_crm(self):
        self.upload([self.row()]);purchase=ServicePurchase.objects.get(client=self.client);report=purchase.first_seen_import
        self.close_purchase(purchase);before=self.counts();token=self.state()['version']
        admin=CustomUser.objects.create_superuser(email='rollback@workflow.test',password=None);self.api.force_authenticate(admin)
        response=self.api.post(f'/api/data/report-imports/{report.pk}/rollback/',{'confirmation':'DELETE REPORT DATA'},format='json')
        self.assertEqual(response.status_code,200,response.data)
        self.assertFalse(ServicePurchase.objects.filter(pk=purchase.pk).exists());self.assertNotEqual(self.state()['version'],token)
        self.assertEqual(self.counts(),before);self.assertEqual(self.context().data['closure_evidence']['state'],'removed')

    @override_settings(ENABLE_ANALYTICS_RESET=True)
    def test_rollback_of_updated_purchase_removes_suggestion_even_when_record_is_retained(self):
        self.upload([self.row()]);self.upload([self.row(expiry=date(2027,1,31))])
        purchase=ServicePurchase.objects.get(client=self.client);report=purchase.last_seen_import
        self.assertNotEqual(purchase.first_seen_import_id,report.pk)
        admin=CustomUser.objects.create_superuser(email='rollback-update@workflow.test',password=None);self.api.force_authenticate(admin)
        response=self.api.post(f'/api/data/report-imports/{report.pk}/rollback/',{'confirmation':'DELETE REPORT DATA'},format='json')
        self.assertEqual(response.status_code,200,response.data);purchase.refresh_from_db()
        self.assertIsNone(purchase.last_seen_import_id);self.assertIsNotNone(purchase.first_seen_import_id)
        data=self.context().data;self.assertEqual(data['resolution']['reason'],'import_evidence_removed');self.assertEqual(data['resolution']['state'],'needs_review')
        self.assertFalse(data['closure']['purchases'])
        from rest_framework.exceptions import ValidationError
        before=self.counts()
        with self.assertRaises(ValidationError):self.close_purchase(purchase)
        self.assertEqual(self.counts(),before)

    @override_settings(ENABLE_ANALYTICS_RESET=True)
    def test_closed_case_flags_removed_latest_import_even_when_purchase_values_remain(self):
        self.upload([self.row()]);self.upload([self.row(expiry=date(2027,1,31))]);purchase=ServicePurchase.objects.get(client=self.client);report=purchase.last_seen_import
        self.close_purchase(purchase);before=self.counts();self.assertEqual(self.context().data['closure_evidence']['state'],'available')
        admin=CustomUser.objects.create_superuser(email='rollback-closed-update@workflow.test',password=None);self.api.force_authenticate(admin)
        response=self.api.post(f'/api/data/report-imports/{report.pk}/rollback/',{'confirmation':'DELETE REPORT DATA'},format='json')
        self.assertEqual(response.status_code,200,response.data)
        self.assertEqual(self.context().data['closure_evidence']['state'],'changed');self.case.refresh_from_db();self.assertEqual(self.case.status,'closed')
        self.assertEqual(self.counts(),before)
