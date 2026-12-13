"""Short tour for new entity users (SPEC 8, tasks/step-50-tour-for-new-entity-users.md).

Five fixed cards. The cards show no data and change no rights. Only the moment the user finished or skipped the
tour is stored, on the user, and recorded in the audit trail.
"""

from django.utils import timezone

from audit.models import AuditAction
from audit.services import record

from .models import ENTITY_ROLES, Role, RoleAssignment

# Text keys per card, in order. The last card differs for an entity manager (who submits) and an entity user.
CARDS = ["tool", "start_page", "grid", "evidence", "submit"]


def card_count() -> int:
    return len(CARDS)


def has_entity_role(user) -> bool:
    return RoleAssignment.objects.active().filter(user=user, role__in=ENTITY_ROLES).exists()


def is_entity_manager(user) -> bool:
    return RoleAssignment.objects.active().filter(user=user, role=Role.ENTITY_MANAGER).exists()


def should_show(user) -> bool:
    """True once: for a user with an entity role who has not finished or skipped the tour yet."""
    return user.tour_done_at is None and has_entity_role(user)


def card_keys(number: int, manager: bool) -> dict:
    name = CARDS[number - 1]
    if name == "submit":
        name = "submit_manager" if manager else "submit_user"
    return {"title": f"tour.card.{name}.title", "body": f"tour.card.{name}.body"}


def mark_done(user, outcome: str) -> bool:
    """Store that the user finished or skipped the tour. Only the first time is stored and logged."""
    if user.tour_done_at is not None:
        return False
    user.tour_done_at = timezone.now()
    user.save(update_fields=["tour_done_at"])
    record(
        AuditAction.UPDATE,
        actor=user,
        obj=user,
        old={"tour_done_at": None},
        new={"tour_done_at": user.tour_done_at.isoformat(), "tour_outcome": outcome},
    )
    return True
