"""Scope 3 screens. Every view asks the central access policy; services check again before changing anything."""

from django.contrib import messages
from django.http import Http404
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from access.policy import Action, current_period, decide, entered_for_entity_note, require
from core.forms import ReasonForm
from core.saving import after_save, wants_close
from core.texts import t
from datarequests.services import request_for
from factors.models import EeioSector
from tenancy.models import Entity, ReportingGroup

from . import grid, services
from .forms import CategoryStatusForm, RenameForm, SpendCategoryForm, SpendLineForm, SubmitForm
from .models import NUMBERS, LineLabel, Scope3Submission, SpendCategory, SpendLine, SubmissionStatus


def _group_url(group):
    return redirect("scope3:overview", group_id=group.id)


def _entity_url(entity):
    return redirect("scope3:entity", entity_id=entity.id)


def _error(request, exc):
    messages.error(request, t(str(exc)))


# Group ---------------------------------------------------------------------------------------------

def overview(request, group_id):
    group = get_object_or_404(ReportingGroup, pk=group_id)
    require(request.user, Action.VIEW_GROUP, group)
    period = current_period(group)
    can_manage = bool(decide(request.user, Action.MANAGE_SCOPE3, group)) and period is not None
    sectors = {s.code: s for s in EeioSector.objects.filter(library_version=services.cornerstone())}
    context = {"group": group, "period": period, "can_manage": can_manage}
    if period:
        rows = []
        for c in services.categories(period):
            rows.append({"c": c, "form": CategoryStatusForm(number=c.number, prefix=f"c{c.number}", initial={"status": c.status, "reason": c.reason})})
        spend_categories = [
            {"sc": sc, "sector": sectors.get(sc.sector_code), "rename_form": RenameForm(initial={"name": sc.name}, prefix=f"sc{sc.id}")}
            for sc in group.spend_categories.all()
        ]
        submitted = set(
            Scope3Submission.objects.filter(period=period, status=SubmissionStatus.SUBMITTED).values_list("entity_id", flat=True)
        )
        progress = []
        for e in group.entities.filter(is_active=True).order_by("name"):
            lines = list(SpendLine.objects.filter(entity=e, period=period).select_related("spend_category"))
            progress.append({"entity": e, "lines": len(lines), "submitted": e.id in submitted,
                             "other": [s for s in services.other_shares(lines) if s["other"]]})
        context.update(
            {
                "categories": rows,
                "spend_categories": spend_categories,
                "add_form": SpendCategoryForm(prefix="add", auto_id="add_%s", form_id="add-spend-category"),
                "progress": progress,
                "has_data_request": request_for(period) is not None,
            }
        )
    return render(request, "scope3/overview.html", context)


@require_POST
def category_status(request, group_id, number):
    group = get_object_or_404(ReportingGroup, pk=group_id)
    require(request.user, Action.MANAGE_SCOPE3, group)
    period = current_period(group)
    if period is None or number not in NUMBERS:
        raise Http404
    form = CategoryStatusForm(data=request.POST, number=number)
    if not form.is_valid():
        messages.error(request, t("scope3.error.status_not_allowed"))
        return _group_url(group)
    try:
        services.set_category_status(request.user, period, number, form.cleaned_data["status"], form.cleaned_data["reason"])
        messages.success(request, t("scope3.status_saved"))
    except services.Scope3Error as exc:
        _error(request, exc)
    return _group_url(group)


