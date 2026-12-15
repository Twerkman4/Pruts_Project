"""Consolidation tree and "applies to" per material sub-topic (SPEC 5.1, 5.2, 5.3; tasks/step-09-structure-entity-materiality.md)."""

from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse

from access.policy import AccessDenied
from audit.models import AuditAction, AuditLogEntry
from calculations import consolidation
from datarequests import services as dr
from datarequests.services import DataRequestError
from materiality import services as dma_services
from materiality.services import DMARuleError
from tenancy import services as tenancy_services
from tenancy.models import ConsolidationUnit
from tenancy.structure import entity_ids_in_units, tree
from tests.test_calculations import answered, request_, run  # noqa: F401  (pytest fixtures)
from tests.test_datarequests import DEADLINE, keys, period  # noqa: F401  (pytest fixture and helpers)

MATERIAL = ("E1.1", "E1.3")
ALWAYS = ["P1", "P2"]
ALL_KEYS = ["P1", "P2", "E1_1", "E1_2", "E1_3", "E1_4", "E1_5", "E1_6", "E1_7", "E1_8", "E1_9",
            "E1_10", "E1_11", "E1_12", "E1_13"]  # catalogue v12 (step 57), v14 (step 64)


@pytest.fixture
def group(fx):
    return fx.groups["northwind"]


@pytest.fixture
def units(fx, group):
    """Manufacturing > Germany, with entity A in Manufacturing and B in Germany."""
    admin = fx.users["admin"]
    manufacturing = tenancy_services.create_unit(admin, group, "Manufacturing")
    germany = tenancy_services.create_unit(admin, group, "Germany", manufacturing)
    tenancy_services.update_entity(admin, fx.entities["A"], unit=manufacturing)
    tenancy_services.update_entity(admin, fx.entities["B"], unit=germany)
    return {"manufacturing": manufacturing, "germany": germany}


def draft_dma(fx, period, material=MATERIAL):  # noqa: F811
    admin = fx.users["admin"]
    dma = dma_services.start_assessment(admin, fx.groups["northwind"], period)
    for item in dma.items.select_related("sub_topic"):
        dma_services.assess_item(admin, item, 4 if item.code in material else 1, 1, "Workshop, 12 Nov 2026.")
    return dma


def items(dma, codes=MATERIAL):
    return [i for i in dma.items.select_related("sub_topic") if i.code in codes]


def start_with_scope(fx, period, units=(), entities=()):  # noqa: F811
    """Approve a DMA where E1.1 and E1.3 are material and apply only to the given units and entities."""
    admin = fx.users["admin"]
    dma = draft_dma(fx, period)
    for item in items(dma):
        dma_services.set_scope(admin, item, False, units, entities)
    dma_services.approve(admin, dma)
    return dr.start_request(admin, fx.groups["northwind"], period, DEADLINE)


def entity_keys(request, entity):
    return sorted(s.question.key for s in dr.entity_status(request, entity))


# Consolidation tree ------------------------------------------------------------------------------

def test_units_nest_and_entities_sit_in_them(fx, group, units):
    rows = tree(group)
    shown = [(r.get("unit") or r.get("entity")).name for r in rows]
    assert shown == ["Manufacturing", "Germany", "Northwind Antriebe GmbH", "Northwind Machining B.V."]
    assert [r["depth"] for r in rows] == [0, 1, 2, 1]
    assert entity_ids_in_units(group, [units["manufacturing"].id]) == {fx.entities["A"].id, fx.entities["B"].id}
    assert entity_ids_in_units(group, [units["germany"].id]) == {fx.entities["B"].id}


def test_unit_cannot_sit_under_itself(fx, units):
    admin = fx.users["admin"]
    with pytest.raises(ValidationError):
        tenancy_services.update_unit(admin, units["manufacturing"], parent=units["germany"])
    with pytest.raises(ValidationError):
        tenancy_services.update_unit(admin, units["germany"], parent=units["germany"])


def test_unit_and_entity_stay_in_their_own_group(fx, units):
    other = fx.users["other_admin"]
    other_group = fx.groups["othergroup"]
    with pytest.raises(ValidationError):
        tenancy_services.create_unit(other, other_group, "Mixed", units["manufacturing"])
    with pytest.raises(ValidationError):
        tenancy_services.update_entity(other, fx.entities["X"], unit=units["manufacturing"])
    with pytest.raises(AccessDenied):
        tenancy_services.create_unit(other, fx.groups["northwind"], "Not mine")


@pytest.mark.parametrize("user", ["reviewer", "auditor", "manager_a", "user_a"])
def test_only_the_group_admin_changes_the_tree(fx, group, user):
    with pytest.raises(AccessDenied):
        tenancy_services.create_unit(fx.users[user], group, "Leasing")


