"""DMA screens. Every view asks the central access policy; services check again before changing anything."""

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from access.policy import Action, current_period, decide, require
from attachments import services as attachment_services
from attachments.models import Attachment
from core.forms import ReasonForm
from core.saving import after_save, wants_close
from core.texts import t
from django.http import Http404
from tenancy.models import ConsolidationUnit, Entity, PeriodStatus, ReportingGroup, ReportingPeriod

from . import services
from .forms import EntitySpecificTopicForm, EvidenceForm, IROForm, ItemForm, ScopeForm, ThresholdForm
from .models import IRO, MaterialityAssessment, SubTopicAssessment, assessment_for, group_assessment, uses_unit_dma
from .services import target_of


def _period(group, period_id=None):
    periods = group.periods.order_by("-start_date")
    if period_id:
        return get_object_or_404(periods, pk=period_id)
    return current_period(group) or periods.first()  # the period of the top bar (SPEC 8)


def _unit_or_404(group, unit_id):
    return None if unit_id is None else get_object_or_404(ConsolidationUnit, pk=unit_id, group=group)


def _node_or_404(group, unit_id=None, entity_id=None):
    """The sub-consolidation or the entity a DMA page is about, or None for the group (steps 85 and 84b)."""
    if entity_id is not None:
        return get_object_or_404(Entity, pk=entity_id, group=group)
    return _unit_or_404(group, unit_id)


def _node_of(assessment):
    return assessment.unit or assessment.entity


def _assessment_or_404(request, group_id, period_id, unit_id=None, action=None, entity_id=None):
    """The group, period and DMA of a page. The rights are asked first, about the DMA's own target (the group, or the
    sub-consolidation of a sub-holding DMA), so a missing DMA gives the same answer as one the user may not see."""
    group = get_object_or_404(ReportingGroup, pk=group_id)
    node = _node_or_404(group, unit_id, entity_id)
    period = get_object_or_404(ReportingPeriod, pk=period_id, group=group)
    if action is not None:
        require(request.user, action, node or group, period)
    if isinstance(node, Entity):
        assessment = MaterialityAssessment.objects.filter(period=period, entity=node).first()
    else:
        assessment = assessment_for(node, period) if node else group_assessment(period)
    if assessment is None:
        raise Http404
    return group, period, assessment


def _rights(user, target, period):
    return {
        "can_edit": bool(decide(user, Action.EDIT_DMA, target, period)),
        "can_approve": bool(decide(user, Action.APPROVE_DMA, target, period)),
        "can_reopen": bool(decide(user, Action.REOPEN_DMA, target, period)),
    }


def _urls(group, period, unit=None):
    """The addresses of one DMA page: the group's, or those of one sub-holding or entity (`unit` is either)."""
    kind = "entity" if isinstance(unit, Entity) else "unit"

    def one(name, *args):
        if unit is not None:
            return reverse(f"materiality:{name}_{kind}", args=[group.id, unit.id, *args])
        return reverse(f"materiality:{name}", args=[group.id, *args])

    out = {"overview": one("overview")}
    if period is not None:
        out.update({k: one(k, period.id) for k in ("start", "thresholds", "entity_specific_add", "evidence_add", "result",
                                                  "result_xlsx", "result_docx", "approve", "reopen")})
    return out


def overview(request, group_id):
    group = get_object_or_404(ReportingGroup, pk=group_id)
    require(request.user, Action.VIEW_DMA, group)
    period = _period(group, request.GET.get("period"))
    if uses_unit_dma(group):
        return _units_overview(request, group, period)
    return _overview(request, group, None, period)


def unit_overview(request, group_id, unit_id):
    """The DMA of one sub-holding (step 85)."""
    group = get_object_or_404(ReportingGroup, pk=group_id)
    unit = _unit_or_404(group, unit_id)
    require(request.user, Action.VIEW_DMA, unit)
    return _overview(request, group, unit, _period(group, request.GET.get("period")))


def entity_overview(request, group_id, entity_id):
    """The DMA of one entity with its own DMA (step 84b)."""
    group = get_object_or_404(ReportingGroup, pk=group_id)
    entity = get_object_or_404(Entity, pk=entity_id, group=group)
    require(request.user, Action.VIEW_DMA, entity)
    return _overview(request, group, entity, _period(group, request.GET.get("period")))


