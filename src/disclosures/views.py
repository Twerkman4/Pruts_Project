"""E1 reporting screens. Every view asks the central access policy; services check again before changing anything."""

from django.contrib import messages
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from access.policy import Action as Do, current_period
from access.policy import decide, require
from core.forms import ReasonForm
from core.texts import t
from tenancy.models import PeriodStatus, ReportingGroup, ReportingPeriod

from . import reference, services, structure
from .forms import ActionForm, NarrativeForm, NoItemsForm, PhaseInForm, PolicyForm, SwitchForm, TargetForm, TargetValueForm
from .models import Action, DisclosureSection, Policy, Target, TargetValue

KINDS = {
    "policies": {"model": Policy, "form": PolicyForm, "code": "E1-4", "gdr": "GDR-P"},
    "actions": {"model": Action, "form": ActionForm, "code": "E1-5", "gdr": "GDR-A"},
    "targets": {"model": Target, "form": TargetForm, "code": "E1-6", "gdr": "GDR-T"},
}
PARAGRAPHS = {
    "policies": ["E1.20", "ESRS2.42", "ESRS2.39"],
    "actions": ["E1.21", "E1.22", "ESRS2.45", "ESRS2.46", "ESRS2.39"],
    "targets": ["E1.23", "E1.24", "ESRS2.51", "ESRS2.52"],
}
NO_ITEMS_DATAPOINT = {"policies": structure.NO_POLICIES, "actions": structure.NO_ACTIONS, "targets": structure.NO_TARGETS}


def _period(group, period_id=None):
    periods = group.periods.order_by("-start_date")
    if period_id:
        return get_object_or_404(periods, pk=period_id)
    return current_period(group) or periods.first()  # the period of the top bar (SPEC 8)


def _section_or_404(request, group_id, period_id, action=Do.VIEW_DISCLOSURE):
    group = get_object_or_404(ReportingGroup, pk=group_id)
    period = get_object_or_404(ReportingPeriod, pk=period_id, group=group)
    require(request.user, action, group, period)
    return group, period, get_object_or_404(DisclosureSection, period=period, topic_code=services.TOPIC)


def _rights(user, group, period):
    return {
        "can_edit": bool(decide(user, Do.EDIT_DISCLOSURE, group, period)),
        "can_approve": bool(decide(user, Do.APPROVE_DISCLOSURE, group, period)),
        "can_reopen": bool(decide(user, Do.REOPEN_DISCLOSURE, group, period)),
    }


def _overview_url(group, period):
    return f"{reverse('disclosures:overview', args=[group.id])}?period={period.id}"


def _error(request, exc):
    messages.error(request, t(str(exc)))


def overview(request, group_id):
    group = get_object_or_404(ReportingGroup, pk=group_id)
    require(request.user, Do.VIEW_DISCLOSURE, group)
    period = _period(group, request.GET.get("period"))
    context = {"group": group, "period": period, "periods": group.periods.order_by("-start_date")}
    if period:
        status = services.e1_status(period)
        section = services.section_for(period)
        context.update(_rights(request.user, group, period))
        context.update({"status": status, "section": section})
        if section:
            ref = reference.for_period(period)
            switches = [
                {"name": s, "value": getattr(section, s), "form": SwitchForm(initial={"switch": s, "value": _yes_no(getattr(section, s))})}
                for s in structure.SWITCHES
                if structure.switch_applies(s, section)
            ]
            context.update(
                {
                    "switches": switches,
                    "requirements": [{"code": c, "title": ref.title(c)} for c in structure.NARRATIVE],
                    "lists": [
                        {"kind": k, "code": v["code"], "title": ref.title(v["code"]), "count": getattr(section, k).count(),
                         "reason": getattr(section, f"no_{k}_reason")}
                        for k, v in KINDS.items()
                    ],
                    "problems": services.problems(section),
                    "reason_form": ReasonForm(),
                    "phase_in_form": PhaseInForm(initial={"category": section.phase_in_category}),
                }
            )
    return render(request, "disclosures/overview.html", context)


def _yes_no(value):
    return "" if value is None else ("yes" if value else "no")


@require_POST
def start(request, group_id, period_id):
    group = get_object_or_404(ReportingGroup, pk=group_id)
    period = get_object_or_404(ReportingPeriod, pk=period_id, group=group)
    require(request.user, Do.EDIT_DISCLOSURE, group, period)
    try:
        services.start_section(request.user, group, period)
        messages.success(request, t("disclosures.started"))
    except services.DisclosureError as exc:
        _error(request, exc)
    return redirect(_overview_url(group, period))


@require_POST
def phase_in(request, group_id, period_id):
    group, period, section = _section_or_404(request, group_id, period_id, Do.EDIT_DISCLOSURE)
    form = PhaseInForm(data=request.POST)
    if form.is_valid():
        try:
            services.set_phase_in_category(request.user, section, form.cleaned_data["category"])
            messages.success(request, t("disclosures.saved"))
        except services.DisclosureError as exc:
            _error(request, exc)
    else:
        messages.error(request, t("disclosures.error.invalid"))
    return redirect(_overview_url(group, period))


