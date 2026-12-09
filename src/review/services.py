"""Review and approval services (SPEC 5.4). Every change asks the central access policy and is written to the audit log."""

from django.db import transaction
from django.db.models import CharField, Max, OuterRef, Subquery, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from access.policy import Action, current_period, is_locked, is_scope3_locked, require
from audit.models import AuditAction
from audit.services import record
from core.texts import t

from .models import (
    ApprovalSignature,
    ApprovalStatus,
    Capacity,
    CommentReply,
    CommentStatus,
    CommentStatusChange,
    EntityReview,
    PeriodApproval,
    ReviewComment,
    ReviewStatus,
    TargetType,
)

MAX_TEXT = 4000


class ReviewError(ValueError):
    """Raised with a language-file key."""


# Comments ------------------------------------------------------------------------------------------

def _text(value):
    value = (value or "").strip()
    if not value:
        raise ReviewError("review.error.text_required")
    if len(value) > MAX_TEXT:
        raise ReviewError("review.error.text_too_long")
    return value


def _answer_label(answer):
    key = answer.requested_question.question.key
    parts = [key, t(f"q.{key}.title")]
    if answer.site_id:
        parts.append(answer.site.name)
    if answer.kind:
        parts.append(t(f"kind.{answer.kind}"))
    if answer.value is not None:
        parts.append(f"{answer.value.normalize():f} {t(f'unit.{answer.unit}')}")
    else:
        parts.append(t(f"answer.label.{answer.label}"))
    return " · ".join(parts)


def _spend_label(line):
    return f"{line.spend_category.name} · {line.amount} {line.currency} · {line.supplier_country}"


def _result_label(row):
    what = row.spend_line.spend_category.name if row.spend_line_id else t(f"q.{row.question_key}.title")
    if row.kind:
        what = f"{what} · {t(f'kind.{row.kind}')}"
    return t("review.target.result", run=row.run_id, scope=row.scope, method=t(f"calc.method.{row.method}"), what=what)


def resolve_target(entity, period, target_type, target_id):
    """The label of an item of this entity and period, or ReviewError when the item is not the entity's."""
    from calculations.models import EmissionResult
    from datarequests.models import Answer
    from scope3.models import SpendLine

    if target_type == TargetType.ENTITY:
        return None, ""
    try:
        target_id = int(target_id)
    except (TypeError, ValueError):
        raise ReviewError("review.error.target") from None
    if target_type == TargetType.ANSWER:
        item = Answer.objects.select_related("requested_question__question", "site").filter(
            pk=target_id, entity=entity, requested_question__request__period=period
        ).first()
        label = item and _answer_label(item)
    elif target_type == TargetType.SPEND_LINE:
        item = SpendLine.objects.select_related("spend_category").filter(pk=target_id, entity=entity, period=period).first()
        label = item and _spend_label(item)
    elif target_type == TargetType.RESULT:
        item = EmissionResult.objects.select_related("spend_line__spend_category").filter(
            pk=target_id, entity=entity, run__period=period
        ).first()
        label = item and _result_label(item)
    else:
        raise ReviewError("review.error.target")
    if item is None:
        raise ReviewError("review.error.target")
    return target_id, label[:300]


@transaction.atomic
def add_comment(actor, entity, text, target_type=TargetType.ENTITY, target_id=None, period=None):
    period = period or current_period(entity.group)
    require(actor, Action.COMMENT, entity, period)
    text = _text(text)
    target_id, label = resolve_target(entity, period, target_type, target_id)
    comment = ReviewComment.objects.create(
        entity=entity, period=period, target_type=target_type, target_id=target_id, target_label=label, text=text, author=actor
    )
    record(AuditAction.CREATE, actor=actor, obj=comment, new={"target": f"{target_type}:{target_id or ''}", "label": label, "text": text})
    return comment


@transaction.atomic
def reply(actor, comment, text):
    require(actor, Action.REPLY_COMMENT, comment.entity, comment.period)
    text = _text(text)
    item = CommentReply.objects.create(comment=comment, text=text, author=actor)
    record(AuditAction.CREATE, actor=actor, obj=item, new={"comment": comment.id, "text": text})
    return item


