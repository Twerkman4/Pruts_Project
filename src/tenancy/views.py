"""Group admin screens: entities, users and roles, periods."""

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from access.policy import Action, require
from accounts import services as account_services
from accounts.models import RoleAssignment, User
from core.texts import t

from . import rollover, services
from .forms import EntityForm, UnitForm, PeriodForm, PeriodStatusForm, RoleAssignForm, UserCreateForm
from .models import ConsolidationUnit, Entity, ReportingGroup, ReportingPeriod
from .structure import tree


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
            services.create_unit(request.user, group, form.cleaned_data["name"], form.cleaned_data["parent"])
            messages.success(request, t("consolidation.unit_created"))
            return redirect("tenancy:structure", group_id=group.id)
        except ValidationError as exc:
            _add_validation_errors(form, exc)
    return render(request, "tenancy/structure.html", {"group": group, "rows": tree(group), "form": form})


def unit_edit(request, group_id, unit_id):
    group = _group(request, group_id, Action.MANAGE_ENTITIES)
    unit = get_object_or_404(ConsolidationUnit, pk=unit_id, group=group)
    initial = {"name": unit.name, "parent": unit.parent}
    form = UnitForm(group, data=request.POST or None, initial=initial, exclude=unit)
    if request.method == "POST" and form.is_valid():
        try:
            services.update_unit(request.user, unit, name=form.cleaned_data["name"], parent=form.cleaned_data["parent"])
            messages.success(request, t("consolidation.unit_saved"))
            return redirect("tenancy:structure", group_id=group.id)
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
            return redirect("tenancy:entity_list", group_id=group.id)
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
    form = RoleAssignForm(group, data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            account_services.assign_role(
                request.user,
                target,
                form.cleaned_data["role"],
                group,
                entity=form.cleaned_data["entity"],
                valid_until=form.cleaned_data["valid_until"],
            )
            messages.success(request, t("roles.assigned"))
            return redirect("tenancy:user_detail", group_id=group.id, user_id=target.id)
        except (ValidationError, IntegrityError) as exc:
            form.add_error(None, t("roles.error.invalid"))
            del exc
    assignments = target.role_assignments.filter(group=group).select_related("entity").order_by("role")
    return render(request, "tenancy/user_detail.html", {"group": group, "target": target, "assignments": assignments, "form": form})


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
    temporary_password = account_services.reset_password(request.user, group, target)
    return render(request, "tenancy/temporary_password.html", {"group": group, "target": target, "temporary_password": temporary_password})


@require_POST
def user_reset_two_factor(request, group_id, user_id):
    group = _group(request, group_id, Action.MANAGE_USERS)
    target = get_object_or_404(User, pk=user_id, tenant=group.tenant)
    account_services.reset_two_factor(request.user, group, target)
    messages.success(request, t("users.two_factor_reset"))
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
