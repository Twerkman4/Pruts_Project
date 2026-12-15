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
from tenancy.models import PeriodStatus, ReportingGroup, ReportingPeriod

from . import services
from .forms import EntitySpecificTopicForm, EvidenceForm, IROForm, ItemForm, ScopeForm, ThresholdForm
from .models import IRO, MaterialityAssessment, SubTopicAssessment


def _period(group, period_id=None):
    periods = group.periods.order_by("-start_date")
    if period_id:
        return get_object_or_404(periods, pk=period_id)
    return current_period(group) or periods.first()  # the period of the top bar (SPEC 8)


def _assessment_or_404(group_id, period_id):
    group = get_object_or_404(ReportingGroup, pk=group_id)
    period = get_object_or_404(ReportingPeriod, pk=period_id, group=group)
    return group, period, get_object_or_404(MaterialityAssessment, period=period)


def _rights(user, group, period):
    return {
        "can_edit": bool(decide(user, Action.EDIT_DMA, group, period)),
        "can_approve": bool(decide(user, Action.APPROVE_DMA, group, period)),
        "can_reopen": bool(decide(user, Action.REOPEN_DMA, group, period)),
    }


def overview(request, group_id):
    group = get_object_or_404(ReportingGroup, pk=group_id)
    require(request.user, Action.VIEW_DMA, group)
    period = _period(group, request.GET.get("period"))
    assessment = MaterialityAssessment.objects.filter(period=period).first() if period else None
    context = {"group": group, "period": period, "periods": group.periods.order_by("-start_date"), "assessment": assessment}
    if period:
        context.update(_rights(request.user, group, period))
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
def start(request, group_id, period_id):
    group = get_object_or_404(ReportingGroup, pk=group_id)
    period = get_object_or_404(ReportingPeriod, pk=period_id, group=group)
    require(request.user, Action.EDIT_DMA, group, period)
    try:
        services.start_assessment(request.user, group, period)
        messages.success(request, t("dma.started"))
    except services.DMARuleError as exc:
        messages.error(request, t(str(exc)))
    return redirect(f"{_overview_url(group)}?period={period.id}")


def _overview_url(group):
    return reverse("materiality:overview", args=[group.id])


def _back(group, period):
    return redirect(f"{_overview_url(group)}?period={period.id}")


@require_POST
def thresholds(request, group_id, period_id):
    group, period, assessment = _assessment_or_404(group_id, period_id)
    require(request.user, Action.EDIT_DMA, group, period)
    form = ThresholdForm(data=request.POST)
    if form.is_valid():
        try:
            services.set_thresholds(request.user, assessment, form.cleaned_data["impact_threshold"], form.cleaned_data["financial_threshold"])
            messages.success(request, t("dma.thresholds_saved"))
            if wants_close(request):
                return redirect("administration:home", group_id=group.id)
        except services.DMARuleError as exc:
            messages.error(request, t(str(exc)))
    else:
        messages.error(request, t("dma.error.threshold_range"))
    return _back(group, period)


def item_detail(request, group_id, item_id):
    group = get_object_or_404(ReportingGroup, pk=group_id)
    require(request.user, Action.VIEW_DMA, group)
    item = get_object_or_404(
        SubTopicAssessment.objects.select_related("assessment__period", "sub_topic__topic", "entity_specific_topic"),
        pk=item_id,
        assessment__group=group,
    )
    assessment, period = item.assessment, item.assessment.period
    rights = _rights(request.user, group, period)
    form = ItemForm(
        data=request.POST or None,
        initial={"impact_score": item.impact_score, "financial_score": item.financial_score, "justification": item.justification},
    )
    if request.method == "POST":
        require(request.user, Action.EDIT_DMA, group, period)
        if form.is_valid():
            try:
                services.assess_item(
                    request.user, item, form.cleaned_data["impact_score"], form.cleaned_data["financial_score"], form.cleaned_data["justification"]
                )
                messages.success(request, t("dma.item_saved"))
                return after_save(request, reverse("materiality:item_detail", args=[group.id, item.id]),
                                  f"{_overview_url(group)}?period={period.id}")
            except services.DMARuleError as exc:
                form.add_error(None, t(str(exc)))
    return render(
        request,
        "materiality/item_detail.html",
        {
            "group": group,
            "period": period,
            "assessment": assessment,
            "item": item,
            "material": services.item_is_material(item, assessment),
            "form": form,
            "iro_form": IROForm(),
            "scope_form": _scope_form(group, item),
            "scope_entities": _scope_names(group, item),
            "iros": item.iros.all(),
            "iro_help_fields": ("description", "iro_type", "actuality", "effect", "value_chain_location", "time_horizon"),
            "scale": services.scale_descriptions(),
            **rights,
        },
    )


@require_POST
def iro_add(request, group_id, item_id):
    group = get_object_or_404(ReportingGroup, pk=group_id)
    item = get_object_or_404(SubTopicAssessment.objects.select_related("assessment__period"), pk=item_id, assessment__group=group)
    require(request.user, Action.EDIT_DMA, group, item.assessment.period)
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
    iro = get_object_or_404(IRO.objects.select_related("item__assessment__period"), pk=iro_id, item__assessment__group=group)
    require(request.user, Action.EDIT_DMA, group, iro.item.assessment.period)
    item_id = iro.item_id
    services.delete_iro(request.user, iro)
    messages.success(request, t("dma.iro.deleted"))
    return redirect("materiality:item_detail", group_id=group.id, item_id=item_id)