def test_tree_changes_are_logged(fx, units):
    unit = units["germany"]
    tenancy_services.update_unit(fx.users["admin"], unit, name="Germany and Austria")
    entry = AuditLogEntry.objects.filter(object_type="tenancy.ConsolidationUnit", object_id=str(unit.id), action=AuditAction.UPDATE).last()
    assert entry.old_value["name"] == "Germany" and entry.new_value["name"] == "Germany and Austria"
    moved = AuditLogEntry.objects.filter(object_type="tenancy.Entity", object_id=str(fx.entities["B"].id), action=AuditAction.UPDATE).last()
    assert moved.old_value["unit"] is None and moved.new_value["unit"] == units["germany"].id


@pytest.mark.parametrize("name, args", [("tenancy:structure", []), ("tenancy:unit_edit", ["unit"])])
def test_structure_screens_are_for_the_group_admin_only(fx, group, units, client_for, name, args):
    url = reverse(name, args=[group.id] + [units["germany"].id for _ in args])
    assert client_for(fx.users["admin"]).get(url).status_code == 200
    for user in ["reviewer", "auditor", "manager_a", "user_b", "other_admin"]:
        assert client_for(fx.users[user]).get(url).status_code in (403, 404)


def test_admin_adds_a_unit_and_moves_an_entity_on_screen(fx, group, client_for):
    client = client_for(fx.users["admin"])
    response = client.post(reverse("tenancy:structure", args=[group.id]), {"name": "Leasing", "parent": ""})
    assert response.status_code == 302
    unit = ConsolidationUnit.objects.get(group=group, name="Leasing")
    entity = fx.entities["A"]
    data = {"name": entity.name, "country": entity.country, "local_currency": entity.local_currency,
            "legal_identifier": entity.legal_identifier, "unit": unit.id, "is_active": "on"}
    assert client.post(reverse("tenancy:entity_edit", args=[group.id, entity.id]), data).status_code == 302
    entity.refresh_from_db()
    assert entity.unit == unit
    assert "Leasing" in client.get(reverse("tenancy:structure", args=[group.id])).content.decode()


# Applies to --------------------------------------------------------------------------------------

def test_default_applies_to_all_entities(fx, period):  # noqa: F811
    dma = draft_dma(fx, period)
    dma_services.approve(fx.users["admin"], dma)
    request = dr.start_request(fx.users["admin"], fx.groups["northwind"], period, DEADLINE)
    assert entity_keys(request, fx.entities["A"]) == sorted(ALL_KEYS)
    assert entity_keys(request, fx.entities["B"]) == sorted(ALL_KEYS)


def test_sub_topic_for_one_entity_only(fx, period):  # noqa: F811
    request = start_with_scope(fx, period, entities=[fx.entities["A"]])
    assert sorted(keys(request)) == sorted(ALL_KEYS)  # the group still asks every question
    assert entity_keys(request, fx.entities["A"]) == sorted(ALL_KEYS)
    assert entity_keys(request, fx.entities["B"]) == sorted(ALWAYS)


def test_unit_covers_entities_under_it_also_later_ones(fx, period, group, units):  # noqa: F811
    request = start_with_scope(fx, period, units=[units["germany"]])
    assert entity_keys(request, fx.entities["A"]) == sorted(ALWAYS)
    assert entity_keys(request, fx.entities["B"]) == sorted(ALL_KEYS)
    tenancy_services.update_entity(fx.users["admin"], fx.entities["A"], unit=units["germany"])
    assert entity_keys(request, fx.entities["A"]) == sorted(ALL_KEYS)


def test_entity_cannot_answer_a_question_that_does_not_apply(fx, period, client_for):  # noqa: F811
    request = start_with_scope(fx, period, entities=[fx.entities["A"]])
    rq = request.requested_questions.get(question__key="E1_7")
    with pytest.raises(DataRequestError) as exc:
        dr.save_answer(fx.users["user_b"], fx.entities["B"], rq, value=Decimal("100"))
    assert str(exc.value) == "answer.error.not_for_entity"
    url = reverse("datarequests:question", args=[fx.entities["B"].id, rq.id])
    assert client_for(fx.users["user_b"]).get(url).status_code == 404
    assert client_for(fx.users["user_a"]).get(reverse("datarequests:question", args=[fx.entities["A"].id, rq.id])).status_code == 200


def test_entity_with_only_always_questions_can_be_complete(fx, period):  # noqa: F811
    request = start_with_scope(fx, period, entities=[fx.entities["A"]])
    entity, user = fx.entities["B"], fx.users["user_b"]
    site = dr.add_site(user, entity, "Plant B1", "production", "DE")
    dr.save_answer(user, entity, request.requested_questions.get(question__key="P2"), site=site, text="28.11")
    assert dr.is_complete(request, entity)
    assert not dr.is_complete(request, fx.entities["A"])


