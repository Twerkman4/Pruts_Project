"""Data request screens (SPEC 5.3). Every view asks the central access policy; services check again before changing anything."""

from django.contrib import messages
from django.contrib.contenttypes.models import ContentType
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from access.policy import Action, current_period, decide, entered_for_entity_note, require
from attachments import services as attachment_services
from attachments.models import Attachment
from core.saving import after_save
from core.status import entity_lifecycle
from core.texts import t
from tenancy.models import Entity, ReportingGroup

from .kinds import keys_of as kind_keys_of
from . import grid, services
from .forms import AnswerForm, EvidenceForm, SiteForm, StartRequestForm
from .models import Answer, AnswerLabel, AnswerType, Level, RequestedQuestion, Site


def _group_url(group):
    return redirect("datarequests:overview", group_id=group.id)


def _entity_url(entity):
    return redirect("submissions:entity_detail", entity_id=entity.id)


# Group ---------------------------------------------------------------------------------------------

def overview(request, group_id):
    group = get_object_or_404(ReportingGroup, pk=group_id)
    require(request.user, Action.VIEW_GROUP, group)
    period = current_period(group)
    data_request = services.request_for(period)
    from materiality.models import MaterialityAssessment

    assessment = MaterialityAssessment.objects.filter(period=period, unit__isnull=True, entity__isnull=True).first() if period else None
    context = {
        "group": group,
        "period": period,
        "assessment": assessment,
        "data_request": data_request,
        "can_manage": bool(decide(request.user, Action.MANAGE_DATA_REQUEST, group)) and period is not None,
        "start_form": StartRequestForm(),
    }
    if data_request:
        from django.utils import timezone

        from scope3 import services as scope3_services
        from submissions import services as submissions
        from tenancy.structure import entity_ids_in_units

        active = list(group.entities.filter(is_active=True).order_by("name"))
        codes_per_entity = {e.id: services.codes_for_entity(data_request, e) for e in active}
        units = list(group.units.order_by("name"))
        unit_id = request.GET.get("unit", "")
        shown = active
        if unit_id.isdigit():
            ids = entity_ids_in_units(group, [int(unit_id)])
            shown = [e for e in active if e.id in ids]
        # Progress matrix (step 36): one row per entity, one cell per theme, the same counts as the start page.
        progress, themes = [], []
        for entity in shown:
            statuses = services.entity_status(data_request, entity)
            cells = {p.theme: p for p in submissions.progress(data_request, entity, period, statuses)}
            for theme in cells:
                if theme not in themes:
                    themes.append(theme)
            progress.append({
                "entity": entity, "cells": cells, "lifecycle": entity_lifecycle(entity, period, statuses),
                "evidence_missing": sum(s.evidence_missing for s in statuses),
                "scope3": "E1" in cells, "scope3_submitted": scope3_services.get_submission(entity, period).is_locked,
            })
        themes.sort(key=grid.topic_order)
        for row in progress:
            row["columns"] = [(theme, row["cells"].get(theme)) for theme in themes]
        own = {s.unit_id: s for s in data_request.schedules.all()}
        schedule_rows = [{"unit": u, "own": own.get(u.id)} for u in units]
        context.update({
            "themes": themes, "units": units, "unit_id": unit_id, "schedule_rows": schedule_rows,
            "deadline": submissions.days_to_deadline(data_request.deadline, timezone.localdate()),
        })
        requested = []
        for rq in data_request.requested_questions.select_related("question"):
            names = [e.name for e in active if services.applies_to_entity(rq, codes_per_entity[e.id])]
            requested.append({"rq": rq, "applies_to_all": len(names) == len(active), "names": names})
        context.update(
            {
                "progress": progress,
                "requested": requested,
                "needs_update": services.needs_update(data_request),
            }
        )
    return render(request, "datarequests/overview.html", context)


