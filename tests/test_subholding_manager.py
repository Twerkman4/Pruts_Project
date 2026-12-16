"""The sub-holding manager (step 84, SPEC 4): responsible for one DMA scope. Fills in and approves its DMA, reads the
data of its own entities and comments on it. Never sees another DMA scope, never fills in or submits entity data,
never reopens the DMA, never starts the data request, never sees the group pages."""

from datetime import date

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse
from django_otp.plugins.otp_totp.models import TOTPDevice

from access.policy import Action, decide, entities_visible_to
from accounts import services as account_services
from accounts.models import Role, RoleAssignment, User
from audit.models import AuditAction, AuditLogEntry
from materiality.models import AssessmentStatus, MaterialityAssessment
from tenancy import services
from tenancy.models import UnitProcess


@pytest.fixture
def group(fx):
    return fx.groups["northwind"]


@pytest.fixture
def period(fx):
    return fx.periods[("northwind", "fy2026")]


@pytest.fixture
def scopes(fx, group):
    """NL20 (DMA scope) > A; DE20 (DMA scope) > Plant (adds up only) > B."""
    admin = fx.users["admin"]
    nl20 = services.create_unit(admin, group, "Group NL Holdco", code="NL20", process=UnitProcess.DMA_SCOPE)
    de20 = services.create_unit(admin, group, "Group DE Holdco", code="DE20", process=UnitProcess.DMA_SCOPE)
    plant = services.create_unit(admin, group, "Plant", de20)
    services.update_entity(admin, fx.entities["A"], unit=nl20)
    services.update_entity(admin, fx.entities["B"], unit=plant)
    return nl20, de20, plant


@pytest.fixture
def sam(fx, group, scopes):
    """Sam manages NL20; the role is assigned by the group admin on the user screen's service."""
    nl20 = scopes[0]
    user = User.objects.create_user(email="sam@northwind.example", tenant=group.tenant, full_name="Sam Sub",
                                    password="Fixture-Password-1!", must_change_password=False)
    TOTPDevice.objects.create(user=user, name="Fixture authenticator", confirmed=True)
    account_services.assign_role(fx.users["admin"], user, Role.SUBHOLDING_MANAGER, group, unit=nl20, valid_from=date(2026, 1, 1))
    return user


# The role itself -------------------------------------------------------------------------------------------

def test_role_needs_a_dma_scope_of_the_same_group(fx, group, scopes, sam):
    _, de20, plant = scopes
    admin = fx.users["admin"]
    with pytest.raises(ValidationError):  # a unit that only adds up
        account_services.assign_role(admin, sam, Role.SUBHOLDING_MANAGER, group, unit=plant)
    with pytest.raises(ValidationError):  # no unit
        account_services.assign_role(admin, sam, Role.SUBHOLDING_MANAGER, group)
    with pytest.raises(ValidationError):  # an entity instead of a unit
        account_services.assign_role(admin, sam, Role.SUBHOLDING_MANAGER, group, entity=fx.entities["A"], unit=de20)
    other = services.create_unit(fx.users["other_admin"], fx.groups["othergroup"], "Elsewhere", process=UnitProcess.DMA_SCOPE)
    with pytest.raises(ValidationError):
        account_services.assign_role(admin, sam, Role.SUBHOLDING_MANAGER, group, unit=other)


def test_other_roles_cannot_carry_a_unit(fx, group, scopes, sam):
    with pytest.raises(ValidationError):
        account_services.assign_role(fx.users["admin"], sam, Role.GROUP_REVIEWER, group, unit=scopes[0])


def test_only_the_group_admin_assigns_the_role(fx, group, scopes, sam):
    from access.policy import AccessDenied

    for key in ("reviewer", "manager_a"):
        with pytest.raises(AccessDenied):
            account_services.assign_role(fx.users[key], sam, Role.SUBHOLDING_MANAGER, group, unit=scopes[1])


def test_assigning_is_in_the_audit_trail(fx, sam, scopes):
    entry = AuditLogEntry.objects.filter(action=AuditAction.ROLE_ASSIGNED, object_id=str(sam.id)).latest("id")
    assert entry.new_value["role"] == "subholding_manager" and entry.new_value["unit"] == scopes[0].id


def test_process_cannot_leave_dma_scope_while_a_manager_is_assigned(fx, scopes, sam):
    with pytest.raises(ValidationError):
        services.update_unit(fx.users["admin"], scopes[0], process=UnitProcess.NONE)


