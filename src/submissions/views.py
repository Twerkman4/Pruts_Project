"""Entity page: placeholder data, submit and reopen."""

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from access.policy import Action, current_period, decide, require
from core.forms import ReasonForm
from core.texts import t
from tenancy.models import Entity

from . import services
from .forms import NoteForm


def entity_detail(request, entity_id):
    entity = get_object_or_404(Entity.objects.select_related("group"), pk=entity_id)
    require(request.user, Action.VIEW_ENTITY_DATA, entity)
    period = current_period(entity.group)
    note = services.get_note(entity, period) if period else None
    submission = services.get_submission(entity, period) if period else None
    user = request.user
    context = {
        "entity": entity,
        "period": period,
        "note": note,
        "submission": submission,
        "can_edit": bool(decide(user, Action.EDIT_ENTITY_DATA, entity, period)) if period else False,
        "can_submit": bool(decide(user, Action.SUBMIT_ENTITY, entity, period)) if period else False,
        "can_reopen": bool(decide(user, Action.REOPEN_ENTITY, entity, period)) if period else False,
        "note_form": NoteForm(initial={"text": note.text if note else ""}),
        "reason_form": ReasonForm(),
    }
    return render(request, "submissions/entity_detail.html", context)


@require_POST
def note_save(request, entity_id):
    entity = get_object_or_404(Entity, pk=entity_id)
    require(request.user, Action.EDIT_ENTITY_DATA, entity)
    form = NoteForm(data=request.POST)
    if form.is_valid():
        services.save_note(request.user, entity, form.cleaned_data["text"])
        messages.success(request, t("entity.note_saved"))
    return redirect("submissions:entity_detail", entity_id=entity.id)


@require_POST
def submit(request, entity_id):
    entity = get_object_or_404(Entity, pk=entity_id)
    services.submit_entity(request.user, entity)
    messages.success(request, t("entity.submitted"))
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
