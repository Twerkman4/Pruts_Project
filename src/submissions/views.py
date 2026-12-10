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
    submission = services.get_submission(entity, period) if period else None
    data_request = request_services.request_for(period)
    statuses = request_services.entity_status(data_request, entity) if data_request else []
    user = request.user
    context = {
        "entity": entity,
        "period": period,
        "submission": submission,
        "lifecycle": entity_lifecycle(entity, period),
        "data_request": data_request,
        "statuses": statuses,
        "done_count": sum(1 for s in statuses if s.complete),
        "answer_type_sites": AnswerType.SITES,
        "level_site": Level.SITE,
        "can_edit": bool(decide(user, Action.EDIT_ENTITY_DATA, entity, period)) if period else False,
        "can_submit": bool(decide(user, Action.SUBMIT_ENTITY, entity, period)) if period else False,
        "can_reopen": bool(decide(user, Action.REOPEN_ENTITY, entity, period)) if period else False,
        "reason_form": ReasonForm(),
        "review_open": open_comments(period, entity).count() if period else 0,
        "topics": [tp for tp in grid_topics(data_request, entity) if tp != PROFILE_TOPIC] if data_request else [],
    }
    return render(request, "submissions/entity_detail.html", context)


@require_POST
def submit(request, entity_id):
    entity = get_object_or_404(Entity, pk=entity_id)
    try:
        services.submit_entity(request.user, entity)
        messages.success(request, t("entity.submitted"))
    except services.IncompleteSubmission as exc:
        messages.error(request, t(str(exc)))
    return redirect("submissions:entity_detail", entity_id=entity.id)


@require_POST
def reopen(request, entity_id):
    entity = get_object_or_404(Entity, pk=entity_id)
    require(request.user, Action.REOPEN_ENTITY, entity)
    form = ReasonForm(data=request.POST)
    if not form.is_valid():
        messages.error(request, t("submission.error.reason_required"))
        return redirect("submissions:entity_detail", entity_id=entity.id)
    services.reopen_entity(request.user, entity, form.cleaned_data["reason"])
    messages.success(request, t("entity.reopened"))
    return redirect("submissions:entity_detail", entity_id=entity.id)