def _units_overview(request, group, period):
    """A group with DMA scopes: the DMA of the group follows from its sub-holdings. Shows the shared thresholds and the
    state of each sub-holding DMA (step 85)."""
    from core.workflow import dma_scopes

    group_row = group_assessment(period) if period else None
    rows = []
    for unit in dma_scopes(group):
        row = assessment_for(unit, period) if period else None
        rows.append({
            "unit": unit,
            "assessment": row,
            "status": row.status if row else "none",
            "followers": [u.label for u in unit.dma_followers.order_by("name")],
            "url": reverse("materiality:overview_unit", args=[group.id, unit.id]) + (f"?period={period.id}" if period else ""),
        })
    for entity in group.entities.filter(own_dma=True).order_by("name"):  # step 84b
        row = MaterialityAssessment.objects.filter(period=period, entity=entity).first() if period else None
        rows.append({
            "unit": entity, "assessment": row, "status": row.status if row else "none", "followers": [],
            "url": reverse("materiality:overview_entity", args=[group.id, entity.id]) + (f"?period={period.id}" if period else ""),
        })
    context = {"group": group, "period": period, "periods": group.periods.order_by("-start_date"), "rows": rows,
               "group_row": group_row, "urls": _urls(group, period)}
    if period:
        context.update(_rights(request.user, group, period))
        context.update({"preview": services.derived_preview(period), "reason_form": ReasonForm(),
                        "missing": [label for label, a in services.required_parts(group, period) if a is None or not a.is_approved]})
        can_edit = bool(decide(request.user, Action.EDIT_DMA, group, period))
        locked = any(r["status"] == "approved" for r in rows)
        context.update({
            "can_edit": can_edit, "thresholds_locked": locked,
            "threshold_form": ThresholdForm(initial={
                "impact_threshold": group_row.impact_threshold if group_row else 3,
                "financial_threshold": group_row.financial_threshold if group_row else 3}),
        })
    return render(request, "materiality/overview_units.html", context)


def _overview(request, group, unit, period):
    target = unit or group
    if not period:
        assessment = None
    elif isinstance(unit, Entity):
        assessment = MaterialityAssessment.objects.filter(period=period, entity=unit).first()
    else:
        assessment = assessment_for(unit, period) if unit else group_assessment(period)
    context = {"group": group, "unit": unit, "period": period, "periods": group.periods.order_by("-start_date"),
               "assessment": assessment, "urls": _urls(group, period, unit)}
    if period:
        context.update(_rights(request.user, target, period))
    if assessment:
        topic_results = services.results(assessment)
        all_items = [r for topic in topic_results for r in topic.items]
        context.update(
            {
                "topics": topic_results,
                "material_count": sum(1 for r in all_items if r["material"]),
                "complete_count": sum(1 for r in all_items if r["complete"]),
                "total_count": len(all_items),
                "threshold_form": ThresholdForm(
                    initial={"impact_threshold": assessment.impact_threshold, "financial_threshold": assessment.financial_threshold}
                ),
                "entity_specific_form": EntitySpecificTopicForm(),
                "evidence_form": EvidenceForm(),
                "evidence": attachment_services.attachments_for(assessment),
                "reason_form": ReasonForm(),
                "problem_groups": _problem_groups(group, all_items) if request.GET.get("check") else [],
            }
        )
    return render(request, "materiality/overview.html", context)


def _problem_groups(group, rows):
    """After a click on Approve (step 51): each sub-topic that is not complete, with what is missing and a link."""
    groups = []
    for r in rows:
        item = r["item"]
        missing = [key for key, gap in [("dma.missing.impact", item.impact_score is None),
                                        ("dma.missing.financial", item.financial_score is None),
                                        ("dma.missing.justification", not item.justification.strip())] if gap]
        if missing:
            groups.append({"title": f"{item.code} {item.name}", "url": reverse("materiality:item_detail", args=[group.id, item.id]),
                           "items": [t(k) for k in missing]})
    return groups