@require_POST
def group_save(request, group_id):
    """Step 75: one Save for the whole page: the status and reason of every scope 3 category and the names of the
    spend categories. Only changed rows are saved, with the same service and audit trail as before; if one row is
    wrong, nothing is saved."""
    group = get_object_or_404(ReportingGroup, pk=group_id)
    require(request.user, Action.MANAGE_SCOPE3, group)
    period = current_period(group)
    if period is None:
        raise Http404
    current = {c.number: c for c in services.categories(period)}
    reported = False
    try:
        with transaction.atomic():
            for number, c in current.items():
                form = CategoryStatusForm(data=request.POST, number=number, prefix=f"c{number}")
                if f"c{number}-status" not in request.POST:
                    continue
                if not form.is_valid():
                    raise services.Scope3Error("scope3.error.status_not_allowed")
                status, reason = form.cleaned_data["status"], (form.cleaned_data["reason"] or "").strip()
                if status != c.status or reason != (c.reason or ""):
                    try:
                        services.set_category_status(request.user, period, number, status, reason)
                    except services.Scope3Error as exc:
                        messages.error(request, t("scope3.error.in_category", number=number, error=t(str(exc))))
                        reported = True
                        raise
            for sc in group.spend_categories.all():
                name = (request.POST.get(f"sc{sc.id}-name") or "").strip()
                if f"sc{sc.id}-name" in request.POST and name != sc.name:
                    if not name:
                        raise services.Scope3Error("scope3.error.name_required")
                    services.rename_spend_category(request.user, sc, name)
        messages.success(request, t("scope3.status_saved"))
    except services.Scope3Error as exc:
        if not reported:
            _error(request, exc)
        return _group_url(group)
    return after_save(request, reverse("scope3:overview", args=[group.id]),
                      reverse("disclosures:overview", args=[group.id, "E1"]))


@require_POST
def spend_category_add(request, group_id):
    group = get_object_or_404(ReportingGroup, pk=group_id)
    require(request.user, Action.MANAGE_SCOPE3, group)
    form = SpendCategoryForm(data=request.POST, prefix="add") if "add-name" in request.POST else SpendCategoryForm(data=request.POST)
    if not form.is_valid():
        messages.error(request, t("scope3.error.spend_category_form"))
        return _group_url(group)
    data = form.cleaned_data
    try:
        services.add_spend_category(request.user, group, data["name"], data["scope3_number"], data["sector_code"])
        messages.success(request, t("scope3.spend_category_added"))
    except services.Scope3Error as exc:
        _error(request, exc)
    return _group_url(group)


@require_POST
def load_proposal(request, group_id):
    group = get_object_or_404(ReportingGroup, pk=group_id)
    require(request.user, Action.MANAGE_SCOPE3, group)
    try:
        added = services.load_proposed_list(request.user, group)
        messages.success(request, t("scope3.proposal_loaded", count=added))
    except services.Scope3Error as exc:
        _error(request, exc)
    return _group_url(group)


@require_POST
def spend_category_rename(request, sc_id):
    sc = get_object_or_404(SpendCategory.objects.select_related("group"), pk=sc_id)
    require(request.user, Action.MANAGE_SCOPE3, sc.group)
    form = RenameForm(data=request.POST, prefix=f"sc{sc.id}")
    if not form.is_valid():
        messages.error(request, t("scope3.error.name_required"))
        return _group_url(sc.group)
    try:
        services.rename_spend_category(request.user, sc, form.cleaned_data["name"])
        messages.success(request, t("scope3.spend_category_saved"))
    except services.Scope3Error as exc:
        _error(request, exc)
    return _group_url(sc.group)


@require_POST
def spend_category_toggle(request, sc_id):
    sc = get_object_or_404(SpendCategory.objects.select_related("group"), pk=sc_id)
    require(request.user, Action.MANAGE_SCOPE3, sc.group)
    try:
        services.set_spend_category_active(request.user, sc, not sc.is_active)
        messages.success(request, t("scope3.spend_category_saved"))
    except services.Scope3Error as exc:
        _error(request, exc)
    return _group_url(sc.group)


@require_POST
def spend_category_description(request, sc_id):
    sc = get_object_or_404(SpendCategory.objects.select_related("group"), pk=sc_id)
    require(request.user, Action.MANAGE_SCOPE3, sc.group)
    services.set_requires_description(request.user, sc, not sc.requires_description)
    messages.success(request, t("scope3.spend_category_saved"))
    return _group_url(sc.group)


# Entity --------------------------------------------------------------------------------------------

