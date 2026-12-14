"""Step 53: move entities and sub-consolidations in the consolidation tree (drag and drop or Move to)."""

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse

from access.policy import AccessDenied
from audit.models import AuditAction, AuditLogEntry
from core.texts import t
from tenancy import services
from tenancy.models import ConsolidationUnit


@pytest.fixture
def group(fx):
    return fx.groups["northwind"]


@pytest.fixture
def units(fx, group):
    admin = fx.users["admin"]
    holding = services.create_unit(admin, group, "Intermediate Holding", None)
    europe = services.create_unit(admin, group, "Europe", None)
    return holding, europe


def _move(client, group, node, target):
    return client.post(reverse("tenancy:structure_move", args=[group.id]), {"node": node, "target": target})


def test_group_admin_moves_an_entity_and_a_unit_and_it_is_logged(fx, client_for, group, units):
    holding, europe = units
    admin = client_for(fx.users["admin"])
    a = fx.entities["A"]
    assert _move(admin, group, f"e{a.id}", f"u{holding.id}").status_code == 302
    a.refresh_from_db()
    assert a.unit == holding
    assert _move(admin, group, f"u{holding.id}", f"u{europe.id}").status_code == 302
    holding.refresh_from_db()
    a = type(a).objects.get(pk=a.pk)
    assert holding.parent == europe and a.units() == [holding, europe]
    assert AuditLogEntry.objects.filter(object_type="tenancy.ConsolidationUnit", object_id=str(holding.id), action=AuditAction.UPDATE).exists()
    assert AuditLogEntry.objects.filter(object_type="tenancy.Entity", object_id=str(a.id), action=AuditAction.UPDATE).exists()
    assert _move(admin, group, f"e{a.id}", "g").status_code == 302
    a.refresh_from_db()
    assert a.unit is None


def test_a_unit_cannot_go_under_itself_or_its_own_child(fx, group, units):
    holding, europe = units
    admin = fx.users["admin"]
    services.move_in_structure(admin, group, f"u{holding.id}", f"u{europe.id}")
    with pytest.raises(ValidationError):
        services.move_in_structure(admin, group, f"u{europe.id}", f"u{holding.id}")
    with pytest.raises(ValidationError):
        services.move_in_structure(admin, group, f"u{europe.id}", f"u{europe.id}")
    europe.refresh_from_db()
    assert europe.parent is None


def test_a_node_of_another_group_or_a_bad_key_is_refused(fx, client_for, group, units):
    other_group = fx.groups["othergroup"]
    foreign = ConsolidationUnit.objects.create(group=other_group, name="Foreign")
    a = fx.entities["A"]
    for node, target in ((f"e{a.id}", f"u{foreign.id}"), ("x1", "g"), (f"e{a.id}", "u"), ("e999999", "g")):
        with pytest.raises(ValidationError):
            services.move_in_structure(fx.users["admin"], group, node, target)
    page = _move(client_for(fx.users["admin"]), group, f"e{a.id}", f"u{foreign.id}")
    assert page.status_code == 302
    a.refresh_from_db()
    assert a.unit_id != foreign.id


@pytest.mark.parametrize("role", ["reviewer", "auditor", "manager_a", "user_a", "other_admin"])
def test_only_the_group_admin_moves(fx, client_for, group, units, role):
    holding, _ = units
    a = fx.entities["A"]
    assert _move(client_for(fx.users[role]), group, f"e{a.id}", f"u{holding.id}").status_code in (403, 404)
    with pytest.raises(AccessDenied):
        services.move_in_structure(fx.users[role], group, f"e{a.id}", f"u{holding.id}")
    a.refresh_from_db()
    assert a.unit_id != holding.id


def test_structure_page_offers_drag_and_drop_and_move_to(fx, client_for, group, units):
    page = client_for(fx.users["admin"]).get(reverse("tenancy:structure", args=[group.id])).content.decode()
    assert 'draggable="true"' in page and 'data-drop="g"' in page and 'id="drag-move"' in page
    assert t("consolidation.move_to") in page and "structure_move.js" in page
