"""Transactional, batched freshness markers for imported and corrected facts."""
from contextvars import ContextVar
from functools import wraps
from django.db import transaction
from django.db.models import F
from django.db.models.signals import pre_save,post_save,post_delete
from django.dispatch import receiver
from django.utils import timezone
from core_data.models import AttendanceVisit,Client,PricingOption,ReportImport,SaleLine,ServicePurchase
from analytics.models import MembershipMonthStatus
from .models import SourceState

_batch=ContextVar('crm_source_batch',default=None)
FIELDS={AttendanceVisit:('site_id','visit_studio_id'),ServicePurchase:('site_id','studio_id'),SaleLine:('site_id','studio_id'),MembershipMonthStatus:('site_id','studio_id')}


def note_studios(ids):
    ids={pk for pk in ids if pk is not None}
    collector=_batch.get()
    if collector is not None:collector.update(ids);return
    for pk in sorted(ids):
        # The counter commits with the source transaction. A failed import or
        # rollback cannot publish a successful revision or lose a queued callback.
        SourceState.objects.get_or_create(studio_id=pk)
        SourceState.objects.filter(studio_id=pk).update(revision=F('revision')+1,changed_at=timezone.now())


def batch_source_changes(function):
    @wraps(function)
    def batched(*args,**kwargs):
        if _batch.get() is not None:return function(*args,**kwargs)
        token=_batch.set(set())
        try:
            with transaction.atomic():
                result=function(*args,**kwargs)
                ids=_batch.get().copy();_batch.reset(token);token=None
                note_studios(ids)
                return result
        finally:
            if token is not None:_batch.reset(token)
    return batched


@receiver(pre_save,dispatch_uid='crm-source-old-scope')
def old_scope(sender,instance,raw=False,**kwargs):
    if raw or sender not in FIELDS:return
    studio_field=FIELDS[sender][1]
    instance._crm_old_studio=sender.objects.filter(pk=instance.pk).values_list(studio_field,flat=True).first() if instance.pk else None


def source_studios(sender,instance):
    if sender in FIELDS:return [getattr(instance,FIELDS[sender][1]),getattr(instance,'_crm_old_studio',None)]
    if sender is PricingOption:
        ids=set(AttendanceVisit.objects.filter(pricing_option=instance).values_list('visit_studio_id',flat=True).distinct())
        ids.update(ServicePurchase.objects.filter(pricing_option=instance).values_list('studio_id',flat=True).distinct())
        return ids
    if sender is Client:
        ids=set(AttendanceVisit.objects.filter(client=instance).values_list('visit_studio_id',flat=True))
        ids.update(ServicePurchase.objects.filter(client=instance).values_list('studio_id',flat=True))
        ids.update(SaleLine.objects.filter(client=instance).values_list('studio_id',flat=True))
        return ids
    if sender is ReportImport and instance.status in ['completed','needs_review']:
        return [instance.studio_id] if instance.studio_id else []
    return []


@receiver(post_save,dispatch_uid='crm-source-saved')
def source_saved(sender,instance,raw=False,**kwargs):
    if not raw:note_studios(source_studios(sender,instance))


@receiver(post_delete,dispatch_uid='crm-source-deleted')
def source_deleted(sender,instance,**kwargs):
    note_studios(source_studios(sender,instance))
