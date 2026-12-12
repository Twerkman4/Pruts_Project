"""Submission per theme (step 32, SPEC 5.3). An entity submits each theme (E1, E3, S1, ...) on its own; the answers of
a submitted theme are locked. The profile (sites and NACE codes) is used by every theme, so it is locked while any
theme is submitted. Only the group admin reopens a theme, with a reason."""

from dataclasses import dataclass

from django.db import transaction
from django.utils import timezone

from access.policy import Action, current_period, require
from audit.models import AuditAction
from audit.services import record

from .models import EntitySubmission, SubmissionStatus

PROFILE = "ESRS2"  # datarequests.grid.PROFILE_TOPIC: the profile questions P1 and P2 and the sites


class ReasonRequired(ValueError):
    pass


class IncompleteSubmission(ValueError):
    """Raised with a language-file key when required questions or evidence are missing."""


def themes(entity, period) -> list:
    """The themes with at least one question for the entity in the period's data request, without the profile."""
    from datarequests.grid import topics_for
    from datarequests.services import request_for

    request = request_for(period)
    return [t for t in topics_for(request, entity) if t != PROFILE] if request is not None else []


def submitted_themes(entity, period) -> set:
    if period is None:
        return set()
    return set(EntitySubmission.objects.filter(entity=entity, period=period, status=SubmissionStatus.SUBMITTED)
               .values_list("theme", flat=True))


def is_theme_locked(entity, period, theme) -> bool:
    """A theme is locked while it is submitted. The profile is locked while any theme is submitted."""
    found = submitted_themes(entity, period)
    return bool(found) if theme == PROFILE else theme in found


def is_fully_submitted(entity, period) -> bool:
    """Every theme of the entity is submitted (the entity's status 'Submitted', SPEC 5.3). Without a data request:
    at least one theme is submitted."""
    found = submitted_themes(entity, period)
    return bool(found) and set(themes(entity, period)) <= found


def theme_is_complete(request, entity, theme) -> bool:
    """All required questions of the theme and of the profile are answered, with the evidence asked."""
    from datarequests.grid import topic_of
    from datarequests.services import entity_status

    return all(s.complete for s in entity_status(request, entity) if topic_of(s.question) in (theme, PROFILE))


def get_submission(entity, period, theme):
    return EntitySubmission.objects.filter(entity=entity, period=period, theme=theme).first()


def _check_theme(entity, period, theme):
    from datarequests.services import request_for
    from disclosures.structure import TOPICS

    if request_for(period) is None:
        if theme not in TOPICS:
            raise IncompleteSubmission("submission.error.unknown_theme")
    elif theme not in themes(entity, period):
        raise IncompleteSubmission("submission.error.unknown_theme")


@transaction.atomic
def submit_entity(actor, entity, theme, period=None):
    """Submit one theme of the entity. Only the entity manager, only when the theme and the profile are complete."""
    from datarequests.services import request_for

    period = period or current_period(entity.group)
    require(actor, Action.SUBMIT_ENTITY, entity, period, theme=theme)
    _check_theme(entity, period, theme)
    request = request_for(period)
    if request is not None and not theme_is_complete(request, entity, theme):
        raise IncompleteSubmission("datarequest.error.incomplete")
    submission = EntitySubmission.objects.select_for_update().get_or_create(entity=entity, period=period, theme=theme)[0]
    old = {"status": submission.status, "theme": theme}
    submission.status = SubmissionStatus.SUBMITTED
    submission.submitted_by = actor
    submission.submitted_at = timezone.now()
    submission.save()
    record(AuditAction.SUBMIT, actor=actor, obj=submission, old=old, new={"status": submission.status, "theme": theme})
    return submission


@transaction.atomic
def reopen_entity(actor, entity, theme, reason, period=None):
    """Reopen one submitted theme. Only the group admin, with a reason; a reviewed entity goes back to in review."""
    if not reason or not reason.strip():
        raise ReasonRequired("submission.error.reason_required")
    period = period or current_period(entity.group)
    require(actor, Action.REOPEN_ENTITY, entity, period, theme=theme)
    submission = EntitySubmission.objects.select_for_update().get(entity=entity, period=period, theme=theme)
    old = {"status": submission.status, "theme": theme}
    submission.status = SubmissionStatus.IN_PROGRESS
    submission.reopened_by = actor
    submission.reopened_at = timezone.now()
    submission.reopen_reason = reason.strip()
    submission.save()
    record(AuditAction.REOPEN, actor=actor, obj=submission, old=old, new={"status": submission.status, "theme": theme},
           reason=reason.strip())
    from review.services import reset_after_reopen

    reset_after_reopen(actor, entity, period, reason.strip())
    return submission


# Start page (step 33, SPEC 5.3) --------------------------------------------------------------------

@dataclass
class ThemeProgress:
    theme: str
    statuses: list  # datarequests.services.QuestionStatus of this theme
    submitted: bool = False

    @property
    def total(self):
        return len(self.statuses)

    @property
    def done(self):
        return sum(1 for s in self.statuses if s.complete)

    @property
    def open(self):
        return self.total - self.done

    @property
    def evidence_missing(self):
        return sum(s.evidence_missing for s in self.statuses)

    @property
    def complete(self):
        return self.done == self.total


def progress(request, entity, period, statuses) -> list:
    """The profile and every theme of the entity, with the statuses of their questions. One pass over the statuses,
    so the start page reads the answers once."""
    from datarequests.grid import topic_of

    found = submitted_themes(entity, period)
    by_theme = {}
    for s in statuses:
        by_theme.setdefault(topic_of(s.question), []).append(s)
    order = sorted(by_theme, key=lambda t: (t != PROFILE, t))
    return [ThemeProgress(theme=t, statuses=by_theme[t], submitted=t in found) for t in order]


def next_step(themes, scope3_needed, scope3_submitted) -> dict | None:
    """The one thing the entity should do now. Returns a language-file key, the theme it is about and the number of
    open questions, or None without a data request. The profile comes first, because every theme needs it."""
    profile = next((p for p in themes if p.theme == PROFILE), None)
    if profile and not profile.complete:
        return {"key": "entity.next.profile", "theme": PROFILE, "open": profile.open}
    rest = [p for p in themes if p.theme != PROFILE]
    for p in rest:
        if not p.submitted and not p.complete:
            return {"key": "entity.next.continue", "theme": p.theme, "open": p.open}
    for p in rest:
        if not p.submitted:
            return {"key": "entity.next.submit", "theme": p.theme, "open": 0}
    if scope3_needed and not scope3_submitted:
        return {"key": "entity.next.scope3", "theme": "", "open": 0}
    return {"key": "entity.next.done", "theme": "", "open": 0}


def days_to_deadline(deadline, today) -> dict:
    """Calendar days from today to the deadline: a language-file key and the number of days (never negative)."""
    days = (deadline - today).days
    if days > 0:
        return {"key": "entity.deadline.days_left", "days": days}
    if days == 0:
        return {"key": "entity.deadline.today", "days": 0}
    return {"key": "entity.deadline.days_late", "days": -days}
