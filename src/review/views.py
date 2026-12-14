"""Review and approval screens. Every view asks the central access policy; services check again before changing anything."""

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from access.policy import Action, current_period, decide, is_locked, is_scope3_locked, require
from core.forms import ReasonForm
from core.texts import t
from tenancy.models import Entity, ReportingGroup

from . import services
from .forms import CommentForm, ReplyForm
from .models import ApprovalStatus, CommentStatus, PeriodApproval, ReviewComment, TargetType


def _entity_url(entity):
    return redirect("review:entity", entity_id=entity.id)


def _group_url(group):
    return redirect("review:group", group_id=group.id)


def _targets(entity, period):
    """Items of this entity a comment can point to, as form choices ("type:id")."""
    from calculations.services import latest_run
    from datarequests.models import Answer
    from scope3.models import SpendLine

    choices = [(TargetType.ENTITY.value, t("review.target.entity"))]
    answers = Answer.objects.filter(entity=entity, requested_question__request__period=period).select_related(
        "requested_question__question", "site").order_by("requested_question__question__order", "id")
    choices += [(f"answer:{a.id}", services._answer_label(a)) for a in answers]
    lines = SpendLine.objects.filter(entity=entity, period=period).select_related("spend_category")
    choices += [(f"spend_line:{s.id}", services._spend_label(s)) for s in lines]
    run = latest_run(entity.group, period)
    if run:
        rows = run.emissions.filter(entity=entity).select_related("spend_line__spend_category")
        choices += [(f"result:{r.id}", services._result_label(r)) for r in rows]
    return choices


def _split(target):
    kind, _, ident = (target or "").partition(":")
    return kind, (ident or None)


def entity(request, entity_id):
    entity = get_object_or_404(Entity.objects.select_related("group"), pk=entity_id)
    require(request.user, Action.VIEW_ENTITY_DATA, entity)
    period = current_period(entity.group)
    user = request.user
    context = {"entity": entity, "period": period}
    if period:
        comments = list(
            services.with_status(ReviewComment.objects.filter(entity=entity, period=period))
            .select_related("author").prefetch_related("replies__author")
        )
        comments.sort(key=lambda c: (c.current == CommentStatus.CLOSED, c.id))
        can_comment = bool(decide(user, Action.COMMENT, entity, period))
        context.update(
            {
                "comments": comments,
                "open_count": sum(1 for c in comments if c.current != CommentStatus.CLOSED),
                "status_closed": CommentStatus.CLOSED,
                "review_status": services.review_status(entity, period),
                "energy_submitted": is_locked(entity, period),
                "scope3_submitted": is_scope3_locked(entity, period),
                "can_comment": can_comment,
                "can_close": bool(decide(user, Action.CLOSE_COMMENT, entity, period)),
                "can_reply": bool(decide(user, Action.REPLY_COMMENT, entity, period)),
                "can_mark": bool(decide(user, Action.MARK_REVIEWED, entity, period)),
                "comment_form": CommentForm(targets=_targets(entity, period), initial={"target": request.GET.get("target", "entity")})
                if can_comment else None,
                "reply_form": ReplyForm(),
            }
        )
    return render(request, "review/entity.html", context)


@require_POST
def comment_add(request, entity_id):
    entity = get_object_or_404(Entity.objects.select_related("group"), pk=entity_id)
    require(request.user, Action.COMMENT, entity)
    period = current_period(entity.group)
    form = CommentForm(data=request.POST, targets=_targets(entity, period))
    if not form.is_valid():
        messages.error(request, t("review.error.comment_form"))
        return _entity_url(entity)
    kind, ident = _split(form.cleaned_data["target"])
    try:
        services.add_comment(request.user, entity, form.cleaned_data["text"], kind, ident, period=period)
        messages.success(request, t("review.comment_added"))
    except services.ReviewError as exc:
        messages.error(request, t(str(exc)))
    return _entity_url(entity)


@require_POST
def reply_add(request, comment_id):
    comment = get_object_or_404(ReviewComment.objects.select_related("entity__group", "period"), pk=comment_id)
    require(request.user, Action.REPLY_COMMENT, comment.entity, comment.period)
    form = ReplyForm(data=request.POST)
    if not form.is_valid():
        messages.error(request, t("review.error.text_required"))
        return _entity_url(comment.entity)
    services.reply(request.user, comment, form.cleaned_data["text"])
    messages.success(request, t("review.reply_added"))
    return _entity_url(comment.entity)


