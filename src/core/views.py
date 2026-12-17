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


@require_POST
@login_required
def select_pov(request):
    """Choose the node in view for one group: the group, a sub-consolidation or an entity (SPEC 8, step 83). Like the
    period, the choice lives in the session and only changes what is shown. A group role may choose any node of the
    group; an entity role only its own entities. Everything else is refused."""
    from django.core.exceptions import PermissionDenied
    from django.shortcuts import get_object_or_404

    from access.policy import active_roles
    from core import workflow
    from tenancy.models import ReportingGroup

    group = get_object_or_404(ReportingGroup, pk=request.POST.get("group", 0) or 0)
    if not active_roles(request.user, group):
        raise PermissionDenied
    node = workflow.node_from_key(group, request.POST.get("node", ""))
    if node is None:
        from django.http import Http404

        raise Http404
    if not decide(request.user, Action.VIEW_GROUP, group):  # entity roles: only their own entities
        if node.kind != workflow.ENTITY or not entities_visible_to(request.user, group).filter(pk=node.obj.pk).exists():
            raise PermissionDenied
    choices = dict(request.session.get("pov", {}))
    choices[str(group.id)] = node.key
    request.session["pov"] = choices
    return redirect(node.url)


@login_required
def unit_overview(request, unit_id):
    """The start page of a sub-consolidation: the sub-consolidations and entities under it (SPEC 8, step 83).
    Read only, for group roles and the sub-holding manager of the unit (step 84)."""
    from django.shortcuts import get_object_or_404

    from access.policy import require
    from core import workflow
    from tenancy.models import ConsolidationUnit

    unit = get_object_or_404(ConsolidationUnit.objects.select_related("group"), pk=unit_id)
    require(request.user, Action.VIEW_UNIT, unit)  # group roles, and the sub-holding manager of this unit (step 84)
    node = workflow.Node(workflow.UNIT, unit, unit.group)
    visible = set(entities_visible_to(request.user, unit.group).values_list("id", flat=True))
    entities = [workflow.Node(workflow.ENTITY, e, unit.group) for e in workflow.entities_under(node) if e.id in visible]
    children = [workflow.Node(workflow.UNIT, u, unit.group) for u in unit.children.order_by("name")]
    context = {"unit": unit, "node": node, "entities": entities, "children": children}
    if node.level == workflow.LEVEL_DMA:  # step 88: where this sub-holding stands (read only)
        from access.policy import current_period
        from datarequests.models import UnitSchedule
        from datarequests.services import request_for
        from materiality.models import assessment_for

        period = current_period(unit.group)
        if period is not None:
            context["dma"] = assessment_for(unit, period)
            data_request = request_for(period)
            context["data_request"] = data_request
            if data_request is not None:
                own = UnitSchedule.objects.filter(request=data_request, unit=unit).first()
                context["schedule"] = {"opens_on": own.opens_on if own else None, "deadline": (own.deadline if own and own.deadline else data_request.deadline)}
    return render(request, "core/unit_overview.html", context)