def current_status(comment):
    last = comment.status_changes.order_by("-id").first()
    return last.status if last else CommentStatus.OPEN


@transaction.atomic
def set_comment_status(actor, comment, status):
    require(actor, Action.CLOSE_COMMENT, comment.entity, comment.period)
    if status not in CommentStatus.values:
        raise ReviewError("review.error.status")
    old = current_status(comment)
    if old == status:
        raise ReviewError("review.error.status_unchanged")
    CommentStatusChange.objects.create(comment=comment, status=status, changed_by=actor)
    record(AuditAction.UPDATE, actor=actor, obj=comment, old={"status": old}, new={"status": status})


def with_status(comments):
    """Annotate comments with their current status (latest status change, else open)."""
    latest = CommentStatusChange.objects.filter(comment=OuterRef("pk")).order_by("-id").values("status")[:1]
    return comments.annotate(current=Coalesce(Subquery(latest), Value(CommentStatus.OPEN.value), output_field=CharField()))


def open_comments(period, entity=None):
    rows = with_status(ReviewComment.objects.filter(period=period))
    if entity is not None:
        rows = rows.filter(entity=entity)
    return rows.filter(current=CommentStatus.OPEN)


def open_counts(entity, period):
    """Open comments per (target type, target id), for badges next to items."""
    counts = {}
    for c in open_comments(period, entity).values("target_type", "target_id"):
        key = (c["target_type"], c["target_id"])
        counts[key] = counts.get(key, 0) + 1
    return counts


# Entity review ---------------------------------------------------------------------------------------

def review_status(entity, period):
    row = EntityReview.objects.filter(entity=entity, period=period).first()
    return row.status if row else ReviewStatus.IN_REVIEW


def _set_review(actor, entity, period, status, reason=""):
    row, _ = EntityReview.objects.select_for_update().get_or_create(entity=entity, period=period)
    old = row.status
    row.status, row.changed_by, row.changed_at = status, actor, timezone.now()
    row.save()
    record(AuditAction.UPDATE, actor=actor, obj=row, old={"status": old}, new={"status": status}, reason=reason)
    return row


@transaction.atomic
def mark_reviewed(actor, entity, period=None):
    period = period or current_period(entity.group)
    require(actor, Action.MARK_REVIEWED, entity, period)
    if not (is_locked(entity, period) and is_scope3_locked(entity, period)):
        raise ReviewError("review.error.not_submitted")
    if open_comments(period, entity).exists():
        raise ReviewError("review.error.open_comments")
    if review_status(entity, period) == ReviewStatus.REVIEWED:
        raise ReviewError("review.error.status_unchanged")
    return _set_review(actor, entity, period, ReviewStatus.REVIEWED)


@transaction.atomic
def unmark_reviewed(actor, entity, period=None):
    period = period or current_period(entity.group)
    require(actor, Action.MARK_REVIEWED, entity, period)
    if review_status(entity, period) != ReviewStatus.REVIEWED:
        raise ReviewError("review.error.status_unchanged")
    return _set_review(actor, entity, period, ReviewStatus.IN_REVIEW)


def reset_after_reopen(actor, entity, period, reason):
    """Called when the group admin reopens energy or scope 3 data: a reviewed entity goes back to in review."""
    if review_status(entity, period) == ReviewStatus.REVIEWED:
        _set_review(actor, entity, period, ReviewStatus.IN_REVIEW, reason=reason)


# Period approval -------------------------------------------------------------------------------------

def live_approval(period):
    return PeriodApproval.objects.filter(period=period).exclude(status=ApprovalStatus.WITHDRAWN).first()


def last_submission_at(period):
    from scope3.models import Scope3Submission
    from submissions.models import EntitySubmission

    times = [
        EntitySubmission.objects.filter(period=period, status="submitted").aggregate(m=Max("submitted_at"))["m"],
        Scope3Submission.objects.filter(period=period, status="submitted").aggregate(m=Max("submitted_at"))["m"],
    ]
    times = [x for x in times if x is not None]
    return max(times) if times else None