@require_POST
def start(request, group_id):
    group = get_object_or_404(ReportingGroup, pk=group_id)
    require(request.user, Action.MANAGE_DATA_REQUEST, group)
    period = current_period(group)
    form = StartRequestForm(data=request.POST)
    if period is None:
        messages.error(request, t("datarequest.error.no_period"))
    elif not form.is_valid():
        messages.error(request, t("datarequest.error.deadline_required"))
    else:
        try:
            services.start_request(request.user, group, period, form.cleaned_data["deadline"])
            messages.success(request, t("datarequest.started"))
        except services.DataRequestError as exc:
            messages.error(request, t(str(exc)))
    return _group_url(group)


@require_POST
def schedule_save(request, group_id):
    """One form for all sub-consolidations: fields opens-<id> and deadline-<id>. Only changed rows are saved."""
    from django.db import transaction
    from django.utils.dateparse import parse_date

    group = get_object_or_404(ReportingGroup, pk=group_id)
    require(request.user, Action.MANAGE_DATA_REQUEST, group)
    data_request = services.current_request(group)
    if data_request is None:
        raise Http404
    try:
        with transaction.atomic():
            for unit in group.units.all():
                opens_on = request.POST.get(f"opens-{unit.id}", "").strip()
                deadline = request.POST.get(f"deadline-{unit.id}", "").strip()
                opens_date, deadline_date = parse_date(opens_on) if opens_on else None, parse_date(deadline) if deadline else None
                if (opens_on and opens_date is None) or (deadline and deadline_date is None):
                    raise services.DataRequestError("datarequest.error.date_invalid")
                services.set_schedule(request.user, data_request, unit, opens_date, deadline_date)
        messages.success(request, t("datarequest.schedule_saved"))
    except services.DataRequestError as exc:
        messages.error(request, t(str(exc)))
    return _group_url(group)


@require_POST
def update(request, group_id):
    group = get_object_or_404(ReportingGroup, pk=group_id)
    require(request.user, Action.MANAGE_DATA_REQUEST, group)
    data_request = services.current_request(group)
    if data_request is None:
        raise Http404
    try:
        services.update_request(request.user, data_request)
        messages.success(request, t("datarequest.updated"))
    except services.DataRequestError as exc:
        messages.error(request, t(str(exc)))
    return _group_url(group)


# Entity --------------------------------------------------------------------------------------------

def _entity_and_request(user, entity_id, action=Action.VIEW_ENTITY_DATA):
    entity = get_object_or_404(Entity.objects.select_related("group"), pk=entity_id)
    require(user, action, entity)
    data_request = services.current_request(entity.group)
    if data_request is None:
        raise Http404
    return entity, data_request


def _review_context(user, entity, period, items):
    """Open review comments per item, and whether the user may comment (SPEC 5.4)."""
    from review.services import open_counts

    counts = open_counts(entity, period)
    for kind, item in items:
        item.open_comments = counts.get((kind, item.id), 0)
        item.review_target = f"{kind}:{item.id}"
    return {"can_comment": bool(decide(user, Action.COMMENT, entity, period))}


def _sub_topics(codes):
    from materiality.models import SubTopic

    names = dict(SubTopic.objects.filter(code__in=codes).values_list("code", "name"))
    return [(code, names.get(code, "")) for code in codes]


