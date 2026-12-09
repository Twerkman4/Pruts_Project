"""Scope 3 screens. Every view asks the central access policy; services check again before changing anything."""

from django.contrib import messages
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from access.policy import Action, current_period, decide, require
from core.forms import ReasonForm
from core.texts import t
from datarequests.services import request_for
from factors.models import EeioSector
from tenancy.models import Entity, ReportingGroup

from . import services
from .forms import CategoryStatusForm, RenameForm, SpendCategoryForm, SpendLineForm, SubmitForm
from .models import NUMBERS, Scope3Submission, SpendCategory, SpendLine, SubmissionStatus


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
            rows.append({"c": c, "form": CategoryStatusForm(number=c.number, initial={"status": c.status, "reason": c.reason})})
        spend_categories = [
            {"sc": sc, "sector": sectors.get(sc.sector_code), "rename_form": RenameForm(initial={"name": sc.name}, prefix=f"sc{sc.id}")}
            for sc in group.spend_categories.all()
        ]
        submitted = set(
            Scope3Submission.objects.filter(period=period, status=SubmissionStatus.SUBMITTED).values_list("entity_id", flat=True)
        )
        progress = [
            {"entity": e, "lines": SpendLine.objects.filter(entity=e, period=period).count(), "submitted": e.id in submitted}
            for e in group.entities.filter(is_active=True).order_by("name")
        ]
        context.update(
            {
                "categories": rows,
                "spend_categories": spend_categories,
                "add_form": SpendCategoryForm(),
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
def spend_category_add(request, group_id):
    group = get_object_or_404(ReportingGroup, pk=group_id)
    require(request.user, Action.MANAGE_SCOPE3, group)
    form = SpendCategoryForm(data=request.POST)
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


# Entity --------------------------------------------------------------------------------------------

def entity(request, entity_id):
    entity = get_object_or_404(Entity.objects.select_related("group"), pk=entity_id)
    require(request.user, Action.VIEW_ENTITY_DATA, entity)
    period = current_period(entity.group)
    user = request.user
    context = {"entity": entity, "period": period}
    if period:
        can_edit = bool(decide(user, Action.EDIT_SCOPE3, entity, period))
        edit_line = None
        if can_edit and request.GET.get("edit"):
            edit_line = get_object_or_404(SpendLine, pk=request.GET["edit"], entity=entity, period=period)
        if edit_line:
            initial = {
                "spend_category": edit_line.spend_category_id, "amount": edit_line.amount, "currency": edit_line.currency,
                "supplier_country": edit_line.supplier_country, "description": edit_line.description,
                "label": edit_line.label, "reason": edit_line.reason,
            }
        else:
            initial = {"currency": entity.local_currency, "supplier_country": services.default_country(entity)}
        rows = list(services.lines(entity, period))
        from review.services import open_counts

        counts = open_counts(entity, period)
        for line in rows:
            line.open_comments = counts.get(("spend_line", line.id), 0)
            line.review_target = f"spend_line:{line.id}"
        totals = {}
        for line in rows:
            totals[line.currency] = totals.get(line.currency, 0) + line.amount
        context.update(
            {
                "has_data_request": request_for(period) is not None,
                "submission": services.get_submission(entity, period),
                "lines": rows,
                "totals": sorted(totals.items()),
                "edit_line": edit_line,
                "line_form": SpendLineForm(group=entity.group, initial=initial) if can_edit else None,
                "can_edit": can_edit,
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