@require_POST
def entity_specific_add(request, group_id, period_id):
    group, period, assessment = _assessment_or_404(group_id, period_id)
    require(request.user, Action.EDIT_DMA, group, period)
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
    return _back(group, period)


@require_POST
def evidence_add(request, group_id, period_id):
    group, period, assessment = _assessment_or_404(group_id, period_id)
    require(request.user, Action.EDIT_DMA, group, period)
    form = EvidenceForm(data=request.POST, files=request.FILES)
    if form.is_valid():
        try:
            attachment_services.store_group_attachment(request.user, group, period, form.cleaned_data["file"], assessment)
            messages.success(request, t("dma.evidence_added"))
        except attachment_services.AttachmentTooLarge as exc:
            messages.error(request, t(str(exc)))
    else:
        messages.error(request, t("dma.error.evidence_missing"))
    return _back(group, period)


@require_POST
def evidence_delete(request, group_id, attachment_id):
    group = get_object_or_404(ReportingGroup, pk=group_id)
    attachment = get_object_or_404(Attachment, pk=attachment_id, group=group, entity__isnull=True)
    require(request.user, Action.EDIT_DMA, group, attachment.period)
    period = attachment.period
    attachment_services.delete_attachment(request.user, attachment)
    messages.success(request, t("dma.evidence_deleted"))
    return _back(group, period)


def _result_assessment(request, group_id, period_id):
    group = get_object_or_404(ReportingGroup, pk=group_id)
    require(request.user, Action.VIEW_DMA, group)
    period = get_object_or_404(ReportingPeriod, pk=period_id, group=group)
    return group, period, get_object_or_404(MaterialityAssessment, period=period)


def result(request, group_id, period_id):
    from . import report

    group, period, assessment = _result_assessment(request, group_id, period_id)
    topics = report.topics(assessment)
    return render(
        request,
        "materiality/result.html",
        {
            "group": group,
            "period": period,
            "assessment": assessment,
            "topics": topics,
            "material_count": sum(1 for tp in topics for r in tp["rows"] if r.material),
            "matrix": services.matrix(assessment),
        },
    )


XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _download(request, group_id, period_id, kind):
    """Excel or Word of the results (step 61). Group roles that may read the DMA; every download is in the audit trail."""
    from django.http import HttpResponse
    from django.utils.text import slugify

    from audit.models import AuditAction
    from audit.services import record

    from . import report

    group, period, assessment = _result_assessment(request, group_id, period_id)
    content = report.xlsx(assessment) if kind == "xlsx" else report.docx(assessment)
    record(AuditAction.EXPORT, actor=request.user, obj=assessment, new={"export": f"dma_result_{kind}", "period": period.name})
    response = HttpResponse(content, content_type=XLSX if kind == "xlsx" else DOCX)
    response["Content-Disposition"] = f'attachment; filename="{slugify(f"{group.name} {period.name}")}-double-materiality.{kind}"'
    return response


def result_xlsx(request, group_id, period_id):
    return _download(request, group_id, period_id, "xlsx")


def result_docx(request, group_id, period_id):
    return _download(request, group_id, period_id, "docx")


@require_POST
def approve(request, group_id, period_id):
    group, period, assessment = _assessment_or_404(group_id, period_id)
    require(request.user, Action.APPROVE_DMA, group, period)
    try:
        services.approve(request.user, assessment)
        messages.success(request, t("dma.approved"))
    except services.DMARuleError as exc:
        messages.error(request, t(str(exc)))
        return redirect(f"{_overview_url(group)}?period={period.id}&check=1#approval")
    return _back(group, period)


@require_POST
def reopen(request, group_id, period_id):
    group, period, assessment = _assessment_or_404(group_id, period_id)
    require(request.user, Action.REOPEN_DMA, group, period)
    form = ReasonForm(data=request.POST)
    if not form.is_valid():
        messages.error(request, t("submission.error.reason_required"))
        return _back(group, period)
    services.reopen(request.user, assessment, form.cleaned_data["reason"])
    messages.success(request, t("dma.reopened"))
    return _back(group, period)


def _scope_form(group, item, data=None):
    initial = {
        "applies_to": "all" if item.applies_to_all else "selected",
        "units": list(item.applies_to_units.all()),
        "entities": list(item.applies_to_entities.all()),
    }
    return ScopeForm(group, data=data, initial=initial)


def _scope_names(group, item):
    """Names of the entities the choice covers today, for the side panel."""
    ids = services.scope_entity_ids(group, services.scope_of(item))
    return list(group.entities.filter(id__in=ids).order_by("name").values_list("name", flat=True))


@require_POST
def item_scope(request, group_id, item_id):
    group = get_object_or_404(ReportingGroup, pk=group_id)
    item = get_object_or_404(SubTopicAssessment.objects.select_related("assessment__period"), pk=item_id, assessment__group=group)
    require(request.user, Action.EDIT_DMA, group, item.assessment.period)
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