def entity(request, entity_id):
    """The scope 3 amounts of one entity in one grid (step 34). POST saves the grid, all or nothing."""
    entity = get_object_or_404(Entity.objects.select_related("group"), pk=entity_id)
    require(request.user, Action.VIEW_ENTITY_DATA, entity)
    period = current_period(entity.group)
    user = request.user
    context = {"entity": entity, "period": period}
    if period:
        can_edit = bool(decide(user, Action.EDIT_SCOPE3, entity, period))
        groups = grid.build(entity, period)
        context["previous_period"] = grid.add_previous(user, entity, period, groups)
        if request.method == "POST":
            require(user, Action.EDIT_SCOPE3, entity, period)
            try:
                changed = grid.save(user, entity, period, groups, request.POST)
                if changed:
                    messages.success(request, t("scope3.grid_saved", count=changed))
                if wants_close(request):  # Save and close (step 51)
                    return redirect("submissions:entity_detail", entity_id=entity.id)
                return _entity_url(entity)
            except grid.GridError:
                messages.error(request, t("grid.error.not_saved"))
        from review.services import open_counts

        counts = open_counts(entity, period)
        for g in groups:
            for row in g.rows:
                if row.line:
                    row.open_comments = counts.get(("spend_line", row.line.id), 0)
                    row.review_target = f"spend_line:{row.line.id}"
        lines = list(services.lines(entity, period))
        totals = {}
        for line in lines:
            totals[line.currency] = totals.get(line.currency, 0) + line.amount
        context.update(
            {
                "has_data_request": request_for(period) is not None,
                "submission": services.get_submission(entity, period),
                "groups": groups,
                "error_count": sum(1 for g in groups for r in g.rows if r.error),
                "labels": LineLabel.values,
                "totals": sorted(totals.items()),
                "can_edit": can_edit,
                "filling_in_for_entity": can_edit and bool(entered_for_entity_note(user, entity)),  # step 53
                "can_comment": bool(decide(user, Action.COMMENT, entity, period)),
                "can_submit": bool(decide(user, Action.SUBMIT_SCOPE3, entity, period)),
                "can_reopen": bool(decide(user, Action.REOPEN_SCOPE3, entity, period)),
                "submit_form": SubmitForm(),
                "reason_form": ReasonForm(),
            }
        )
    return render(request, "scope3/entity.html", context)


@require_POST
def line_save(request, entity_id, line_id=None):
    entity = get_object_or_404(Entity.objects.select_related("group"), pk=entity_id)
    require(request.user, Action.EDIT_SCOPE3, entity)
    period = current_period(entity.group)
    line = get_object_or_404(SpendLine, pk=line_id, entity=entity, period=period) if line_id else None
    form = SpendLineForm(data=request.POST, group=entity.group)
    if not form.is_valid():
        messages.error(request, t("scope3.error.line_form"))
        return _entity_url(entity)
    data = form.cleaned_data
    spend_category = get_object_or_404(SpendCategory, pk=data["spend_category"], group=entity.group)
    try:
        services.save_line(
            request.user, entity, spend_category=spend_category, amount=data["amount"], currency=data["currency"],
            supplier_country=data["supplier_country"], description=data["description"], label=data["label"],
            reason=data["reason"], line=line, period=period,
        )
        messages.success(request, t("scope3.line_saved"))
    except services.Scope3Error as exc:
        _error(request, exc)
    return _entity_url(entity)


@require_POST
def line_delete(request, line_id):
    line = get_object_or_404(SpendLine.objects.select_related("entity__group", "period"), pk=line_id)
    require(request.user, Action.EDIT_SCOPE3, line.entity, line.period)
    entity = line.entity
    services.delete_line(request.user, line)
    messages.success(request, t("scope3.line_deleted"))
    return _entity_url(entity)


@require_POST
def submit(request, entity_id):
    entity = get_object_or_404(Entity.objects.select_related("group"), pk=entity_id)
    require(request.user, Action.SUBMIT_SCOPE3, entity)
    form = SubmitForm(data=request.POST)
    try:
        services.submit(request.user, entity, form.is_valid() and form.cleaned_data["third_party_confirmed"])
        messages.success(request, t("scope3.submitted"))
    except services.Scope3Error as exc:
        _error(request, exc)
    return _entity_url(entity)


@require_POST
def reopen(request, entity_id):
    entity = get_object_or_404(Entity.objects.select_related("group"), pk=entity_id)
    require(request.user, Action.REOPEN_SCOPE3, entity)
    form = ReasonForm(data=request.POST)
    if not form.is_valid():
        messages.error(request, t("submission.error.reason_required"))
        return _entity_url(entity)
    services.reopen(request.user, entity, form.cleaned_data["reason"])
    messages.success(request, t("scope3.reopened"))
    return _entity_url(entity)