@require_POST
def start(request, group_id, period_id, unit_id=None, entity_id=None):
    group = get_object_or_404(ReportingGroup, pk=group_id)
    unit = _node_or_404(group, unit_id, entity_id)
    period = get_object_or_404(ReportingPeriod, pk=period_id, group=group)
    require(request.user, Action.EDIT_DMA, unit or group, period)
    try:
        if isinstance(unit, Entity):
            services.start_assessment(request.user, group, period, entity=unit)
        else:
            services.start_assessment(request.user, group, period, unit)
        messages.success(request, t("dma.started"))
    except services.DMARuleError as exc:
        messages.error(request, t(str(exc)))
    return _back(group, period, unit)


def _overview_url(group, unit=None):
    if isinstance(unit, Entity):
        return reverse("materiality:overview_entity", args=[group.id, unit.id])
    if unit is not None:
        return reverse("materiality:overview_unit", args=[group.id, unit.id])
    return reverse("materiality:overview", args=[group.id])


def _back(group, period, unit=None):
    return redirect(f"{_overview_url(group, unit)}?period={period.id}")


@require_POST
def thresholds(request, group_id, period_id, unit_id=None, entity_id=None):
    """The thresholds are one pair for the whole group, so they are set on the group page only (step 85)."""
    group = get_object_or_404(ReportingGroup, pk=group_id)
    if unit_id is not None or entity_id is not None:
        require(request.user, Action.VIEW_DMA, _node_or_404(group, unit_id, entity_id))
        raise Http404
    period = get_object_or_404(ReportingPeriod, pk=period_id, group=group)
    require(request.user, Action.EDIT_DMA, group, period)
    form = ThresholdForm(data=request.POST)
    if form.is_valid():
        try:
            if uses_unit_dma(group):
                services.set_group_thresholds(request.user, group, period, form.cleaned_data["impact_threshold"],
                                              form.cleaned_data["financial_threshold"])
            else:
                row = group_assessment(period)
                if row is None:
                    raise Http404
                services.set_thresholds(request.user, row, form.cleaned_data["impact_threshold"], form.cleaned_data["financial_threshold"])
            messages.success(request, t("dma.thresholds_saved"))
            if wants_close(request):
                return redirect("administration:home", group_id=group.id)
        except services.DMARuleError as exc:
            messages.error(request, t(str(exc)))
    else:
        messages.error(request, t("dma.error.threshold_range"))
    return _back(group, period)


def _item_or_404(request, group_id, item_id, action):
    """A sub-topic of a DMA. The rights are asked first about the DMA's own target, so a missing item gives the same
    answer as one the user may not see (step 85)."""
    group = get_object_or_404(ReportingGroup, pk=group_id)
    item = (SubTopicAssessment.objects.select_related("assessment__period", "assessment__unit", "assessment__group",
                                                      "sub_topic__topic", "entity_specific_topic")
            .filter(pk=item_id, assessment__group=group).first())
    target = target_of(item.assessment) if item else group
    require(request.user, action, target, item.assessment.period if item and action != Action.VIEW_DMA else None)
    if item is None:
        raise Http404
    return group, item


def item_detail(request, group_id, item_id):
    group, item = _item_or_404(request, group_id, item_id, Action.VIEW_DMA)
    assessment, period = item.assessment, item.assessment.period
    target = target_of(assessment)
    rights = _rights(request.user, target, period)
    form = ItemForm(
        data=request.POST or None,
        initial={"impact_score": item.impact_score, "financial_score": item.financial_score, "justification": item.justification},
    )
    if request.method == "POST":
        require(request.user, Action.EDIT_DMA, target, period)
        if form.is_valid():
            try:
                services.assess_item(
                    request.user, item, form.cleaned_data["impact_score"], form.cleaned_data["financial_score"], form.cleaned_data["justification"]
                )
                messages.success(request, t("dma.item_saved"))
                return after_save(request, reverse("materiality:item_detail", args=[group.id, item.id]),
                                  f"{_overview_url(group, _node_of(assessment))}?period={period.id}")
            except services.DMARuleError as exc:
                form.add_error(None, t(str(exc)))
    return render(
        request,
        "materiality/item_detail.html",
        {
            "group": group,
            "unit": _node_of(assessment),
            "overview_url": _overview_url(group, _node_of(assessment)),
            "period": period,
            "assessment": assessment,
            "item": item,
            "material": services.item_is_material(item, assessment),
            "form": form,
            "iro_form": IROForm(),
            "scope_form": _scope_form(group, item, assessment=assessment),
            "scope_entities": _scope_names(group, item),
            "iros": item.iros.all(),
            "iro_help_fields": ("description", "iro_type", "actuality", "effect", "value_chain_location", "time_horizon"),
            "scale": services.scale_descriptions(),
            **rights,
        },
    )