def test_scope_rules(fx, period, units):  # noqa: F811
    dma = draft_dma(fx, period)
    item = items(dma)[0]
    with pytest.raises(DMARuleError):
        dma_services.set_scope(fx.users["admin"], item, False, [], [])
    with pytest.raises(DMARuleError):
        dma_services.set_scope(fx.users["admin"], item, False, [], [fx.entities["X"]])
    for user in ["reviewer", "auditor", "manager_a", "other_admin"]:
        with pytest.raises(AccessDenied):
            dma_services.set_scope(fx.users[user], item, True)
    dma_services.approve(fx.users["admin"], dma)
    with pytest.raises(AccessDenied):  # locked with the approval
        dma_services.set_scope(fx.users["admin"], item, False, [units["germany"]])


def test_scope_is_logged_and_stored_with_the_approval(fx, period, units):  # noqa: F811
    request = start_with_scope(fx, period, units=[units["germany"]], entities=[fx.entities["A"]])
    item = items(request.assessment)[0]
    entry = AuditLogEntry.objects.filter(object_type="materiality.SubTopicAssessment", object_id=str(item.id)).last()
    assert entry.old_value == {"applies_to": "all"}
    assert entry.new_value == {"applies_to_units": ["Germany"], "applies_to_entities": ["Northwind Machining B.V."]}
    results = {r["code"]: r for r in request.assessment.approval_record["results"]}
    expected = {"all": False, "units": [units["germany"].id], "entities": [fx.entities["A"].id]}
    assert results["E1.1"]["scope"] == expected and results["E1.3"]["scope"] == expected
    assert "scope" not in results["E1.2"]  # not material: no choice
    assert request.scopes == {"E1.1": expected, "E1.3": expected}


def test_scope_on_screen(fx, period, client_for):  # noqa: F811
    dma = draft_dma(fx, period)
    item = items(dma)[0]
    client = client_for(fx.users["admin"])
    url = reverse("materiality:item_scope", args=[fx.groups["northwind"].id, item.id])
    assert client.post(url, {"applies_to": "selected", "entities": [fx.entities["B"].id]}).status_code == 302
    item.refresh_from_db()
    assert not item.applies_to_all and list(item.applies_to_entities.all()) == [fx.entities["B"]]
    page = client.get(reverse("materiality:item_detail", args=[fx.groups["northwind"].id, item.id])).content.decode()
    assert "Northwind Antriebe GmbH" in page
    assert client_for(fx.users["reviewer"]).post(url, {"applies_to": "all"}).status_code == 403


def test_overview_shows_who_gets_each_question(fx, period, client_for):  # noqa: F811
    start_with_scope(fx, period, entities=[fx.entities["A"]])
    page = client_for(fx.users["admin"]).get(reverse("datarequests:overview", args=[fx.groups["northwind"].id])).content.decode()
    assert "Northwind Machining B.V." in page and "All entities" in page


# Subtotals and the entity step bar -------------------------------------------------------------

def test_unit_subtotal_is_the_sum_of_its_entities(fx, group, run):  # noqa: F811
    admin = fx.users["admin"]
    manufacturing = tenancy_services.create_unit(admin, group, "Manufacturing")
    germany = tenancy_services.create_unit(admin, group, "Germany", manufacturing)
    tenancy_services.update_entity(admin, fx.entities["B"], unit=germany)
    emissions, energy = list(run.emissions.all()), list(run.energy.all())
    rows = consolidation.per_structure(group, emissions, energy, run)
    by_name = {(r.get("unit") or r.get("entity")).name: r for r in rows}
    # Germany holds only B; Manufacturing holds Germany, so also only B. A sits directly under the group.
    assert by_name["Germany"]["totals"] == by_name["Northwind Antriebe GmbH"]["totals"]
    assert by_name["Manufacturing"]["totals"] == by_name["Northwind Antriebe GmbH"]["totals"]
    tenancy_services.update_entity(admin, fx.entities["A"], unit=manufacturing)
    rows = consolidation.per_structure(group, emissions, energy, run)
    assert rows[0]["unit"] == manufacturing and rows[0]["totals"] == consolidation.totals(emissions, energy)


def test_entity_page_shows_where_the_entity_stands(fx, period, client_for):  # noqa: F811
    start_with_scope(fx, period, entities=[fx.entities["A"]])
    page = client_for(fx.users["user_a"]).get(reverse("submissions:entity_detail", args=[fx.entities["A"].id])).content.decode()
    for label in ["Profile and sites", "Energy and direct emissions", "Review"]:
        assert label in page
    assert 'class="steps"' not in page  # step 65


def test_new_form_labels_exist():
    from core.texts import t
    from materiality.forms import ScopeForm
    from tenancy.forms import UnitForm

    for form in [UnitForm(), ScopeForm()]:
        for name in form.fields:
            assert t(f"{form.text_prefix}.{name}.label")


def test_other_tenant_cannot_set_scope_on_screen(fx, period, client_for):  # noqa: F811
    item = items(draft_dma(fx, period))[0]
    url = reverse("materiality:item_scope", args=[fx.groups["northwind"].id, item.id])
    assert client_for(fx.users["other_admin"]).post(url, {"applies_to": "all"}).status_code in (403, 404)
    assert client_for(fx.users["manager_a"]).post(url, {"applies_to": "all"}).status_code == 403
