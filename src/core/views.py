from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from access.policy import Action, decide, entities_visible_to, groups_for
from accounts.models import RoleAssignment
from core.texts import t


@login_required
def home(request):
    user = request.user
    from accounts import tour

    if tour.should_show(user):
        return redirect("accounts:tour")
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
    if decision is not None and decision.reason == "access.other_tenant":
        # Same answer as for an id that does not exist, so ids of other customers cannot be found (security audit F3).
        from django.views.defaults import page_not_found

        return page_not_found(request, exception)
    reason = t(decision.reason) if decision is not None else t("access.denied_generic")
    return render(request, "403.html", {"reason": reason}, status=403)


@require_POST
@login_required
def select_period(request):
    """Choose the period of the top bar for one group (SPEC 8). It only changes what is shown; the access rules decide
    what may be changed, and refuse every change in a closed period."""
    from django.shortcuts import get_object_or_404, redirect
    from django.urls import reverse
    from django.utils.http import url_has_allowed_host_and_scheme

    from access.policy import active_roles, selectable_periods
    from tenancy.models import ReportingGroup

    group = get_object_or_404(ReportingGroup, pk=request.POST.get("group", 0) or 0)
    if not active_roles(request.user, group):
        from django.core.exceptions import PermissionDenied

        raise PermissionDenied
    period = get_object_or_404(selectable_periods(group), pk=request.POST.get("period", 0) or 0)
    choices = dict(request.session.get("periods", {}))
    choices[str(group.id)] = period.id
    request.session["periods"] = choices
    target = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        target = reverse("core:home")
    return redirect(target)