def question(request, entity_id, rq_id, site_id=None):
    entity, data_request = _entity_and_request(request.user, entity_id)
    rq = get_object_or_404(RequestedQuestion.objects.select_related("question"), pk=rq_id, request=data_request)
    if not services.applies_to_entity(rq, services.codes_for_entity(data_request, entity)):
        raise Http404  # the sub-topics behind this question do not apply to this entity (SPEC 5.2)
    from .conditions import condition_met

    if not condition_met(rq.question, data_request):
        raise Http404  # the group has not switched this question on (step 27)
    q = rq.question
    period = data_request.period
    theme = services.theme_of(q)
    can_edit = bool(decide(request.user, Action.EDIT_ENTITY_DATA, entity, period, theme=theme)) and rq.is_required
    context = {
        "entity": entity,
        "data_request": data_request,
        "rq": rq,
        "question": q,
        "sub_topics": _sub_topics(q.sub_topic_codes),
        "can_edit": can_edit,
    }
    if q.answer_type == AnswerType.SITES:
        context.update({"sites": entity.sites.all(), "site_form": SiteForm()})
        return render(request, "datarequests/sites.html", context)

    site = None
    if q.level == Level.SITE:
        if site_id is None:
            raise Http404
        site = get_object_or_404(Site, pk=site_id, entity=entity)
    elif site_id is not None:
        raise Http404

    form = AnswerForm(data=request.POST or None, question=q, kind_keys=kind_keys_of(q, data_request))
    if request.method == "POST":
        require(request.user, Action.EDIT_ENTITY_DATA, entity, period, theme=theme)
        if form.is_valid():
            data = form.cleaned_data
            try:
                services.save_answer(
                    request.user,
                    entity,
                    rq,
                    site=site,
                    kind=data.get("kind", ""),
                    value=data.get("value"),
                    text=data.get("text", ""),
                    label=data["label"],
                    reason=data.get("reason", ""),
                )
                messages.success(request, t("answer.saved"))
                return after_save(request, request.path, reverse("submissions:entity_detail", args=[entity.id]))
            except services.DataRequestError as exc:
                form.add_error(None, t(str(exc)))
    answers = Answer.objects.filter(requested_question=rq, entity=entity, site=site).order_by("kind", "id")
    answer_type = ContentType.objects.get_for_model(Answer)
    evidence = {}
    for a in Attachment.objects.filter(linked_type=answer_type, linked_id__in=[str(a.id) for a in answers]).order_by("id"):
        evidence.setdefault(a.linked_id, []).append(a)
    context.update(
        {
            "site": site,
            "form": form,
            "evidence_form": EvidenceForm(),
            "answers": [(a, evidence.get(str(a.id), [])) for a in answers],
            **_review_context(request.user, entity, period, [("answer", a) for a in answers]),
            "history": _history(request.user, entity, list(answers) + [f for files in evidence.values() for f in files]),
        }
    )
    return render(request, "datarequests/question.html", context)


def _history(user, entity, objects):
    """Audit entries for the side panel. Only roles that may read the audit log see them (SPEC 4); else None."""
    from audit.services import history

    if not decide(user, Action.VIEW_AUDIT_LOG, entity.group):
        return None
    return history(entity.group.tenant, objects)


def _back_to_question(answer):
    rq = answer.requested_question
    if answer.site_id:
        return redirect("datarequests:question_site", entity_id=answer.entity_id, rq_id=rq.id, site_id=answer.site_id)
    return redirect("datarequests:question", entity_id=answer.entity_id, rq_id=rq.id)


@require_POST
def answer_delete(request, answer_id):
    answer = get_object_or_404(Answer.objects.select_related("entity__group", "requested_question__request__period"), pk=answer_id)
    require(request.user, Action.EDIT_ENTITY_DATA, answer.entity, answer.requested_question.request.period,
            theme=services.theme_of(answer.requested_question.question))
    back = _back_to_question(answer)
    try:
        services.delete_answer(request.user, answer)
        messages.success(request, t("answer.deleted"))
    except services.DataRequestError as exc:
        messages.error(request, t(str(exc)))
    return back


