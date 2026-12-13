"""Entity tree like OneStream (step 45, SPEC 5.1): nodes that add up are '<name> (cons)', an entity keeps its own name,
and the holding entity (same name as its sub-consolidation) comes first under it. Display only."""

import pytest
from django.urls import reverse

from tenancy import services as tenancy_services
from tenancy.structure import tree
from tenancy.views import tree_view


@pytest.fixture
def group(fx):
    return fx.groups["northwind"]


@pytest.fixture
def holding(fx, group):
    """Holding A (cons) > [Holding A, Plant (cons) > [B]], with entity A as the holding's own figures."""
    admin = fx.users["admin"]
    unit = tenancy_services.create_unit(admin, group, "Holding A")
    plant = tenancy_services.create_unit(admin, group, "Plant", unit)
    tenancy_services.update_entity(admin, fx.entities["A"], name="Holding A", unit=unit)
    tenancy_services.update_entity(admin, fx.entities["B"], unit=plant)
    return unit, plant


def test_cons_names(fx, group, holding):
    unit, plant = holding
    assert group.cons_name == f"{group.name} (cons)"
    assert unit.cons_name == "Holding A (cons)" and plant.cons_name == "Plant (cons)"


def test_holding_entity_first_and_tree_lines(fx, group, holding):
    rows = tree_view(tree(group))
    names = [r["unit"].cons_name if "unit" in r else r["entity"].name for r in rows]
    assert names == ["Holding A (cons)", "Holding A", "Plant (cons)", fx.entities["B"].name]
    assert rows[1]["holding"] is True
    assert [r["lines"] for r in rows] == ["└─ ", "   ├─ ", "   └─ ", "      └─ "]
    assert [r["parent"] for r in rows] == ["g", rows[0]["key"], rows[0]["key"], rows[2]["key"]]


def test_structure_page_shows_the_tree(fx, client_for, group, holding):
    page = client_for(fx.users["admin"]).get(reverse("tenancy:structure", args=[group.id])).content.decode()
    assert f"{group.name} (cons)" in page and "Holding A (cons)" in page
    assert "core/tree.js" in page and 'data-parent="g"' in page
    assert client_for(fx.users["user_a"]).get(reverse("tenancy:structure", args=[group.id])).status_code == 403


def test_excel_tree_rows(fx, group, holding):
    from facts.xlsx import tree_rows

    rows = tree_rows(group, list(group.entities.order_by("name")))
    assert [(label, own) for label, _, _, own in rows] == [
        (f"{group.name} (cons)", group.name), ("Holding A (cons)", None), ("Holding A", "Holding A"),
        ("Plant (cons)", None), (fx.entities["B"].name, fx.entities["B"].name)]
