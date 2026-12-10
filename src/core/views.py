from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from access.policy import Action, decide, entities_visible_to, groups_for
from accounts.models import RoleAssignment
from core.texts import t


@login_required
def home(request):
    user = request.user
    groups = []
    for group in groups_for(user):
        groups.append(
            {
                "group": group,
                "entities": entities_visible_to(user, group),
                "is_admin": bool(decide(user, Action.MANAGE_USERS, group)),
                "can_view_log": bool(decide(user, Action.VIEW_AUDIT_LOG, group)),
                "can_view_dma": bool(decide(user, Action.VIEW_DMA, group)),
            }
        )
    roles = RoleAssignment.objects.active().filter(user=user).select_related("group", "entity").order_by("group__name", "role")
    return render(request, "core/home.html", {"groups": groups, "roles": roles})


def permission_denied(request, exception=None):
    decision = getattr(exception, "decision", None)
    reason = t(decision.reason) if decision is not None else t("access.denied_generic")
    return render(request, "403.html", {"reason": reason}, status=403)