@require_POST
def evidence_add(request, answer_id):
    answer = get_object_or_404(Answer.objects.select_related("entity__group", "requested_question__request__period"), pk=answer_id)
    period = answer.requested_question.request.period
    require(request.user, Action.EDIT_ENTITY_DATA, answer.entity, period, theme=services.theme_of(answer.requested_question.question))
    form = EvidenceForm(data=request.POST, files=request.FILES)
    if form.is_valid():
        try:
            attachment_services.store_attachment(request.user, answer.entity, form.cleaned_data["file"], period=period, linked=answer)
            messages.success(request, t("answer.evidence_added"))
        except attachment_services.AttachmentTooLarge as exc:
            messages.error(request, t(str(exc)))
    else:
        messages.error(request, t("answer.error.evidence_missing"))
    back = request.POST.get("next", "")
    if back and url_has_allowed_host_and_scheme(back, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return redirect(back)  # the help panel of the grid (step 33)
    return _back_to_question(answer)


@require_POST
def evidence_delete(request, attachment_id):
    attachment = get_object_or_404(
        Attachment.objects.select_related("entity__group", "period"),
        pk=attachment_id,
        linked_type=ContentType.objects.get_for_model(Answer),
    )
    if attachment.entity is None:
        raise Http404
    answer = get_object_or_404(Answer.objects.select_related("requested_question__question"), pk=attachment.linked_id, entity=attachment.entity)
    require(request.user, Action.EDIT_ENTITY_DATA, attachment.entity, attachment.period, theme=services.theme_of(answer.requested_question.question))
    attachment_services.delete_attachment(request.user, attachment)
    messages.success(request, t("answer.evidence_deleted"))
    return _back_to_question(answer)


def _answer_evidence(attachment_id):
    """An evidence file of an entity answer, with its answer. 404 for any other file (group evidence, DMA minutes)."""
    attachment = get_object_or_404(
        Attachment.objects.select_related("entity__group", "period"),
        pk=attachment_id,
        linked_type=ContentType.objects.get_for_model(Answer),
        entity__isnull=False,
    )
    answer = get_object_or_404(Answer.objects.select_related("requested_question__question"), pk=attachment.linked_id,
                               entity=attachment.entity)
    return attachment, answer


def evidence_file(request, attachment_id):
    """Open an evidence file of a row (step 64). Everyone who may read the entity's data, nobody else; logged."""
    from django.core.files.storage import default_storage
    from django.http import FileResponse

    from audit.models import AuditAction
    from audit.services import record

    attachment, answer = _answer_evidence(attachment_id)
    require(request.user, Action.VIEW_ENTITY_DATA, attachment.entity, attachment.period)
    record(AuditAction.EXPORT, actor=request.user, obj=attachment, new={"name": attachment.original_name, "evidence": "opened"})
    return FileResponse(default_storage.open(attachment.storage_key, "rb"), as_attachment=True, filename=attachment.original_name)


@require_POST
def evidence_replace(request, attachment_id):
    """Replace an evidence file of a row by a new one (step 64): the new file is stored, the old one removed, both in
    the audit trail. Only while the theme is open, like adding and deleting."""
    from django.db import transaction

    attachment, answer = _answer_evidence(attachment_id)
    require(request.user, Action.EDIT_ENTITY_DATA, attachment.entity, attachment.period,
            theme=services.theme_of(answer.requested_question.question))
    form = EvidenceForm(data=request.POST, files=request.FILES)
    if not form.is_valid():
        messages.error(request, t("answer.error.evidence_missing"))
    else:
        try:
            with transaction.atomic():
                attachment_services.store_attachment(request.user, answer.entity, form.cleaned_data["file"],
                                                     period=attachment.period, linked=answer)
                attachment_services.delete_attachment(request.user, attachment)
            messages.success(request, t("answer.evidence_replaced"))
        except attachment_services.AttachmentTooLarge as exc:
            messages.error(request, t(str(exc)))
    back = request.POST.get("next", "")
    if back and url_has_allowed_host_and_scheme(back, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return redirect(back)
    return _back_to_question(answer)


@require_POST
def site_add(request, entity_id):
    entity = get_object_or_404(Entity.objects.select_related("group"), pk=entity_id)
    require(request.user, Action.EDIT_ENTITY_DATA, entity)
    form = SiteForm(data=request.POST)
    if form.is_valid():
        data = form.cleaned_data
        try:
            services.add_site(request.user, entity, data["name"], data["site_type"], data["country"])
            messages.success(request, t("site.added"))
        except services.DataRequestError as exc:
            messages.error(request, t(str(exc)))
    else:
        messages.error(request, t("site.error.form"))
    return _sites_page(entity)


@require_POST
def site_toggle(request, site_id):
    site = get_object_or_404(Site.objects.select_related("entity__group"), pk=site_id)
    require(request.user, Action.EDIT_ENTITY_DATA, site.entity)
    services.update_site(request.user, site, is_active=not site.is_active)
    messages.success(request, t("site.activated" if site.is_active else "site.deactivated"))
    return _sites_page(site.entity)


def _sites_page(entity):
    data_request = services.current_request(entity.group)
    if data_request is not None:
        rq = data_request.requested_questions.filter(question__answer_type=AnswerType.SITES).first()
        if rq is not None:
            return redirect("datarequests:question", entity_id=entity.id, rq_id=rq.id)
    return _entity_url(entity)


# Input grid per topic (SPEC 5.3, step 10) --------------------------------------------------------------

def _factor_text(value):
    """The emission factor with all its digits, in the notation of the user, so that the formula reads in one notation."""
    if value is None:
        return ""
    exact = value.normalize()
    places = max(-exact.as_tuple().exponent, 0)
    from calculations.views import fmt

    return fmt(exact, places)


GRID_PLACES = 2  # step 72: MWh and t CO2e in the grid with two decimals, in the user's notation (display only)


def _preview_cells(user, entity, sections):
    """Calculate: run the engine on this entity's current answers and put the lines next to their rows. Not stored."""
    from calculations import services as calc_services
    from calculations.views import NOT_DELIVERED, SPECIAL_SOURCES, fmt

    preview = calc_services.preview_entity(user, entity)
    by_answer = {}
    for line in preview["lines"]:
        by_answer.setdefault(line.answer_id, []).append(
            {
                "line": line,
                "tonnes": fmt(line.kg_co2e / 1000, GRID_PLACES) if line.kg_co2e is not None else "",
                "tonnes_detail": fmt(line.kg_co2e / 1000) if line.kg_co2e is not None else "",  # in the formula tooltip
                "quantity": fmt(line.quantity),  # step 56: the formula quantity x factor = result, shown per row
                "factor": _factor_text(line.factor_value),
                "source": t(f"calc.source.{line.factor_source}") if line.factor_source in SPECIAL_SOURCES else line.factor_source,
                "special": line.factor_source in SPECIAL_SOURCES,  # other sources are listed once under the preview
            }
        )
    mwh = {e.answer_id: e.mwh for e in preview["energy"] if e.mwh is not None}
    for section in sections:
        for row in section.rows:
            row.preview = by_answer.get(row.answer.id, []) if row.answer else []
            row.mwh = fmt(mwh[row.answer.id], GRID_PLACES) if row.answer and row.answer.id in mwh else ""
    s = preview["summary"]
    from calculations.views import _biogenic_view

    return {
        "biogenic": _biogenic_view(preview["biogenic_summary"]),
        **{k: fmt(s["tonnes"][k]) if s["lines"][k] else NOT_DELIVERED for k in ("scope1", "scope2_location", "scope2_market")},
        "missing": s["missing"],
        "libraries": preview["libraries"],
    }


def topic_grid(request, entity_id, topic):
    entity, data_request = _entity_and_request(request.user, entity_id)
    topics = grid.topics_for(data_request, entity)
    if topic not in topics:
        raise Http404
    period = data_request.period
    sections = grid.build(data_request, entity, topic)
    for section in sections:  # each theme has its own lock; the profile is locked while any theme is submitted (step 32)
        section.editable = bool(decide(request.user, Action.EDIT_ENTITY_DATA, entity, period, theme=section.topic))
    can_edit = any(s.editable for s in sections)
    previous_period = grid.add_previous(request.user, entity, period, sections)
    preview = None
    if request.method == "POST":
        require(request.user, Action.EDIT_ENTITY_DATA, entity, period, theme=topic)
        try:
            changed = grid.save(request.user, entity, data_request, sections, request.POST)
            if changed:
                messages.success(request, t("grid.saved", count=changed))
            if request.POST.get("action") == "close":  # Save and close (step 51)
                return redirect("submissions:entity_detail", entity_id=entity.id)
            return redirect(request.path)
        except grid.GridError:
            messages.error(request, t("grid.error.not_saved"))
    # Step 70: Save also calculates. The grid shows what the tool calculates from the saved values (never from typed,
    # unsaved cells): MWh and t CO2e per E1 row, and the summary of the theme. Nothing here is stored.
    calculated = {}
    if topic == "E1":
        from calculations.services import CalculationError

        try:
            preview = _preview_cells(request.user, entity, sections)
        except CalculationError as exc:
            messages.error(request, t(str(exc)))
    elif topic in ("S1", "E5"):
        from calculations import views as calc_views

        context_of = calc_views._workforce_context if topic == "S1" else calc_views._waste_context
        calculated, _ = context_of([entity], period)
        calculated["summary"] = "calculations/_workforce_summary.html" if topic == "S1" else "calculations/_waste_summary.html"
    context = {
        "entity": entity,
        "data_request": data_request,
        "topic": topic,
        "topics": topics,
        "sections": sections,
        "can_edit": can_edit,
        "labels": AnswerLabel.values,
        "preview": preview,
        "calculated": calculated,
        "previous_period": previous_period,
        "colspan": 6 + (2 if preview else 0) + (1 if previous_period else 0),
        # Step 72: empty cells after the Value column of a line without inputs there (text line, subtotal, question
        # heading), so every column line runs through; and the span of the group fields (Value up to Data quality).
        # Step 75: the Unit column after Value counts as a tail cell of such a line.
        "tail_cells": range(3 + (2 if preview else 0) + (1 if previous_period else 0)),
        "tail_cells_after_unit": range(2 + (2 if preview else 0) + (1 if previous_period else 0)),
        "after_check": range(2 if preview else 0),
        "foot_span": 3 + (1 if previous_period else 0),
        "foot_evidence_span": 1 + (1 if previous_period else 0),
        "profile_topic": grid.PROFILE_TOPIC,
        "profile_open": topic != grid.PROFILE_TOPIC and _profile_open(data_request, entity, period),
        "error_count": sum(1 for sec in sections for r in sec.rows if r.error),
        "filling_in_for_entity": can_edit and bool(entered_for_entity_note(request.user, entity)),  # step 53
    }
    return render(request, "datarequests/grid.html", context)


def _profile_open(data_request, entity, period):
    """Step 65: the profile (sites, NACE codes) is step 1 and has its own screen; a theme screen only says when it is open."""
    from submissions.services import progress

    profile = next((p for p in progress(data_request, entity, period, services.entity_status(data_request, entity))
                    if p.theme == grid.PROFILE_TOPIC), None)
    return bool(profile and not profile.complete)


# Responsible names and the question list (step 35) -------------------------------------------------

@require_POST
def responsibles_save(request, entity_id):
    entity, data_request = _entity_and_request(request.user, entity_id)
    names = {}
    for key, value in request.POST.items():
        if key.startswith("resp-") and key[5:].isdigit():
            names[int(key[5:])] = value
    changed = services.set_responsibles(request.user, entity, data_request, names)
    if changed:
        messages.success(request, t("responsible.saved", count=changed))
    return _entity_url(entity)


def question_list(request, entity_id):
    from django.http import HttpResponse
    from django.utils.text import slugify

    from audit.models import AuditAction
    from audit.services import record

    from . import question_list as export

    entity, data_request = _entity_and_request(request.user, entity_id)
    content = export.build(data_request, entity)
    record(AuditAction.EXPORT, actor=request.user, obj=entity, new={"export": "question_list"})
    response = HttpResponse(content, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    response["Content-Disposition"] = f'attachment; filename="{slugify(entity.name)}-questions.xlsx"'
    return response
