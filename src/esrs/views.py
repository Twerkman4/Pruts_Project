"""Datapoint overview per ESRS topic, and the phase-in switch for the group admin (SPEC 5.6)."""

from django.contrib import messages
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from access.policy import Action, current_period, decide, require
from core.texts import t
from tenancy.models import ReportingGroup

from . import catalogue, services


def _group(request, group_id):
    group = get_object_or_404(ReportingGroup, pk=group_id)
    require(request.user, Action.VIEW_GROUP, group)
    return group, current_period(group)


def overview(request, group_id):
    group, period = _group(request, group_id)
    return render(request, "esrs/overview.html", {"group": group, "period": period, "topics": services.overview(period)})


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
    except services.PhaseInError as exc:
        messages.error(request, t(str(exc)))
    return redirect(reverse("esrs:topic", args=[group.id, dp["topic"]]) + f"#{datapoint_id}")