@require_POST
def comment_status(request, comment_id, status):
    comment = get_object_or_404(ReviewComment.objects.select_related("entity__group", "period"), pk=comment_id)
    require(request.user, Action.CLOSE_COMMENT, comment.entity, comment.period)
    try:
        services.set_comment_status(request.user, comment, status)
        messages.success(request, t("review.status_saved"))
    except services.ReviewError as exc:
        messages.error(request, t(str(exc)))
    return _entity_url(comment.entity)


@require_POST
def mark(request, entity_id):
    entity = get_object_or_404(Entity.objects.select_related("group"), pk=entity_id)
    require(request.user, Action.MARK_REVIEWED, entity)
    try:
        services.mark_reviewed(request.user, entity)
        messages.success(request, t("review.marked"))
    except services.ReviewError as exc:
        messages.error(request, t(str(exc)))
    return _entity_url(entity)


@require_POST
def unmark(request, entity_id):
    entity = get_object_or_404(Entity.objects.select_related("group"), pk=entity_id)
    require(request.user, Action.MARK_REVIEWED, entity)
    try:
        services.unmark_reviewed(request.user, entity)
        messages.success(request, t("review.unmarked"))
    except services.ReviewError as exc:
        messages.error(request, t(str(exc)))
    return _entity_url(entity)


def group(request, group_id):
    group = get_object_or_404(ReportingGroup, pk=group_id)
    require(request.user, Action.VIEW_GROUP, group)
    period = current_period(group)
    context = {"group": group, "period": period}
    if period:
        from calculations.services import latest_run

        open_by_entity = {}
        for c in services.open_comments(period):
            open_by_entity[c.entity_id] = open_by_entity.get(c.entity_id, 0) + 1
        rows = [
            {
                "entity": e,
                "energy": is_locked(e, period),
                "scope3": is_scope3_locked(e, period),
                "status": services.review_status(e, period),
                "open": open_by_entity.get(e.id, 0),
            }
            for e in group.entities.filter(is_active=True).order_by("name")
        ]
        approval = services.live_approval(period)
        can_admin = bool(decide(request.user, Action.APPROVE_PERIOD, group, period))
        context.update(
            {
                "rows": rows,
                "problems": services.readiness(group, period) if request.GET.get("check") else [],  # only after a click (step 51)
                "run": latest_run(group, period),
                "approval": approval,
                "history": PeriodApproval.objects.filter(period=period, status=ApprovalStatus.WITHDRAWN).select_related("withdrawn_by"),
                "can_approve": can_admin and approval is None,
                "can_withdraw": can_admin and approval is not None,
                "reason_form": ReasonForm(),
            }
        )
    return render(request, "review/group.html", context)


@require_POST
def approve(request, group_id):
    group = get_object_or_404(ReportingGroup, pk=group_id)
    require(request.user, Action.APPROVE_PERIOD, group)
    try:
        services.approve(request.user, group)
        messages.success(request, t("review.approved"))
    except services.ReviewError as exc:
        messages.error(request, t(str(exc)))
        return redirect(f"{reverse('review:group', args=[group.id])}?check=1#approval")
    return _group_url(group)


@require_POST
def withdraw(request, group_id):
    group = get_object_or_404(ReportingGroup, pk=group_id)
    require(request.user, Action.WITHDRAW_APPROVAL, group)
    form = ReasonForm(data=request.POST)
    try:
        services.withdraw(request.user, group, form.data.get("reason", ""))
        messages.success(request, t("review.withdrawn"))
    except services.ReviewError as exc:
        messages.error(request, t(str(exc)))
    return _group_url(group)


def quality(request, group_id):
    """Data quality per entity and theme (step 37). Group roles only."""
    from calculations.services import latest_run
    from datarequests.services import request_for

    from . import quality as dq

    group = get_object_or_404(ReportingGroup, pk=group_id)
    require(request.user, Action.VIEW_GROUP, group)
    period = current_period(group)
    data_request = request_for(period)
    context = {"group": group, "period": period, "data_request": data_request, "labels": dq.LABELS}
    if data_request:
        entities = list(group.entities.filter(is_active=True).order_by("name"))
        run = latest_run(group, period)
        rows = dq.answers_by_entity(data_request, entities)
        for row in rows:
            row["scope3"] = dq.spend_based_share(run, row["entity"])
        context.update({"rows": rows, "run": run})
    return render(request, "review/quality.html", context)