@require_POST
def iro_add(request, group_id, item_id):
    group, item = _item_or_404(request, group_id, item_id, Action.EDIT_DMA)
    form = IROForm(data=request.POST)
    if form.is_valid():
        try:
            services.add_iro(request.user, item, **form.cleaned_data)
            messages.success(request, t("dma.iro.added"))
        except services.DMARuleError as exc:
            messages.error(request, t(str(exc)))
    else:
        messages.error(request, t("dma.iro.error.invalid"))
    return redirect("materiality:item_detail", group_id=group.id, item_id=item.id)


@require_POST
def iro_delete(request, group_id, iro_id):
    group = get_object_or_404(ReportingGroup, pk=group_id)
    iro = IRO.objects.select_related("item__assessment__period", "item__assessment__unit").filter(pk=iro_id, item__assessment__group=group).first()
    require(request.user, Action.EDIT_DMA, target_of(iro.item.assessment) if iro else group, iro.item.assessment.period if iro else None)
    if iro is None:
        raise Http404
    item_id = iro.item_id
    services.delete_iro(request.user, iro)
    messages.success(request, t("dma.iro.deleted"))
    return redirect("materiality:item_detail", group_id=group.id, item_id=item_id)


@require_POST
def entity_specific_add(request, group_id, period_id, unit_id=None, entity_id=None):
    group, period, assessment = _assessment_or_404(request, group_id, period_id, unit_id, Action.EDIT_DMA, entity_id)
    form = EntitySpecificTopicForm(data=request.POST)
    if form.is_valid():
        try:
            item = services.add_entity_specific_topic(request.user, assessment, form.cleaned_data["name"], form.cleaned_data["description"])
            messages.success(request, t("dma.entity_specific.added"))
            return redirect("materiality:item_detail", group_id=group.id, item_id=item.id)
        except services.DMARuleError as exc:
            messages.error(request, t(str(exc)))
    else:
        messages.error(request, t("dma.error.entity_specific_fields"))
    return _back(group, period, _node_of(assessment))


@require_POST
def evidence_add(request, group_id, period_id, unit_id=None, entity_id=None):
    group, period, assessment = _assessment_or_404(request, group_id, period_id, unit_id, Action.EDIT_DMA, entity_id)
    form = EvidenceForm(data=request.POST, files=request.FILES)
    if form.is_valid():
        try:
            attachment_services.store_group_attachment(request.user, group, period, form.cleaned_data["file"], assessment)
            messages.success(request, t("dma.evidence_added"))
        except attachment_services.AttachmentTooLarge as exc:
            messages.error(request, t(str(exc)))
    else:
        messages.error(request, t("dma.error.evidence_missing"))
    return _back(group, period, _node_of(assessment))


@require_POST
def evidence_delete(request, group_id, attachment_id):
    group = get_object_or_404(ReportingGroup, pk=group_id)
    attachment = Attachment.objects.filter(pk=attachment_id, group=group, entity__isnull=True).first()
    linked = attachment_services._linked_object(attachment) if attachment else None
    unit = getattr(linked, "unit", None) or getattr(linked, "entity", None)
    require(request.user, Action.EDIT_DMA, unit or group, attachment.period if attachment else None)
    if attachment is None:
        raise Http404
    period = attachment.period
    attachment_services.delete_attachment(request.user, attachment)
    messages.success(request, t("dma.evidence_deleted"))
    return _back(group, period, unit)


def _result_assessment(request, group_id, period_id, unit_id=None, entity_id=None):
    return _assessment_or_404(request, group_id, period_id, unit_id, Action.VIEW_DMA, entity_id)


