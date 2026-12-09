from django.db import transaction
from django.utils import timezone

from access.policy import Action, current_period, require
from audit.models import AuditAction
from audit.services import record

from .models import EntitySubmission, SubmissionStatus


class ReasonRequired(ValueError):
    pass


class IncompleteSubmission(ValueError):
    """Raised with a language-file key when required questions or evidence are missing."""


def get_submission(entity, period):
    submission, _ = EntitySubmission.objects.get_or_create(entity=entity, period=period)
    return submission


@transaction.atomic
def submit_entity(actor, entity, period=None):
    period = period or current_period(entity.group)
    require(actor, Action.SUBMIT_ENTITY, entity, period)
    from datarequests.services import is_complete, request_for

    request = request_for(period)
    if request is not None and not is_complete(request, entity):
        raise IncompleteSubmission("datarequest.error.incomplete")
    submission = EntitySubmission.objects.select_for_update().get_or_create(entity=entity, period=period)[0]
    old = {"status": submission.status}
    submission.status = SubmissionStatus.SUBMITTED
    submission.submitted_by = actor
    submission.submitted_at = timezone.now()
    submission.save()
    record(AuditAction.SUBMIT, actor=actor, obj=submission, old=old, new={"status": submission.status})
    return submission


@transaction.atomic
def reopen_entity(actor, entity, reason, period=None):
    if not reason or not reason.strip():
        raise ReasonRequired("submission.error.reason_required")
    period = period or current_period(entity.group)
    require(actor, Action.REOPEN_ENTITY, entity, period)
    submission = EntitySubmission.objects.select_for_update().get(entity=entity, period=period)
    old = {"status": submission.status}
    submission.status = SubmissionStatus.IN_PROGRESS
    submission.reopened_by = actor
    submission.reopened_at = timezone.now()
    submission.reopen_reason = reason.strip()
    submission.save()
    record(
        AuditAction.REOPEN, actor=actor, obj=submission, old=old, new={"status": submission.status}, reason=reason.strip()
    )
    from review.services import reset_after_reopen

    reset_after_reopen(actor, entity, period, reason.strip())
    return submission
