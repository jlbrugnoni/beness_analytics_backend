from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .access import authorized_studios, user_has_capability
from .contact_access import eligible_contact_users


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def followup_assignees(request):
    """Minimal names for assignment; no email, money, profiles or interaction data."""
    from rest_framework.exceptions import PermissionDenied
    if not user_has_capability(request.user, "can_assign_followup_cases"):
        raise PermissionDenied("Case assignment permission is required.")
    try:
        studio_id = int(request.query_params.get("studio", ""))
        if studio_id <= 0:
            raise ValueError
    except (TypeError, ValueError):
        raise ValidationError({"studio": "Select a valid studio."})
    studio = authorized_studios(request.user, studio_id=studio_id).first()
    if studio is None:
        raise NotFound("Studio not found.")
    response = Response({"studio": studio.pk, "results": [
        {"id": user.pk, "first_name": user.first_name, "last_name": user.last_name}
        for user in eligible_contact_users(studio)
    ]})
    response["Cache-Control"] = "private, no-store"
    return response