def result(request, group_id, period_id, unit_id=None, entity_id=None):
    from . import report

    group, period, assessment = _result_assessment(request, group_id, period_id, unit_id, entity_id)
    topics = report.topics(assessment)
    return render(
        request,
        "materiality/result.html",
        {
            "group": group,
            "unit": _node_of(assessment),
            "urls": _urls(group, period, _node_of(assessment)),
            "period": period,
            "assessment": assessment,
            "topics": topics,
            "material_count": sum(1 for tp in topics for r in tp["rows"] if r.material),
            "matrix": services.matrix(assessment),
        },
    )


XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _download(request, group_id, period_id, kind, unit_id=None, entity_id=None):
    """Excel or Word of the results (step 61). Group roles that may read the DMA; every download is in the audit trail."""
    from django.http import HttpResponse
    from django.utils.text import slugify

    from audit.models import AuditAction
    from audit.services import record

    from . import report

    group, period, assessment = _result_assessment(request, group_id, period_id, unit_id, entity_id)
    content = report.xlsx(assessment) if kind == "xlsx" else report.docx(assessment)
    record(AuditAction.EXPORT, actor=request.user, obj=assessment, new={"export": f"dma_result_{kind}", "period": period.name})
    response = HttpResponse(content, content_type=XLSX if kind == "xlsx" else DOCX)
    response["Content-Disposition"] = f'attachment; filename="{slugify(f"{group.name} {period.name}")}-double-materiality.{kind}"'
    return response


def result_xlsx(request, group_id, period_id, unit_id=None, entity_id=None):
    return _download(request, group_id, period_id, "xlsx", unit_id, entity_id)


def result_docx(request, group_id, period_id, unit_id=None, entity_id=None):
    return _download(request, group_id, period_id, "docx", unit_id, entity_id)


@require_POST
def approve(request, group_id, period_id, unit_id=None, entity_id=None):
    group, period, assessment = _assessment_or_404(request, group_id, period_id, unit_id, Action.APPROVE_DMA, entity_id)
    try:
        services.approve(request.user, assessment)
        messages.success(request, t("dma.approved"))
    except services.DMARuleError as exc:
        messages.error(request, t(str(exc)))
        return redirect(f"{_overview_url(group, _node_of(assessment))}?period={period.id}&check=1#approval")
    return _back(group, period, _node_of(assessment))


@require_POST
def reopen(request, group_id, period_id, unit_id=None, entity_id=None):
    group, period, assessment = _assessment_or_404(request, group_id, period_id, unit_id, Action.REOPEN_DMA, entity_id)
    form = ReasonForm(data=request.POST)
    if not form.is_valid():
        messages.error(request, t("submission.error.reason_required"))
        return _back(group, period, _node_of(assessment))
    services.reopen(request.user, assessment, form.cleaned_data["reason"])
    messages.success(request, t("dma.reopened"))
    return _back(group, period, _node_of(assessment))


def _scope_form(group, item, data=None, assessment=None):
    initial = {
        "applies_to": "all" if item.applies_to_all else "selected",
        "units": list(item.applies_to_units.all()),
        "entities": list(item.applies_to_entities.all()),
    }
    chosen = assessment or item.assessment
    return ScopeForm(group, data=data, initial=initial, unit=chosen.unit, entity=chosen.entity)


def _scope_names(group, item):
    """Names of the entities the choice covers today, for the side panel."""
    ids = services.scope_entity_ids(group, services.scope_of(item))
    return list(group.entities.filter(id__in=ids).order_by("name").values_list("name", flat=True))


@require_POST
def item_scope(request, group_id, item_id):
    group, item = _item_or_404(request, group_id, item_id, Action.EDIT_DMA)
    form = _scope_form(group, item, data=request.POST)
    if form.is_valid():
        try:
            services.set_scope(
                request.user, item, form.cleaned_data["applies_to"] == "all", form.cleaned_data["units"], form.cleaned_data["entities"]
            )
            messages.success(request, t("dma.scope.saved"))
            return after_save(request, reverse("materiality:item_detail", args=[group.id, item.id]),
                              f"{_overview_url(group)}?period={item.assessment.period_id}")
        except services.DMARuleError as exc:
            messages.error(request, t(str(exc)))
    else:
        messages.error(request, t("dma.scope.error.empty"))
    return redirect("materiality:item_detail", group_id=group.id, item_id=item.id)
