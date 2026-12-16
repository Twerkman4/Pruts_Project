"""Entity codes and the process per sub-consolidation (step 82, SPEC 5.1).

The structure of the owner (fictional names): NL10 on top, DMA scopes NL20 and DE20, entities under them."""

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse

from audit.models import AuditLogEntry
from tenancy import services
from tenancy.models import UnitProcess
from tenancy.structure import entities_without_dma_scope


@pytest.fixture
def group(fx):
    return fx.groups["northwind"]


@pytest.fixture
def admin(fx):
    return fx.users["admin"]


@pytest.fixture
def structure(fx, group, admin):
    """NL20 (DMA scope) > [A, Plant (adds up) > [B]]; DE20 (DMA scope) has no entities yet."""
    services.update_group_settings(admin, group, code="NL10")
    nl20 = services.create_unit(admin, group, "Group NL Holdco", code="NL20", process=UnitProcess.DMA_SCOPE)
    de20 = services.create_unit(admin, group, "Group DE Holdco", code="DE20", process=UnitProcess.DMA_SCOPE)
    plant = services.create_unit(admin, group, "Plant", nl20)
    services.update_entity(admin, fx.entities["A"], code="NL01", unit=nl20)
    services.update_entity(admin, fx.entities["B"], code="NL02", unit=plant)
    return nl20, de20, plant


def test_codes_are_stored_and_shown(fx, group, structure):
    nl20, _, _ = structure
    group.refresh_from_db()
    assert group.code == "NL10" and nl20.label == "NL20 Group NL Holdco"
    fx.entities["A"].refresh_from_db()
    assert fx.entities["A"].label == f"NL01 {fx.entities['A'].name}"


def test_unit_and_entity_may_share_a_code_but_not_within_a_kind(fx, group, admin, structure):
    services.update_entity(admin, fx.entities["A"], code="NL20")  # entity NL20 under unit NL20: the holding's own data
    with pytest.raises(ValidationError):
        services.update_entity(admin, fx.entities["B"], code="NL20")
    with pytest.raises(ValidationError):
        services.create_unit(admin, group, "Other", code="NL20")


def test_dma_node_is_the_nearest_dma_scope_above(fx, structure):
    nl20, _, plant = structure
    assert fx.entities["A"].dma_node == nl20
    fx.entities["B"].refresh_from_db()
    assert fx.entities["B"].dma_node == nl20  # through the plain node 'Plant'
    assert plant.process == UnitProcess.NONE


def test_no_dma_scope_inside_another(fx, group, admin, structure):
    nl20, de20, plant = structure
    with pytest.raises(ValidationError):  # new scope under a scope
        services.update_unit(admin, plant, process=UnitProcess.DMA_SCOPE)
    with pytest.raises(ValidationError):  # moving a scope under a scope
        services.update_unit(admin, de20, parent=nl20)
    top = services.create_unit(admin, group, "Top", code="X1", process=UnitProcess.DMA_SCOPE)
    with pytest.raises(ValidationError):  # a scope under another scope, by moving the existing one
        services.update_unit(admin, nl20, parent=top)
    with pytest.raises(ValidationError):  # a scope above an existing scope, by setting the process
        services.update_unit(admin, services.create_unit(admin, group, "Above", code="X2"), process=UnitProcess.NONE)
        services.update_unit(admin, de20, parent=group.units.get(code="X2"))
        services.update_unit(admin, group.units.get(code="X2"), process=UnitProcess.DMA_SCOPE)
    # a plain node that holds a scope cannot move under another scope either
    holder = services.create_unit(admin, group, "Holder")
    services.update_unit(admin, de20, parent=holder)
    with pytest.raises(ValidationError):
        services.update_unit(admin, holder, parent=nl20)


def test_entities_without_dma_scope(fx, group, admin, structure):
    assert entities_without_dma_scope(group) == []  # A and B both sit under NL20
    services.update_entity(admin, fx.entities["B"], unit=None)
    assert entities_without_dma_scope(group) == [fx.entities["B"]]
    services.update_entity(admin, fx.entities["B"], is_active=False)
    assert entities_without_dma_scope(group) == []  # inactive entities get no warning


def test_no_warning_without_any_dma_scope(fx, group):
    assert entities_without_dma_scope(group) == []


def test_changes_are_in_the_audit_trail(fx, group, admin, structure):
    nl20, _, _ = structure
    services.update_unit(admin, nl20, code="NL21")
    entry = AuditLogEntry.objects.filter(object_id=str(nl20.pk), action="update").latest("id")
    assert entry.old_value["code"] == "NL20" and entry.new_value["code"] == "NL21"
    assert entry.new_value["process"] == "dma_scope"


def test_structure_screen_shows_codes_process_and_warning(fx, client_for, group, structure):
    page = client_for(fx.users["admin"]).get(reverse("tenancy:structure", args=[group.id])).content.decode()
    assert "NL20" in page and "DMA scope" in page and "Process in the tool" in page
    assert "Detailed information only" in page and "Group report" in page
    assert "no DMA scope above them" not in page  # both entities of the group are placed
    services.update_entity(fx.users["admin"], fx.entities["B"], unit=None)
    page = client_for(fx.users["admin"]).get(reverse("tenancy:structure", args=[group.id])).content.decode()
    assert "no DMA scope above them" in page


def test_unit_form_saves_process_and_refuses_nesting(fx, client_for, group, structure):
    nl20, _, plant = structure
    client = client_for(fx.users["admin"])
    url = reverse("tenancy:unit_edit", args=[group.id, plant.id])
    bad = client.post(url, {"name": plant.name, "code": "", "process": "dma_scope", "parent": nl20.id})
    assert bad.status_code == 200 and "cannot sit under another DMA scope" in bad.content.decode()
    plant.refresh_from_db()
    assert plant.process == UnitProcess.NONE


def test_only_the_group_admin_changes_codes_and_process(fx, client_for, group, structure):
    nl20, _, _ = structure
    url = reverse("tenancy:unit_edit", args=[group.id, nl20.id])
    for key in ("user_a", "reviewer", "auditor"):
        client = client_for(fx.users[key])
        assert client.get(url).status_code == 403
        assert client.post(url, {"name": nl20.name, "code": "HACK", "process": "none"}).status_code == 403
    nl20.refresh_from_db()
    assert nl20.code == "NL20" and nl20.process == UnitProcess.DMA_SCOPE


def test_a_form_without_process_keeps_the_process(fx, client_for, group, structure):
    nl20, _, _ = structure
    response = client_for(fx.users["admin"]).post(reverse("tenancy:unit_edit", args=[group.id, nl20.id]), {"name": "Renamed", "code": "NL20"})
    assert response.status_code == 302
    nl20.refresh_from_db()
    assert nl20.name == "Renamed" and nl20.process == UnitProcess.DMA_SCOPE
