"""For every role: what is allowed and what is refused (SPEC section 4)."""

import pytest

from access.policy import Action, decide
from submissions.services import submit_entity

ROLES = ["admin", "reviewer", "auditor", "manager_a", "user_a", "manager_b", "user_b"]

# Expected decisions on entity A while the period is open and A is not submitted.
ENTITY_A_UNLOCKED = {
    Action.VIEW_ENTITY_DATA: {"admin", "reviewer", "auditor", "manager_a", "user_a"},
    Action.EDIT_ENTITY_DATA: {"admin", "manager_a", "user_a"},  # step 53: the group admin may fill in
    Action.SUBMIT_ENTITY: {"manager_a"},
    Action.REOPEN_ENTITY: set(),
}

# Expected decisions on entity A after it has been submitted (locked).
ENTITY_A_LOCKED = {
    Action.VIEW_ENTITY_DATA: {"admin", "reviewer", "auditor", "manager_a", "user_a"},
    Action.EDIT_ENTITY_DATA: set(),
    Action.SUBMIT_ENTITY: set(),
    Action.REOPEN_ENTITY: {"admin"},
}

GROUP = {
    Action.VIEW_GROUP: {"admin", "reviewer", "auditor"},
    Action.MANAGE_ENTITIES: {"admin"},
    Action.MANAGE_USERS: {"admin"},
    Action.MANAGE_PERIODS: {"admin"},
    Action.VIEW_AUDIT_LOG: {"admin", "auditor"},
    Action.MANAGE_GROUP_SETTINGS: {"admin"},  # until a period is approved (step 40)
}


@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("action", list(ENTITY_A_UNLOCKED))
def test_entity_actions_unlocked(fx, role, action):
    decision = decide(fx.users[role], action, fx.entities["A"])
    assert decision.allowed == (role in ENTITY_A_UNLOCKED[action]), decision.reason


@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("action", list(ENTITY_A_LOCKED))
def test_entity_actions_locked(fx, role, action):
    submit_entity(fx.users["manager_a"], fx.entities["A"], "E1")
    decision = decide(fx.users[role], action, fx.entities["A"])
    assert decision.allowed == (role in ENTITY_A_LOCKED[action]), decision.reason


@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("action", list(GROUP))
def test_group_actions(fx, role, action):
    decision = decide(fx.users[role], action, fx.groups["northwind"])
    assert decision.allowed == (role in GROUP[action]), decision.reason


@pytest.mark.parametrize("action", list(Action))
def test_other_tenant_admin_is_refused_everything(fx, action):
    target = fx.groups["northwind"] if action in GROUP else fx.entities["A"]
    decision = decide(fx.users["other_admin"], action, target)
    assert not decision.allowed
    assert decision.reason == "access.other_tenant"


def test_no_edit_when_period_not_open(fx):
    period = fx.periods[("northwind", "fy2026")]
    period.status = "closed"
    period.save()
    assert not decide(fx.users["user_a"], Action.EDIT_ENTITY_DATA, fx.entities["A"])
    assert decide(fx.users["user_a"], Action.VIEW_ENTITY_DATA, fx.entities["A"])


def test_no_edit_when_entity_inactive(fx):
    entity = fx.entities["A"]
    entity.is_active = False
    entity.save()
    assert not decide(fx.users["user_a"], Action.EDIT_ENTITY_DATA, entity)


def test_inactive_user_is_refused(fx):
    user = fx.users["admin"]
    user.is_active = False
    user.save()
    assert not decide(user, Action.VIEW_GROUP, fx.groups["northwind"])
