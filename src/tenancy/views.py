"""Group admin screens: entities, users and roles, periods."""

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from access.policy import Action, require
from audit.models import AuditAction
from audit.services import record
from accounts import services as account_services
from accounts.models import RoleAssignment, User
from core.saving import after_save
from core.texts import t

from . import rollover, services
from .forms import EntityForm, UnitForm, PeriodForm, PeriodStatusForm, RoleAssignForm, UserCreateForm
from .models import ConsolidationUnit, Entity, PeriodStatus, ReportingGroup, ReportingPeriod, UnitProcess
from .structure import entities_without_dma_scope, tree


def _group(request, group_id, action):
    group = get_object_or_404(ReportingGroup, pk=group_id)
    require(request.user, action, group)
    return group


def _add_validation_errors(form, exc):
    for field, errors in exc.message_dict.items():
        for error in errors:
            form.add_error(field if field in form.fields else None, error)


def entity_list(request, group_id):
    group = _group(request, group_id, Action.MANAGE_ENTITIES)
    form = EntityForm(group, data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            services.create_entity(request.user, group, **form.cleaned_data)
            messages.success(request, t("entities.created"))
            return redirect("tenancy:entity_list", group_id=group.id)
        except ValidationError as exc:
            _add_validation_errors(form, exc)
    entities = group.entities.select_related("unit").order_by("name")
    return render(request, "tenancy/entity_list.html", {"group": group, "entities": entities, "form": form})


def structure(request, group_id):
    """The consolidation tree: sub-consolidations and the entities under them (SPEC 5.1)."""
    group = _group(request, group_id, Action.MANAGE_ENTITIES)
    form = UnitForm(group, data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            services.create_unit(request.user, group, form.cleaned_data["name"], form.cleaned_data["parent"],
                                 code=form.cleaned_data["code"], process=form.cleaned_data["process"] or UnitProcess.NONE,
                                 dma_from=form.cleaned_data["dma_from"])
            messages.success(request, t("consolidation.unit_created"))
            return redirect("tenancy:structure", group_id=group.id)
        except ValidationError as exc:
            _add_validation_errors(form, exc)
    rows = tree_view(tree(group))
    targets = [{"key": "g", "label": group.cons_name, "depth": 0}] + [
        {"key": r["key"], "label": r["unit"].cons_name, "depth": r["depth"] + 1} for r in rows if "unit" in r]
    return render(request, "tenancy/structure.html", {"group": group, "rows": rows, "form": form, "targets": targets,
                                                      "without_dma": entities_without_dma_scope(group)})


@require_POST
def structure_move(request, group_id):
    """Step 53: move an entity or sub-consolidation in the tree, by drag and drop or with 'Move to'."""
    group = _group(request, group_id, Action.MANAGE_ENTITIES)
    try:
        services.move_in_structure(request.user, group, request.POST.get("node", ""), request.POST.get("target", ""))
        messages.success(request, t("consolidation.moved"))
    except ValidationError as exc:
        messages.error(request, " ".join(m for ms in exc.message_dict.values() for m in ms))
    return redirect("tenancy:structure", group_id=group.id)


def tree_view(rows):
    """The tree rows with what the screen needs to draw it like OneStream (step 45): a node key and its parent key
    (for expand and collapse), whether the node adds up, and the tree lines in front of the name."""
    out = []
    for row in rows:
        if "unit" in row:
            key, parent = f"u{row['unit'].id}", f"u{row['unit'].parent_id}" if row["unit"].parent_id else "g"
        else:
            key, parent = f"e{row['entity'].id}", f"u{row['entity'].unit_id}" if row["entity"].unit_id else "g"
        out.append({**row, "key": key, "parent": parent})
    for i, row in enumerate(out):  # the last child: no sibling follows before the parent's subtree ends
        row["last"] = True
        for later in out[i + 1:]:
            if later["depth"] < row["depth"]:
                break
            if later["depth"] == row["depth"]:
                row["last"] = False
                break
    open_lines = []  # per depth: does a line go on below this level?
    for row in out:
        depth = row["depth"]
        del open_lines[depth:]
        row["lines"] = "".join("│  " if more else "   " for more in open_lines) + ("└─ " if row["last"] else "├─ ")
        open_lines.append(not row["last"])
    return out


def unit_edit(request, group_id, unit_id):
    group = _group(request, group_id, Action.MANAGE_ENTITIES)
    unit = get_object_or_404(ConsolidationUnit, pk=unit_id, group=group)
    initial = {"name": unit.name, "code": unit.code, "process": unit.process, "parent": unit.parent,
               "dma_from": unit.dma_from}
    form = UnitForm(group, data=request.POST or None, initial=initial, exclude=unit)
    if request.method == "POST" and form.is_valid():
        try:
            services.update_unit(request.user, unit, name=form.cleaned_data["name"], code=form.cleaned_data["code"],
                                 process=form.cleaned_data["process"] or unit.process, parent=form.cleaned_data["parent"],
                                 dma_from=form.cleaned_data["dma_from"])
            messages.success(request, t("consolidation.unit_saved"))
            return after_save(request, reverse("tenancy:unit_edit", args=[group.id, unit.id]), reverse("tenancy:structure", args=[group.id]))
        except ValidationError as exc:
            _add_validation_errors(form, exc)
    entities = unit.entities.order_by("name")
    return render(request, "tenancy/unit_edit.html", {"group": group, "unit": unit, "form": form, "entities": entities})


def entity_edit(request, group_id, entity_id):
    group = _group(request, group_id, Action.MANAGE_ENTITIES)
    entity = get_object_or_404(Entity, pk=entity_id, group=group)
    form = EntityForm(group, data=request.POST or None, instance=Entity.objects.get(pk=entity.pk))
    if request.method == "POST" and form.is_valid():
        try:
            services.update_entity(request.user, entity, **form.cleaned_data)
            messages.success(request, t("entities.saved"))
            return after_save(request, reverse("tenancy:entity_edit", args=[group.id, entity.id]), reverse("tenancy:entity_list", args=[group.id]))
        except ValidationError as exc:
            _add_validation_errors(form, exc)
    return render(request, "tenancy/entity_edit.html", {"group": group, "entity": entity, "form": form})


def user_list(request, group_id):
    group = _group(request, group_id, Action.MANAGE_USERS)
    form = UserCreateForm(data=request.POST or None)
    temporary_password = None
    created_user = None
    if request.method == "POST" and form.is_valid():
        if User.objects.filter(email=form.cleaned_data["email"].lower()).exists():
            form.add_error("email", t("users.error.email_exists"))
        else:
            created_user, temporary_password = account_services.create_user(
                request.user, group, form.cleaned_data["email"], form.cleaned_data["full_name"]
            )
            form = UserCreateForm()
    users = (
        User.objects.filter(tenant=group.tenant)
        .filter(Q(role_assignments__group=group) | Q(role_assignments__isnull=True))
        .distinct()
        .order_by("email")
    )
    return render(
        request,
        "tenancy/user_list.html",
        {"group": group, "users": users, "form": form, "temporary_password": temporary_password, "created_user": created_user},
    )


def user_detail(request, group_id, user_id):
    group = _group(request, group_id, Action.MANAGE_USERS)
    target = get_object_or_404(User, pk=user_id, tenant=group.tenant)
    if not account_services.can_manage_roles_of(target, group):
        raise Http404  # a user of another group of the tenant (security audit F7)
    form = RoleAssignForm(group, data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            account_services.assign_role(
                request.user,
                target,
                form.cleaned_data["role"],
                group,
                entity=form.cleaned_data["entity"],
                unit=form.cleaned_data["unit"],
                valid_until=form.cleaned_data["valid_until"],
            )
            messages.success(request, t("roles.assigned"))
            return redirect("tenancy:user_detail", group_id=group.id, user_id=target.id)
        except (ValidationError, IntegrityError) as exc:
            form.add_error(None, t("roles.error.invalid"))
            del exc
    assignments = target.role_assignments.filter(group=group).select_related("entity", "unit").order_by("role")
    return render(request, "tenancy/user_detail.html", {"group": group, "target": target, "assignments": assignments, "form": form,
                                                        "can_reset": account_services.can_reset_login_of(target, group)})


@require_POST
def role_remove(request, group_id, assignment_id):
    group = _group(request, group_id, Action.MANAGE_USERS)
    assignment = get_object_or_404(RoleAssignment, pk=assignment_id, group=group)
    user_id = assignment.user_id
    account_services.remove_role(request.user, assignment)
    messages.success(request, t("roles.removed"))
    return redirect("tenancy:user_detail", group_id=group.id, user_id=user_id)


@require_POST
def user_reset_password(request, group_id, user_id):
    group = _group(request, group_id, Action.MANAGE_USERS)
    target = get_object_or_404(User, pk=user_id, tenant=group.tenant)
    if not account_services.can_reset_login_of(target, group):
        raise Http404  # only users whose roles are all in this group (security audit F7)
    temporary_password = account_services.reset_password(request.user, group, target)
    return render(request, "tenancy/temporary_password.html", {"group": group, "target": target, "temporary_password": temporary_password})


@require_POST
def user_reset_two_factor(request, group_id, user_id):
    group = _group(request, group_id, Action.MANAGE_USERS)
    target = get_object_or_404(User, pk=user_id, tenant=group.tenant)
    if not account_services.can_reset_login_of(target, group):
        raise Http404  # only users whose roles are all in this group (security audit F7)
    account_services.reset_two_factor(request.user, group, target)
    messages.success(request, t("users.two_factor_reset"))
    return redirect("tenancy:user_detail", group_id=group.id, user_id=target.id)


@require_POST
def user_end_sessions(request, group_id, user_id):
    """The group admin logs a user out everywhere (security audit S3). Same rule as the other login resets (F7)."""
    group = _group(request, group_id, Action.MANAGE_USERS)
    target = get_object_or_404(User, pk=user_id, tenant=group.tenant)
    if not account_services.can_reset_login_of(target, group):
        raise Http404
    account_services.end_sessions(target)
    record(AuditAction.LOGOUT, actor=request.user, obj=target, new={"ended_by_admin": True})
    messages.success(request, t("users.sessions_ended"))
    return redirect("tenancy:user_detail", group_id=group.id, user_id=target.id)


def period_list(request, group_id):
    group = _group(request, group_id, Action.MANAGE_PERIODS)
    form = PeriodForm(data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            services.create_period(request.user, group, **form.cleaned_data)
            messages.success(request, t("periods.created"))
            return redirect("tenancy:period_list", group_id=group.id)
        except ValidationError as exc:
            _add_validation_errors(form, exc)
    periods = list(group.periods.select_related("started_from").order_by("-start_date"))
    for p in periods:
        p.can_start_from_previous = rollover.can_start(p)
        p.previous_period = p.previous() if p.can_start_from_previous else None
    return render(
        request,
        "tenancy/period_list.html",
        {"group": group, "periods": periods, "form": form, "status_form": PeriodStatusForm()},
    )


@require_POST
def period_status(request, group_id, period_id):
    group = _group(request, group_id, Action.MANAGE_PERIODS)
    period = get_object_or_404(ReportingPeriod, pk=period_id, group=group)
    form = PeriodStatusForm(data=request.POST)
    if form.is_valid():
        try:
            services.set_period_status(request.user, period, form.cleaned_data["status"])
            messages.success(request, t("periods.status_changed"))
        except services.PeriodRuleError as exc:
            messages.error(request, t(str(exc)))
    return redirect("tenancy:period_list", group_id=group.id)


@require_POST
def period_status_all(request, group_id):
    """Step 75h: one Save for the status of every period. Only changed periods are saved, all or nothing. Periods
    that close are saved first, so a group can close one period and open another in the same Save."""
    from django.db import transaction

    group = _group(request, group_id, Action.MANAGE_PERIODS)
    changes = []
    for period in group.periods.all():
        status = request.POST.get(f"status-{period.id}")
        if status and status != period.status:
            changes.append((period, status))
    changes.sort(key=lambda change: change[1] == PeriodStatus.OPEN)
    try:
        with transaction.atomic():
            for period, status in changes:
                services.set_period_status(request.user, period, status)
    except services.PeriodRuleError as exc:
        messages.error(request, t(str(exc)))
        return redirect("tenancy:period_list", group_id=group.id)
    messages.success(request, t("periods.status_changed"))
    return after_save(request, reverse("tenancy:period_list", args=[group.id]),
                      reverse("administration:home", args=[group.id]))


@require_POST
def period_start_from_previous(request, group_id, period_id):
    """SPEC 5.11 (step 41): fill an empty new period from the previous one, once."""
    group = _group(request, group_id, Action.MANAGE_PERIODS)
    period = get_object_or_404(ReportingPeriod, pk=period_id, group=group)
    try:
        result = rollover.start_from_previous(request.user, period)
    except rollover.RolloverError as exc:
        messages.error(request, t(str(exc)))
    else:
        messages.success(request, t("rollover.done", source=result.source.name, count=result.total))
        if result.skipped:
            messages.warning(request, t("rollover.skipped", items=", ".join(result.skipped)))
    return redirect("tenancy:period_list", group_id=group.id)