def readiness(group, period):
    """What still stands in the way of approval: a list of (language-file key, entity names)."""
    from calculations.services import latest_run

    problems = []
    entities = list(group.entities.filter(is_active=True).order_by("name"))
    not_submitted = [e.name for e in entities if not (is_locked(e, period) and is_scope3_locked(e, period))]
    if not_submitted:
        problems.append(("review.problem.not_submitted", not_submitted))
    not_reviewed = [e.name for e in entities if review_status(e, period) != ReviewStatus.REVIEWED]
    if not_reviewed:
        problems.append(("review.problem.not_reviewed", not_reviewed))
    with_open = sorted({c.entity.name for c in open_comments(period).select_related("entity")})
    if with_open:
        problems.append(("review.problem.open_comments", with_open))
    run = latest_run(group, period)
    last = last_submission_at(period)
    if run is None or (last is not None and run.started_at <= last):
        problems.append(("review.problem.run_outdated", []))
    return problems


def approval_totals(run):
    from calculations import services as calc

    rows = list(run.emissions.select_related("entity"))

    def tonnes(selection):
        return {k: str(v) for k, v in calc.summary(selection)["tonnes"].items()}

    entities = sorted({r.entity for r in rows}, key=lambda e: e.name)
    return {
        "group": tonnes(rows),
        "entities": {str(e.id): {"name": e.name, **tonnes([r for r in rows if r.entity_id == e.id])} for e in entities},
    }


@transaction.atomic
def approve(actor, group, capacity):
    """First signature starts the approval of the latest run; the second (other person, other capacity) completes it."""
    from calculations.services import latest_run

    period = current_period(group)
    require(actor, Action.APPROVE_PERIOD, group, period)
    if period is None:
        raise ReviewError("review.error.no_period")
    if capacity not in Capacity.values:
        raise ReviewError("review.error.capacity")
    approval = PeriodApproval.objects.select_for_update().filter(period=period).exclude(status=ApprovalStatus.WITHDRAWN).first()
    if approval and approval.status == ApprovalStatus.APPROVED:
        raise ReviewError("review.error.already_approved")
    problems = readiness(group, period)
    if problems:
        raise ReviewError(problems[0][0])
    run = latest_run(group, period)
    if approval is None:
        approval = PeriodApproval.objects.create(period=period, run=run, totals=approval_totals(run))
    else:
        if approval.run_id != run.id:
            raise ReviewError("review.error.newer_run")
        if approval.signatures.filter(user=actor).exists():
            raise ReviewError("review.error.already_signed")
        if approval.signatures.filter(capacity=capacity).exists():
            raise ReviewError("review.error.capacity_taken")
    ApprovalSignature.objects.create(approval=approval, user=actor, capacity=capacity)
    old = approval.status
    if approval.signatures.count() == len(Capacity.values):
        approval.status = ApprovalStatus.APPROVED
        approval.approved_at = timezone.now()
        approval.save(update_fields=["status", "approved_at"])
    record(
        AuditAction.APPROVE,
        actor=actor,
        obj=approval,
        old={"status": old} if old != approval.status else None,
        new={"status": approval.status, "capacity": capacity, "run": run.id, "totals": approval.totals["group"]},
    )
    return approval


@transaction.atomic
def withdraw(actor, group, reason):
    period = current_period(group)
    require(actor, Action.WITHDRAW_APPROVAL, group, period)
    reason = (reason or "").strip()
    if not reason:
        raise ReviewError("submission.error.reason_required")
    approval = PeriodApproval.objects.select_for_update().filter(period=period).exclude(status=ApprovalStatus.WITHDRAWN).first() if period else None
    if approval is None:
        raise ReviewError("review.error.no_approval")
    old = approval.status
    approval.status = ApprovalStatus.WITHDRAWN
    approval.withdrawn_by, approval.withdrawn_at, approval.withdraw_reason = actor, timezone.now(), reason
    approval.save()
    record(AuditAction.UPDATE, actor=actor, obj=approval, old={"status": old}, new={"status": approval.status}, reason=reason)
    return approval


def approved_run_id(period):
    approval = PeriodApproval.objects.filter(period=period, status=ApprovalStatus.APPROVED).first()
    return approval.run_id if approval else None