@require_POST
def switch(request, group_id, period_id):
    group, period, section = _section_or_404(request, group_id, period_id, Do.EDIT_DISCLOSURE)
    form = SwitchForm(data=request.POST)
    if form.is_valid():
        value = {"yes": True, "no": False}.get(form.cleaned_data["value"])
        try:
            services.set_switch(request.user, section, form.cleaned_data["switch"], value)
            messages.success(request, t("disclosures.saved"))
        except services.DisclosureError as exc:
            _error(request, exc)
    else:
        messages.error(request, t("disclosures.error.invalid"))
    return redirect(_overview_url(group, period))


def narrative(request, group_id, period_id, code):
    group, period, section = _section_or_404(request, group_id, period_id)
    requirement = structure.NARRATIVE.get(code)
    if requirement is None:
        raise Http404
    ref = reference.for_period(period)
    status = services.e1_status(period)
    rights = _rights(request.user, group, period)

    def build(data=None):
        return NarrativeForm(
            data,
            section=section,
            requirement=requirement,
            ref=ref,
            answers={(a.datapoint_id, a.part): a for a in section.answers.all()},
            risks=status.risks,
            classifications=dict(section.risk_classifications.values_list("iro_id", "risk_type")),
        )

    form = build(request.POST if request.method == "POST" else None)
    if request.method == "POST":
        require(request.user, Do.EDIT_DISCLOSURE, group, period)
        if form.is_valid():
            try:
                _save_narrative(request.user, section, form, status)
                messages.success(request, t("disclosures.saved"))
                return redirect("disclosures:narrative", group_id=group.id, period_id=period.id, code=code)
            except services.DisclosureError as exc:
                form.add_error(None, t(str(exc)))
    from esrs.services import omitted_ids

    omitted = omitted_ids(period)
    return render(
        request,
        "disclosures/narrative.html",
        {
            "group": group, "period": period, "section": section, "code": code, "title": ref.title(code), "form": form,
            "rows": [{**r, "phase_in": services.phase_in_for(r["dp"], section), "omitted": r["dp"]["id"] in omitted}
                     for r in form.bound_rows()], "paragraphs": _paragraphs(ref, [r["dp"]["paragraph_key"] for r in form.rows]),
            "hidden_by_switch": [a.datapoint_id for a in requirement.asks if not structure.applies(a, section)], **rights,
        },
    )


def _paragraphs(ref, keys):
    seen = []
    for key in keys:
        if key not in seen:
            seen.append(key)
    return [{"key": k, **ref.paragraph(k)} for k in seen]


def _save_narrative(user, section, form, status):
    from django.db import transaction

    with transaction.atomic():
        for row in form.rows:
            ask = row["ask"]
            if ask.kind == structure.CLASSIFICATION:
                for iro in status.risks:
                    services.classify_risk(user, section, iro, form.cleaned_data.get(f"risk__{iro.pk}") or "")
                continue
            for part in row["parts"]:
                prefix = f"{ask.datapoint_id}__{part['part']}"
                value = form.cleaned_data.get(f"{prefix}__value")
                kwargs = {"not_applicable": form.cleaned_data.get(f"{prefix}__na"), "reason": form.cleaned_data.get(f"{prefix}__reason")}
                if ask.kind == structure.AMOUNT:
                    kwargs["amount"] = value
                elif ask.kind == structure.YEAR:
                    kwargs["year"] = value
                else:
                    kwargs["text"] = value or ""
                services.save_answer(user, section, ask.datapoint_id, part["part"], **kwargs)


def item_list(request, group_id, period_id, kind):
    group, period, section = _section_or_404(request, group_id, period_id)
    spec = KINDS.get(kind)
    if spec is None:
        raise Http404
    ref = reference.for_period(period)
    items = list(getattr(section, kind).all())
    if kind == "targets":
        items = [{"obj": x, "progress": services.progress(x, period)} for x in items]
    else:
        items = [{"obj": x} for x in items]
    paragraph_keys = PARAGRAPHS[kind]
    return render(
        request,
        "disclosures/items.html",
        {
            "group": group, "period": period, "section": section, "kind": kind, "code": spec["code"], "title": ref.title(spec["code"]),
            "items": items, "no_items_form": NoItemsForm(initial={"reason": getattr(section, f"no_{kind}_reason")}),
            "no_items_datapoint": NO_ITEMS_DATAPOINT[kind], "paragraphs": _paragraphs(ref, paragraph_keys),
            **_rights(request.user, group, period),
        },
    )


@require_POST
def no_items(request, group_id, period_id, kind):
    group, period, section = _section_or_404(request, group_id, period_id, Do.EDIT_DISCLOSURE)
    if kind not in KINDS:
        raise Http404
    form = NoItemsForm(data=request.POST)
    if form.is_valid():
        try:
            services.set_no_items_reason(request.user, section, kind, form.cleaned_data["reason"])
            messages.success(request, t("disclosures.saved"))
        except services.DisclosureError as exc:
            _error(request, exc)
    return redirect("disclosures:items", group_id=group.id, period_id=period.id, kind=kind)