def test_user_screen_assigns_the_role_with_a_unit(fx, client_for, group, scopes, sam):
    url = reverse("tenancy:user_detail", args=[group.id, sam.id])
    response = client_for(fx.users["admin"]).post(url, {"role": "subholding_manager", "unit": scopes[1].id})
    assert response.status_code == 302
    assert RoleAssignment.objects.filter(user=sam, role="subholding_manager", unit=scopes[1]).exists()
    page = client_for(fx.users["admin"]).get(url).content.decode()
    assert "Sub-holding manager" in page and "DE20 Group DE Holdco" in page


# Rights (decide) -------------------------------------------------------------------------------------------

def test_sees_only_the_entities_of_the_own_scope(fx, group, sam):
    assert list(entities_visible_to(sam, group)) == [fx.entities["A"]]


def test_entity_rights(fx, sam):
    a, b = fx.entities["A"], fx.entities["B"]
    assert decide(sam, Action.VIEW_ENTITY_DATA, a)
    assert not decide(sam, Action.VIEW_ENTITY_DATA, b)
    for action in (Action.EDIT_ENTITY_DATA, Action.SUBMIT_ENTITY, Action.REOPEN_ENTITY, Action.EDIT_SCOPE3, Action.SUBMIT_SCOPE3):
        assert not decide(sam, action, a), action
    assert decide(sam, Action.EDIT_ENTITY_DATA, a).reason == "access.read_only_role"
    for action in (Action.COMMENT, Action.CLOSE_COMMENT, Action.REPLY_COMMENT):
        assert decide(sam, action, a), action
        assert not decide(sam, action, b), action
    assert not decide(sam, Action.MARK_REVIEWED, a)


def test_no_group_rights(fx, group, sam):
    for action in (Action.VIEW_GROUP, Action.VIEW_DMA, Action.EDIT_DMA, Action.MANAGE_DATA_REQUEST, Action.MANAGE_USERS,
                   Action.MANAGE_ENTITIES, Action.VIEW_AUDIT_LOG, Action.VIEW_DISCLOSURE, Action.EDIT_DISCLOSURE,
                   Action.MANAGE_PHASE_IN, Action.RUN_CALCULATION, Action.APPROVE_PERIOD):
        assert not decide(sam, action, group), action


def test_unit_overview_rights(fx, scopes, sam):
    nl20, de20, plant = scopes
    assert decide(sam, Action.VIEW_UNIT, nl20)
    assert not decide(sam, Action.VIEW_UNIT, de20) and not decide(sam, Action.VIEW_UNIT, plant)
    for key in ("admin", "reviewer", "auditor"):
        assert decide(fx.users[key], Action.VIEW_UNIT, de20), key
    assert not decide(fx.users["manager_a"], Action.VIEW_UNIT, nl20)


def test_dma_of_the_own_scope(fx, period, scopes, sam):
    nl20, de20, plant = scopes
    assert decide(sam, Action.VIEW_DMA, nl20, period)
    assert decide(sam, Action.EDIT_DMA, nl20, period) and decide(sam, Action.APPROVE_DMA, nl20, period)
    assert not decide(sam, Action.REOPEN_DMA, nl20, period)
    for action in (Action.VIEW_DMA, Action.EDIT_DMA, Action.APPROVE_DMA):
        assert decide(sam, action, de20, period).reason == "access.other_unit", action
    assert decide(fx.users["admin"], Action.VIEW_DMA, plant, period).reason == "access.dma_not_a_scope"


def test_dma_of_a_scope_for_the_other_roles(fx, period, scopes):
    nl20 = scopes[0]
    admin, reviewer = fx.users["admin"], fx.users["reviewer"]
    assert decide(admin, Action.EDIT_DMA, nl20, period) and decide(admin, Action.APPROVE_DMA, nl20, period)
    assert decide(reviewer, Action.VIEW_DMA, nl20, period)
    assert decide(reviewer, Action.EDIT_DMA, nl20, period).reason == "access.read_only_role"
    assert not decide(fx.users["manager_a"], Action.VIEW_DMA, nl20, period)
    assert decide(fx.users["other_admin"], Action.VIEW_DMA, nl20, period).reason == "access.other_tenant"


