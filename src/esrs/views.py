"""Datapoint overview per ESRS topic, and the phase-in switch for the group admin (SPEC 5.6)."""

from django.contrib import messages
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from access.policy import Action, current_period, decide, require
from core import numbers
from core.saving import after_save
from core.texts import t
from tenancy.models import ReportingGroup

from . import catalogue, scoping, services


def _group(request, group_id):
    group = get_object_or_404(ReportingGroup, pk=group_id)
    require(request.user, Action.VIEW_GROUP, group)
    return group, current_period(group)


def overview(request, group_id):
    group, period = _group(request, group_id)
    can_manage = period is not None and bool(decide(request.user, Action.MANAGE_PHASE_IN, group, period))
    flows = []
    if period is not None:  # step 52: the path of every topic, one row per topic
        from core import flow

        facts = flow.period_facts(group, period)
        flows = [{"code": code, "name": name, "steps": flow.topic_flow(group, period, code, facts)} for code, name in flow.topic_names()]
    return render(request, "esrs/overview.html", {
        "group": group, "period": period, "topics": services.overview(period), "can_manage": can_manage,
        "dma_approved": period is not None and services.dma_approved(period), "flows": flows,
        "flow_steps": [f"flow.step.{key}" for key in ("material", "phase_in", "disclosures", "entity_data", "metrics", "approved")],
        "column": services.group_column(period), "columns": services.COLUMNS,
        "first_year": services.first_reporting_year(period), "scope_keys": scoping.STATUSES,
        "mismatched": services.mismatched_omissions(period) if period else []})


@require_POST
def phase_in_column(request, group_id):
    """The group admin chooses the phase-in column of the group for the period (step 29)."""
    group, period = _group(request, group_id)
    require(request.user, Action.MANAGE_PHASE_IN, group, period)
    if period is None:
        raise Http404
    try:
        services.set_group_column(request.user, period, request.POST.get("category", ""), request.POST.get("first_year", ""))
        messages.success(request, t("phase_in.column_saved"))
    except services.EsrsError as exc:
        messages.error(request, t(str(exc)))
        return redirect("esrs:overview", group_id=group.id)
    # Step 75h: Save is the main button, with Save and close next to it.
    return after_save(request, reverse("esrs:overview", args=[group.id]), reverse("administration:home", args=[group.id]))


def topic(request, group_id, code):
    group, period = _group(request, group_id)
    topics = services.overview(period, code)
    if not topics:
        raise Http404
    cat = catalogue.load()
    can_manage = period is not None and bool(decide(request.user, Action.MANAGE_PHASE_IN, group, period))
    return render(
        request,
        "esrs/topic.html",
        {"group": group, "period": period, "topic": topics[0], "can_manage": can_manage,
         "whole_topic": code in services.WHOLE_TOPIC_PHASE_IN, "column": services.group_column(period),
         "first_year": services.first_reporting_year(period), "scope_keys": scoping.STATUSES,
         "entity_ids": scoping.entity_datapoints(),
         "columns": cat.data["phase_in_columns"], "paragraphs": cat.data["paragraphs"]},
    )


@require_POST
def phase_in(request, group_id):
    group, period = _group(request, group_id)
    require(request.user, Action.MANAGE_PHASE_IN, group, period)
    if period is None:
        raise Http404
    datapoint_id = request.POST.get("datapoint_id", "")
    omitted = request.POST.get("omitted") == "1"
    try:
        dp = catalogue.load().datapoint(datapoint_id)
        services.set_omitted(request.user, period, datapoint_id, omitted, request.POST.get("reason", ""))
        messages.success(request, t("phase_in.omitted" if omitted else "phase_in.reported", id=datapoint_id))
    except KeyError:
        raise Http404 from None
    except services.EsrsError as exc:
        messages.error(request, t(str(exc)))
    return redirect(reverse("esrs:topic", args=[group.id, dp["topic"]]) + f"#{datapoint_id}")


@require_POST
def phase_in_topic(request, group_id, code):
    """Leave out or report again every datapoint with a phase-in of one topic (step 27c)."""
    group, period = _group(request, group_id)
    require(request.user, Action.MANAGE_PHASE_IN, group, period)
    if period is None or not services.overview(period, code):
        raise Http404
    omitted = request.POST.get("omitted") == "1"
    try:
        choices = services.set_topic_omitted(request.user, period, code, omitted, request.POST.get("reason", ""))
        messages.success(request, t("phase_in.topic_omitted" if omitted else "phase_in.topic_reported", topic=code, count=len(choices)))
    except services.EsrsError as exc:
        messages.error(request, t(str(exc)))
    return redirect("esrs:topic", group_id=group.id, code=code)


class _Rollback(Exception):
    pass


def _rows(period, topic_code):
    from .models import DatapointAnswer

    answers = {(a.datapoint_id, a.part): a for a in DatapointAnswer.objects.filter(period=period)} if period else {}
    omitted = services.omitted_ids(period)
    rows = []
    for d in services.group_asked(topic_code):
        kind, unit, parts = catalogue.ask_of(d)
        for part in parts:
            a = answers.get((d["id"], part))
            rows.append({
                "dp": d, "kind": kind, "unit": unit, "part": part, "key": f"{d['id']}-{part or '_'}", "answer": a,
                "omitted": d["id"] in omitted, "error": "",
                "value": numbers.format_number(None if a is None else a.value),
                "text": a.text if a else "", "na": bool(a and a.not_applicable), "reason": a.reason if a else "",
            })
    return rows


def answers(request, group_id, code):
    """The topic's datapoints that the group answers on one page (SPEC 5.6)."""
    group, period = _group(request, group_id)
    if period is None or not services.group_asked(code):
        raise Http404
    rows = _rows(period, code)
    can_edit = bool(decide(request.user, Action.EDIT_DISCLOSURE, group, period))
    if request.method == "POST":
        require(request.user, Action.EDIT_DISCLOSURE, group, period)
        data = request.POST
        for r in rows:
            r["value"], r["text"] = data.get(f"v-{r['key']}", r["value"]), data.get(f"x-{r['key']}", r["text"])
            r["na"], r["reason"] = data.get(f"na-{r['key']}") == "1", data.get(f"r-{r['key']}", r["reason"])
        changed = 0
        try:
            with transaction.atomic():
                for r in rows:
                    empty = not (str(r["value"]).strip() or r["text"].strip() or r["na"])
                    if empty and r["answer"] is None:
                        continue
                    try:
                        before = r["answer"] and services._snapshot(r["answer"])
                        saved = services.save_group_answer(request.user, period, r["dp"]["id"], r["part"], text=r["text"],
                                                           value=r["value"], not_applicable=r["na"], reason=r["reason"])
                        changed += before != services._snapshot(saved)
                    except services.EsrsError as exc:
                        r["error"] = str(exc)
                if any(r["error"] for r in rows):
                    raise _Rollback
        except _Rollback:
            messages.error(request, t("grid.error.not_saved"))
        else:
            if changed:
                messages.success(request, t("grid.saved", count=changed))
            return after_save(request, request.path, reverse("disclosures:overview", args=[group.id, code]))
    return render(request, "esrs/answers.html", {
        "group": group, "period": period, "code": code, "rows": rows, "can_edit": can_edit,
        "topic": next(tp for tp in catalogue.load().topics if tp["code"] == code), "paragraphs": catalogue.load().data["paragraphs"],
        "problems": services.group_problems(period, code),
    })
