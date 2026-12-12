"""Entity page: the data request questions, submit and reopen."""

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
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

from . import services


def entity_detail(request, entity_id):
    entity = get_object_or_404(Entity.objects.select_related("group"), pk=entity_id)
    require(request.user, Action.VIEW_ENTITY_DATA, entity)
    period = current_period(entity.group)
    data_request = request_services.request_for(period)
    statuses = request_services.entity_status(data_request, entity) if data_request else []
    user = request.user
    themes = []  # one row per theme: its status, and submit or reopen (step 32)
    for theme in (services.themes(entity, period) if period else []):
        submission = services.get_submission(entity, period, theme)
        submitted = bool(submission and submission.is_locked)
        themes.append({
            "theme": theme, "submission": submission, "submitted": submitted,
            "complete": services.theme_is_complete(data_request, entity, theme),
            "can_submit": not submitted and bool(decide(user, Action.SUBMIT_ENTITY, entity, period, theme=theme)),
            "can_reopen": submitted and bool(decide(user, Action.REOPEN_ENTITY, entity, period, theme=theme)),
        })
    context = {
        "entity": entity,
        "period": period,
        "themes": themes,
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
