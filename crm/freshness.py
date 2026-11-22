"""Small scope-specific tokens. No filenames, hidden studios or client counts."""
import hashlib,hmac,json
from django.conf import settings
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied
from .access import has
from .read_models import _selected_studios
from .models import SourceState,StudioFollowUpWorkflow


def freshness(request):
    if not (has(request.user,'can_view_followup_cases') or has(request.user,'can_view_client_dashboard')):
        raise PermissionDenied('Client or follow-up access is required.')
    studios=list(_selected_studios(request).select_related('site').order_by('pk'))
    ids=[studio.pk for studio in studios]
    states={row.studio_id:row for row in SourceState.objects.filter(studio_id__in=ids)}
    from .services import local_date
    from rest_framework.exceptions import ValidationError
    def day(studio):
        try:return local_date(studio).isoformat()
        except ValidationError:return timezone.now().date().isoformat()
    policies=dict(StudioFollowUpWorkflow.objects.filter(studio_id__in=ids).values_list('studio_id','revision'))
    payload=[(policies.get(studio.pk,0),studio.pk,states[studio.pk].revision if studio.pk in states else 0,day(studio)) for studio in studios]
    token=hmac.new(settings.SECRET_KEY.encode(),json.dumps(payload).encode(),hashlib.sha256).hexdigest()
    changed=max((row.changed_at for row in states.values()),default=None)
    return {'version':token,'checked_at':timezone.now().isoformat(),'changed_at':changed.isoformat() if changed else None}
