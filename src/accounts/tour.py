"""Short tour for new entity users (SPEC 8, tasks/step-50-tour-for-new-entity-users.md, step 63).

Five steps on the real screens. The tour shows no data beyond what the page already shows and changes no rights.
Only the moment the user finished or skipped the tour is stored, on the user, and recorded in the audit trail.
"""

from django.utils import timezone

from audit.models import AuditAction
from audit.services import record

from .models import ENTITY_ROLES, Role, RoleAssignment

# Step 63: a spotlight tour on the real screens. Each step points at an element with data-tour="<key>" on one of two
# pages of the user's own entity: the entity start page and the input grid. The same texts are also the cards of the
# page /account/tour/?cards=1, for a browser without JavaScript and for a user without an entity or a data request.
STEPS = [("progress", "entity"), ("themes", "entity"), ("field", "grid"), ("evidence", "grid"), ("save", "grid")]
SESSION_KEY = "tour_steps"


def card_count() -> int:
    return len(STEPS)


def card_keys(number: int, manager: bool) -> dict:
    name = STEPS[number - 1][0]
    if name == "save":
        name = "save_manager" if manager else "save_user"
    return {"title": f"tour.step.{name}.title", "body": f"tour.step.{name}.body"}


def tour_entity(user):
    """The entity the tour shows: the user's own entity, else the first entity the user may view. None if none."""
    from access.policy import entities_visible_to, groups_for

    own = (RoleAssignment.objects.active().filter(user=user, role__in=ENTITY_ROLES, entity__isnull=False)
           .select_related("entity__group").order_by("entity__name").first())
    if own is not None and own.entity.is_active:
        return own.entity
    for group in groups_for(user):
        entity = entities_visible_to(user, group).filter(is_active=True).first()
        if entity is not None:
            return entity
    return None


def spotlight_steps(user):
    """The steps of the spotlight tour with their page, or None when the user has no entity with a data request.
    Only URLs of pages the user may already open; the pages themselves still check the rights."""
    from django.urls import reverse

    from core.texts import t
    from datarequests import grid
    from datarequests.services import current_request

    entity = tour_entity(user)
    if entity is None:
        return None
    data_request = current_request(entity.group)
    if data_request is None:
        return None
    topics = [code for code in grid.topics_for(data_request, entity)]
    if not topics:
        return None
    topic = next((code for code in topics if code != "ESRS2"), topics[0])
    pages = {"entity": reverse("submissions:entity_detail", args=[entity.id]),
             "grid": reverse("datarequests:topic", args=[entity.id, topic])}
    manager = is_entity_manager(user)
    out = []
    for number, (key, page) in enumerate(STEPS, start=1):
        keys = card_keys(number, manager)
        out.append({"number": number, "key": key, "url": pages[page], "title": t(keys["title"]), "body": t(keys["body"])})
    return out


def has_entity_role(user) -> bool:
    return RoleAssignment.objects.active().filter(user=user, role__in=ENTITY_ROLES).exists()


def is_entity_manager(user) -> bool:
    return RoleAssignment.objects.active().filter(user=user, role=Role.ENTITY_MANAGER).exists()


def should_show(user) -> bool:
    """True once: for a user with an entity role who has not finished or skipped the tour yet."""
    return user.tour_done_at is None and has_entity_role(user)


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