def item_edit(request, group_id, period_id, kind, item_id=None):
    group, period, section = _section_or_404(request, group_id, period_id)
    spec = KINDS.get(kind)
    if spec is None:
        raise Http404
    instance = get_object_or_404(spec["model"], pk=item_id, section=section) if item_id else None
    rights = _rights(request.user, group, period)
    if request.method == "POST" or instance is None:
        require(request.user, Do.EDIT_DISCLOSURE, group, period)
    status = services.e1_status(period)
    form = spec["form"](request.POST or None, instance=instance, section=section, status=status)
    if request.method == "POST" and form.is_valid():
        try:
            saved = services.save_item(request.user, section, spec["model"], form.values(), form.links(), instance=instance)
            messages.success(request, t("disclosures.saved"))
            if kind == "targets":
                return redirect("disclosures:target", group_id=group.id, period_id=period.id, item_id=saved.pk)
            return redirect("disclosures:items", group_id=group.id, period_id=period.id, kind=kind)
        except services.DisclosureError as exc:
            form.add_error(None, t(str(exc)))
    if instance is not None and not rights["can_edit"]:
        for field in form.fields.values():
            field.disabled = True
    return render(
        request,
        "disclosures/item_form.html",
        {"group": group, "period": period, "section": section, "kind": kind, "code": spec["code"], "item": instance, "form": form, **rights},
    )


@require_POST
def item_delete(request, group_id, period_id, kind, item_id):
    group, period, section = _section_or_404(request, group_id, period_id, Do.EDIT_DISCLOSURE)
    spec = KINDS.get(kind)
    if spec is None:
        raise Http404
    obj = get_object_or_404(spec["model"], pk=item_id, section=section)
    try:
        services.delete_item(request.user, obj)
        messages.success(request, t("disclosures.deleted"))
    except services.DisclosureError as exc:
        _error(request, exc)
    return redirect("disclosures:items", group_id=group.id, period_id=period.id, kind=kind)


def target(request, group_id, period_id, item_id):
    group, period, section = _section_or_404(request, group_id, period_id)
    obj = get_object_or_404(Target, pk=item_id, section=section)
    form = TargetValueForm(request.POST or None)
    if request.method == "POST":
        require(request.user, Do.EDIT_DISCLOSURE, group, period)
        if form.is_valid():
            try:
                services.add_target_value(request.user, obj, **form.cleaned_data)
                messages.success(request, t("disclosures.saved"))
                return redirect("disclosures:target", group_id=group.id, period_id=period.id, item_id=obj.pk)
            except services.DisclosureError as exc:
                form.add_error(None, t(str(exc)))
    return render(
        request,
        "disclosures/target.html",
        {
            "group": group, "period": period, "section": section, "target": obj, "values": obj.values.all(), "form": form,
            "progress": services.progress(obj, period), "value_datapoints": structure.VALUE_DATAPOINTS, **_rights(request.user, group, period),
        },
    )


@require_POST
def baseline_from_approval(request, group_id, period_id, item_id):
    group, period, section = _section_or_404(request, group_id, period_id, Do.EDIT_DISCLOSURE)
    obj = get_object_or_404(Target, pk=item_id, section=section)
    try:
        services.baseline_from_approved_figures(request.user, obj)
        messages.success(request, t("disclosures.saved"))
    except services.DisclosureError as exc:
        _error(request, exc)
    return redirect("disclosures:target", group_id=group.id, period_id=period.id, item_id=obj.pk)


@require_POST
def value_delete(request, group_id, period_id, value_id):
    group, period, section = _section_or_404(request, group_id, period_id, Do.EDIT_DISCLOSURE)
    value = get_object_or_404(TargetValue, pk=value_id, target__section=section)
    target_id = value.target_id
    try:
        services.delete_target_value(request.user, value)
        messages.success(request, t("disclosures.deleted"))
    except services.DisclosureError as exc:
        _error(request, exc)
    return redirect("disclosures:target", group_id=group.id, period_id=period.id, item_id=target_id)


@require_POST
def approve(request, group_id, period_id):
    group, period, section = _section_or_404(request, group_id, period_id, Do.APPROVE_DISCLOSURE)
    try:
        services.approve(request.user, section)
        messages.success(request, t("disclosures.approved"))
    except services.DisclosureError as exc:
        _error(request, exc)
    return redirect(_overview_url(group, period))


@require_POST
def reopen(request, group_id, period_id):
    group, period, section = _section_or_404(request, group_id, period_id, Do.REOPEN_DISCLOSURE)
    form = ReasonForm(data=request.POST)
    if not form.is_valid():
        messages.error(request, t("submission.error.reason_required"))
        return redirect(_overview_url(group, period))
    services.reopen(request.user, section, form.cleaned_data["reason"])
    messages.success(request, t("disclosures.reopened"))
    return redirect(_overview_url(group, period))