def test_approved_dma_of_a_scope_is_locked_and_only_the_admin_reopens(fx, group, period, scopes, sam):
    nl20 = scopes[0]
    from materiality.models import TopicCatalogue

    MaterialityAssessment.objects.create(group=group, period=period, unit=nl20, catalogue=TopicCatalogue.objects.first(),
                                         status=AssessmentStatus.APPROVED)
    assert decide(sam, Action.EDIT_DMA, nl20, period).reason == "access.dma_approved"
    assert not decide(sam, Action.REOPEN_DMA, nl20, period)
    assert decide(fx.users["admin"], Action.REOPEN_DMA, nl20, period)
    # the DMA of the group is a different one: still open
    assert decide(fx.users["admin"], Action.EDIT_DMA, group, period)


def test_closed_period_refuses_changes(fx, period, scopes, sam):
    period.status = "closed"
    period.save()
    assert decide(sam, Action.EDIT_DMA, scopes[0], period).reason == "access.dma_period_closed"
    assert decide(sam, Action.VIEW_DMA, scopes[0], period)


def test_a_role_that_ended_gives_nothing(fx, group, scopes, sam):
    RoleAssignment.objects.filter(user=sam).update(valid_until=date(2026, 1, 2))
    assert not decide(sam, Action.VIEW_ENTITY_DATA, fx.entities["A"])
    assert list(entities_visible_to(sam, group)) == []


# Over HTTP: every page that returns data -------------------------------------------------------------------

def _get(client, url):
    return client.get(url).status_code


def test_own_entity_pages_open_read_only(fx, client_for, sam):
    client = client_for(sam)
    a = fx.entities["A"]
    assert _get(client, reverse("submissions:entity_detail", args=[a.id])) == 200
    assert _get(client, reverse("review:entity", args=[a.id])) == 200
    assert client.post(reverse("datarequests:site_add", args=[a.id]), {"name": "X", "site_type": "office", "country": "NL"}).status_code == 403
    assert client.post(reverse("submissions:submit", args=[a.id, "E1"])).status_code == 403


@pytest.mark.parametrize("name", ["submissions:entity_detail", "review:entity", "calculations:entity", "scope3:entity"])
def test_other_scope_entity_pages_are_refused(fx, client_for, sam, name):
    assert _get(client_for(sam), reverse(name, args=[fx.entities["B"].id])) == 403


def test_no_comment_on_an_entity_of_another_scope(fx, client_for, sam):
    from review.models import ReviewComment

    client_for(sam).post(reverse("review:comment_add", args=[fx.entities["B"].id]), {"text": "x", "target": "entity"})
    assert not ReviewComment.objects.filter(entity=fx.entities["B"]).exists()


@pytest.mark.parametrize("name", ["materiality:overview", "datarequests:overview", "calculations:overview", "review:group",
                                  "esrs:overview", "tenancy:structure", "tenancy:user_list", "audit:audit_log",
                                  "administration:home"])
def test_group_pages_are_refused(fx, client_for, group, sam, name):
    assert _get(client_for(sam), reverse(name, args=[group.id])) in (403, 404)


def test_unit_pages(fx, client_for, scopes, sam):
    nl20, de20, plant = scopes
    client = client_for(sam)
    page = client.get(reverse("core:unit_overview", args=[nl20.id]))
    assert page.status_code == 200 and fx.entities["A"].name in page.content.decode()
    assert _get(client, reverse("core:unit_overview", args=[de20.id])) == 403
    assert _get(client, reverse("core:unit_overview", args=[plant.id])) == 403


def test_pov_choices_are_limited(fx, client_for, group, scopes, sam):
    client = client_for(sam)
    assert client.post(reverse("core:select_pov"), {"group": group.id, "node": f"e{fx.entities['A'].id}"}).status_code == 302
    for node in ["g", f"u{scopes[0].id}", f"e{fx.entities['B'].id}"]:
        assert client.post(reverse("core:select_pov"), {"group": group.id, "node": node}).status_code == 403, node


def test_home_and_settings_show_the_role_without_group_menu_options(fx, client_for, sam):
    client = client_for(sam)
    home = client.get(reverse("core:home"), follow=True).content.decode()
    assert "Sub-holding manager" in home and fx.entities["B"].name not in home
    settings = client.get(reverse("accounts:settings")).content.decode()
    assert "Sub-holding manager" in settings and "NL20 Group NL Holdco" in settings
