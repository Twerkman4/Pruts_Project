"""One status model for the screens (SPEC 5.4 and 5.7, refactor step 4). The modules keep their own stored statuses;
this maps them to one life cycle and one badge colour, so every screen shows status the same way.

Entity data: Draft -> Validated -> Submitted -> Reviewed -> Approved.
- Draft: something is not delivered yet (an empty field is never read as 0).
- Validated: everything is delivered (a value, 0 included, or not applicable with a reason) with the evidence asked.
  Only now can the entity submit.
- Submitted: locked for the entity. Reviewed: the group checked it. Approved: the group approved the period."""

from enum import StrEnum


class Lifecycle(StrEnum):
    DRAFT = "draft"
    VALIDATED = "validated"
    SUBMITTED = "submitted"
    REVIEWED = "reviewed"
    APPROVED = "approved"


# Badge colour per status, for every stored status in the tool. Status colours are used for status only (SPEC 8).
# A kind (period, comment) is given where one word means different things.
BADGE = {
    "draft": "", "in_progress": "", "in_review": "warn", "withdrawn": "warn",
    "validated": "ok", "submitted": "locked", "reviewed": "ok", "approved": "ok", "released": "ok",
    "period.draft": "", "period.open": "ok", "period.closed": "locked",
    "comment.open": "warn", "comment.closed": "ok",
}


def badge_class(status, kind="") -> str:
    return BADGE.get(f"{kind}.{status}" if kind else str(status), "")


def entity_lifecycle(entity, period, statuses=None) -> Lifecycle:
    """statuses: entity_status of the period's data request for this entity, when the caller has it (load test)."""
    from access.policy import is_locked, is_period_approved
    from datarequests.services import is_complete, request_for
    from review.models import ReviewStatus
    from review.services import review_status

    if period is None:
        return Lifecycle.DRAFT
    if is_period_approved(period):
        return Lifecycle.APPROVED
    if is_locked(entity, period):
        return Lifecycle.REVIEWED if review_status(entity, period) == ReviewStatus.REVIEWED else Lifecycle.SUBMITTED
    request = request_for(period)
    return Lifecycle.VALIDATED if request is not None and is_complete(request, entity, statuses) else Lifecycle.DRAFT
