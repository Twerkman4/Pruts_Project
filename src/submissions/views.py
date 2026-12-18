"""Entity page: the data request questions, submit and reopen."""

from django.contrib import messages
from django.utils import timezone
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from access.policy import Action, current_period, decide, require
from core.forms import ReasonForm
from core.status import entity_lifecycle
from core.texts import t
from datarequests import services as request_services
from datarequests.grid import PROFILE_TOPIC
from datarequests.grid import topics_for as grid_topics
from datarequests.models import AnswerType, Level
from tenancy.models import Entity

from review.services import open_comments
from scope3 import services as scope3_services

from . import services


def entity_detail(request, entity_id):
    entity = get_object_or_404(Entity.objects.select_related("group"), pk=entity_id)
    require(request.user, Action.VIEW_ENTITY_DATA, entity)
    period = current_period(entity.group)
    data_request = request_services.request_for(period)
    statuses = request_services.entity_status(data_request, entity) if data_request else []
    user = request.user
    progress = services.progress(data_request, entity, period, statuses) if data_request else []
    for p in progress:  # names per question (step 35): same rights and lock as the answers of the theme
        p.can_name = bool(decide(user, Action.EDIT_ENTITY_DATA, entity, period, theme=p.theme))
    profile = next((p for p in progress if p.theme == services.PROFILE), None)
    profile_complete = profile is None or profile.complete
    themes = []  # one block per theme: progress, status, submit or reopen (steps 32 and 33)
    for p in progress:
        if p.theme == services.PROFILE:
            continue
        themes.append({
            "theme": p.theme, "progress": p, "submitted": p.submitted,
            "complete": p.complete and profile_complete,
            "can_submit": not p.submitted and bool(decide(user, Action.SUBMIT_ENTITY, entity, period, theme=p.theme)),
            "can_reopen": p.submitted and bool(decide(user, Action.REOPEN_ENTITY, entity, period, theme=p.theme)),
        })
    scope3_needed = any(th["theme"] == "E1" for th in themes)
    scope3_submitted = bool(period and scope3_services.get_submission(entity, period).is_locked)
    next_step = services.next_step(progress, scope3_needed, scope3_submitted) if data_request else None
    if next_step and next_step["theme"]:
        next_step["theme_name"] = t(f"grid.topic.{next_step['theme']}")
    schedule = request_services.schedule_for(data_request, entity) if data_request else None
    deadline = services.days_to_deadline(schedule["deadline"], timezone.localdate()) if data_request else None
    context = {
        "entity": entity,
        "period": period,
        "check": request.GET.get("check", ""),  # the theme whose submit failed: its question list opens (step 51)
        "themes": themes,
        "profile": profile,
        "next_step": next_step,
        "deadline": deadline,
        "schedule": schedule,
        "scope3_needed": scope3_needed if data_request else False,
        "scope3_submitted": scope3_submitted if data_request else False,
        "names": request_services.responsibles(data_request, entity) if data_request else {},
        "lifecycle": entity_lifecycle(entity, period),
        "data_request": data_request,
        "statuses": statuses,
        "done_count": sum(1 for s in statuses if s.complete),
        "answer_type_sites": AnswerType.SITES,
        "level_site": Level.SITE,
        "reason_form": ReasonForm(),
        "review_open": open_comments(period, entity).count() if period else 0,
        "topics": [tp for tp in grid_topics(data_request, entity) if tp != PROFILE_TOPIC] if data_request else [],
    }
    return render(request, "submissions/entity_detail.html", context)


@require_POST
def submit(request, entity_id, theme):
    entity = get_object_or_404(Entity, pk=entity_id)
    try:
        services.submit_entity(request.user, entity, theme)
        messages.success(request, t("entity.submitted", theme=t(f"grid.topic.{theme}")))
    except services.IncompleteSubmission as exc:
        messages.error(request, t(str(exc)))
        return redirect(f"{reverse('submissions:entity_detail', args=[entity.id])}?check={theme}#theme-{theme}")
    return redirect("submissions:entity_detail", entity_id=entity.id)


@require_POST
def reopen(request, entity_id, theme):
    entity = get_object_or_404(Entity, pk=entity_id)
    require(request.user, Action.REOPEN_ENTITY, entity, theme=theme)
    form = ReasonForm(data=request.POST)
    if not form.is_valid():
        messages.error(request, t("submission.error.reason_required"))
        return redirect("submissions:entity_detail", entity_id=entity.id)
    services.reopen_entity(request.user, entity, theme, form.cleaned_data["reason"])
    messages.success(request, t("entity.reopened", theme=t(f"grid.topic.{theme}")))
    return redirect("submissions:entity_detail", entity_id=entity.id)
