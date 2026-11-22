"""Disposable-database rehearsal of message handover followed by weekly imports."""
from datetime import date
from django.db import transaction
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient
from core_data.importers import (ATTENDANCE_REQUIRED_HEADERS,SALES_BY_SERVICE_REQUIRED_HEADERS,
    import_attendance_report,import_sales_by_service_report)
from core_data.models import AttendanceVisit,ServicePurchase
from core_data.test_analytics_import_guards import excel_serial,xlsx_upload
from .models import (FollowUpCase,FollowUpActivity,FollowUpAuditEntry,ContactReplyResolution,
    WorkflowReceipt,ClientContactRestriction,StudioFollowUpWorkflow)
from .test_services import WorkflowFixtures,work


class WeeklyImportHandoverTests(WorkflowFixtures,TestCase):
    def setUp(self):
        super().setUp();self.case=self.make_case()
        StudioFollowUpWorkflow.objects.create(studio=self.a,shared_mode=True)
        for channel in ['whatsapp','email']:
            work.record_contact(actor=self.owner,case_id=self.case.pk,channel=channel,direction='outbound',
                outcome='awaiting_reply',next_step='preserve',notes=f'Sent via {channel}')
        email=self.case.activities.get(channel='email',outcome='awaiting_reply')
        work.resolve_contact_reply(actor=self.cover,case_id=self.case.pk,activity_id=email.pk,
            outcome='interested',response_notes='Reply received during the next shift',next_step='schedule',
            contact_date='2026-11-25',contact_time='11:30')
        self.api=APIClient();self.api.force_authenticate(self.owner)

    def snapshot(self):
        return {model.__name__:list(model.objects.order_by('pk').values()) for model in (
            FollowUpCase,FollowUpActivity,FollowUpAuditEntry,ContactReplyResolution,WorkflowReceipt,ClientContactRestriction)}

    def context(self):
        response=self.api.get(reverse('crm-contact-context',args=[self.case.pk]),{'studio':self.a.pk})
        self.assertEqual(response.status_code,200,response.data)
        return response.data

    def attendance(self):
        row=[excel_serial(date(2026,11,19)),'Thursday','10:00 AM',self.client.mindbody_id,self.client.name,
            'Classes','Class','Visit',self.pack.name,excel_serial(date(2026,12,31)),'4','Trainer import test',
            self.a.name,self.a.name,'Sí','No','No','Web','Card','25','Classes']
        return import_attendance_report(xlsx_upload('weekly-attendance.xlsx',ATTENDANCE_REQUIRED_HEADERS,[row]),self.site,self.owner)

    def purchases(self,amount='100'):
        row=[self.member.name,self.client.mindbody_id,self.client.name,'Classes','',
            excel_serial(date(2026,11,1)),excel_serial(date(2026,11,1)),'0',excel_serial(date(2026,12,31)),
            amount,amount,'0','1']
        return import_sales_by_service_report(xlsx_upload('weekly-purchases.xlsx',SALES_BY_SERVICE_REQUIRED_HEADERS,[row]),
            self.site,self.owner,studio=self.a)

    def test_weekly_imports_refresh_evidence_without_changing_messages_or_next_contact(self):
        before=self.snapshot();old=self.context();self.attendance();self.purchases()
        self.assertEqual(self.snapshot(),before)
        current=self.context()
        self.assertNotEqual(old['freshness']['version'],current['freshness']['version'])
        self.assertEqual(current['current']['latest_attendance'],'2026-11-19')
        self.assertEqual(current['case']['next_contact'],{'date':'2026-11-25','time':'11:30'})
        self.assertEqual(current['case']['status'],'open')
        self.assertEqual(current['case']['primary_reason'],'trial')
        self.assertEqual(current['current']['membership']['service'],self.member.name)
        self.assertEqual(len(current['pending_replies']),1)
        self.assertEqual(current['pending_replies'][0]['channel'],'whatsapp')
        history=self.api.get(reverse('crm-contact-history',args=[self.case.pk]),{'studio':self.a.pk,'kind':'contacts'}).data
        email=next(item for item in history['results'] if item['channel']=='email')
        self.assertEqual(email['response']['outcome'],'interested')
        self.assertEqual(email['response']['completed_by']['id'],self.cover.pk)

    def test_repeat_and_rolled_back_reports_preserve_handover_history(self):
        self.attendance();self.purchases();before=self.snapshot()
        counts=(AttendanceVisit.objects.count(),ServicePurchase.objects.count())
        self.attendance();self.purchases()
        self.assertEqual((AttendanceVisit.objects.count(),ServicePurchase.objects.count()),counts)
        self.assertEqual(self.snapshot(),before)
        freshness=self.context()['freshness']['version']
        with self.assertRaisesRegex(RuntimeError,'Abort upload'):
            with transaction.atomic():
                self.purchases(amount='150')
                raise RuntimeError('Abort upload')
        self.assertEqual(self.snapshot(),before)
        self.assertEqual(self.context()['freshness']['version'],freshness)
        self.assertEqual(ServicePurchase.objects.get(client=self.client).total_amount,100)
