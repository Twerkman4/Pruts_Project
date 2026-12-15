"""Key materials, ESRS E5-4 (step 24b, tasks/step-24b-key-materials.md). Expected values are calculated by hand in
the fixture. The group admin makes the list (owner decision, 11 December 2026)."""

import json
from decimal import Decimal
from pathlib import Path

import pytest
from django.urls import reverse

from access.policy import AccessDenied
from audit.models import AuditAction, AuditLogEntry
from calculations import materials
from datarequests import grid
from datarequests import services as dr
from datarequests.kinds import keys_of, label
from datarequests.models import QuestionCatalogue
from disclosures import services
from facts import services as facts
from tests.test_datarequests import DEADLINE, approved_dma

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "step24b_key_materials.json").read_text(encoding="utf-8"))
EXPECTED = FIXTURE["expected"]


@pytest.fixture
def period(fx):
    return fx.periods[("northwind", "fy2026")]


@pytest.fixture
def group(fx):
    return fx.groups["northwind"]


@pytest.fixture
def request_(fx, group, period):
    approved_dma(fx, period, ("E1.1", "E5.1"))
    return dr.start_request(fx.users["admin"], group, period, DEADLINE)


@pytest.fixture
def section(fx, group, period, request_):
    return services.start_section(fx.users["admin"], group, period, "E5")


@pytest.fixture
def listed(fx, section):
    return {m["name"]: services.save_key_material(fx.users["admin"], section, m["name"], m["description"], m["raw_materials"])
            for m in FIXTURE["materials"]}


@pytest.fixture
def answers(fx, request_, listed):
    users = {"A": fx.users["user_a"], "B": fx.users["user_b"]}
    rq = request_.requested_questions.get(question__key="E5_3")
    for a in FIXTURE["answers"]:
        for part in ("total", "secondary"):
            dr.save_answer(users[a["entity"]], fx.entities[a["entity"]], rq, kind=f"km{listed[a['material']].id}.{part}", value=a[part])
    return request_


def _check(t_, expected):
    assert (t_.total, t_.secondary, t_.secondary_share) == tuple(Decimal(expected[k]) for k in ("total", "secondary", "secondary_share"))
    got = {r.material.name: [r.total, r.share, r.secondary, r.secondary_share] for r in t_.rows}
    assert got == {name: [Decimal(v) for v in values] for name, values in expected["materials"].items()}


# Catalogue and list --------------------------------------------------------------------------------------------------

def test_catalogue_v6_adds_the_key_material_question(db):
    v5, v6 = (QuestionCatalogue.objects.get(version=v) for v in ("v5", "v6"))
    assert list(v6.questions.values_list("key", flat=True)) == list(v5.questions.values_list("key", flat=True)) + ["E5_3"]
    q = v6.questions.get(key="E5_3")
    assert (q.level, q.unit, q.sub_topic_codes, q.esrs_references, q.kinds) == ("entity", "t", ["E5.1"], ["E5-4"], [])


def test_the_group_admin_makes_the_list_with_audit(fx, section):
    m = services.save_key_material(fx.users["admin"], section, "Steel", "Sheet steel.", "")
    services.save_key_material(fx.users["admin"], section, "Steel", "Sheet and profile steel.", "", material=m)
    entries = AuditLogEntry.objects.filter(object_type="disclosures.KeyMaterial").order_by("id")
    assert [e.action for e in entries] == [AuditAction.CREATE, AuditAction.UPDATE]
    assert entries.last().old_value["description"] == "Sheet steel." and entries.last().new_value["description"] == "Sheet and profile steel."


@pytest.mark.parametrize("role", ["reviewer", "auditor", "manager_a", "user_a"])
def test_only_the_group_admin_changes_the_list(fx, section, role):
    with pytest.raises(AccessDenied):
        services.save_key_material(fx.users[role], section, "Steel", "Sheet steel.", "")


def test_a_key_material_needs_a_name_and_description_and_a_unique_name(fx, section):
    with pytest.raises(services.DisclosureError, match="key_material_fields"):
        services.save_key_material(fx.users["admin"], section, "Steel", " ", "")
    services.save_key_material(fx.users["admin"], section, "Steel", "Sheet steel.", "")
    with pytest.raises(services.DisclosureError, match="key_material_exists"):
        services.save_key_material(fx.users["admin"], section, "steel", "Again.", "")


def test_key_materials_only_in_e5(fx, group, period):
    approved_dma(fx, period, ("E1.1", "E3.1"))
    water = services.start_section(fx.users["admin"], group, period, "E3")
    with pytest.raises(services.DisclosureError):
        services.save_key_material(fx.users["admin"], water, "Steel", "Sheet steel.", "")


def test_a_key_material_with_answers_cannot_be_removed(fx, section, listed, answers):
    with pytest.raises(services.DisclosureError, match="key_material_in_use"):
        services.delete_key_material(fx.users["admin"], section, listed["Steel"])
    unused = services.save_key_material(fx.users["admin"], section, "Glass", "Glass panels.", "")
    services.delete_key_material(fx.users["admin"], section, unused)
    assert AuditLogEntry.objects.filter(object_type="disclosures.KeyMaterial", action=AuditAction.DELETE).count() == 1


def test_e5_cannot_be_approved_without_key_materials_when_inflows_are_material(fx, section):
    assert "disclosures.problem.no_key_materials" in [k for k, _ in services.problems(section)]
    services.save_key_material(fx.users["admin"], section, "Steel", "Sheet steel.", "")
    assert "disclosures.problem.no_key_materials" not in [k for k, _ in services.problems(section)]


def test_approval_record_holds_the_list(fx, section, listed):
    assert [m["name"] for m in services.content(section)["key_materials"]] == [m["name"] for m in FIXTURE["materials"]]


# Entity input --------------------------------------------------------------------------------------------------------

def test_the_question_waits_until_the_group_lists_materials(fx, request_, section):
    status = next(s for s in dr.entity_status(request_, fx.entities["A"]) if s.question.key == "E5_3")
    assert status.waiting_for_group and not status.complete
    (sec,) = grid.build(request_, fx.entities["A"], "E5")
    assert [s.question.key for s in sec.waiting] == ["E5_3"] and not [r for r in sec.rows if r.question.key == "E5_3"]


def test_one_row_per_material_and_part(fx, request_, listed):
    (sec,) = grid.build(request_, fx.entities["A"], "E5")
    rows = [r for r in sec.rows if r.question.key == "E5_3"]
    assert len(rows) == 6 and label(rows[0].kind) in {"Steel · Total weight", "Battery cells · Total weight", "Copper wire · Total weight"}


def test_a_weight_needs_a_listed_material(fx, request_, listed):
    rq = request_.requested_questions.get(question__key="E5_3")
    for kind in ("", "km999999.total", f"km{listed['Steel'].id}.other"):
        with pytest.raises(dr.DataRequestError, match="kind_required"):
            dr.save_answer(fx.users["user_a"], fx.entities["A"], rq, kind=kind, value="1")


def test_keys_follow_the_list(fx, request_, listed):
    rq = request_.requested_questions.get(question__key="E5_3")
    assert len(keys_of(rq.question, request_)) == 6


# Calculation and facts -----------------------------------------------------------------------------------------------

def test_totals_match_the_hand_calculation(fx, period, answers):
    listed = services.key_materials(period)
    rows = materials.values(answers, [fx.entities["A"], fx.entities["B"]])
    _check(materials.totals(listed, rows), EXPECTED["group"])
    _check(materials.totals(listed, [r for r in rows if r[0] == fx.entities["A"].id]), EXPECTED["A"])
    assert materials.problems(rows) == []


def test_secondary_above_total_is_listed(fx, answers, listed):
    rq = answers.requested_questions.get(question__key="E5_3")
    dr.save_answer(fx.users["user_b"], fx.entities["B"], rq, kind=f"km{listed['Battery cells'].id}.secondary", value="3")
    rows = materials.values(answers, [fx.entities["B"]])
    assert materials.problems(rows) == [(fx.entities["B"].id, listed["Battery cells"].id)]


def test_facts_carry_the_material_in_ud6(fx, group, period, answers):
    rows = facts.facts(fx.users["admin"], group, period)
    weights = [f for f in rows if f.datapoint == "ESRS26_E5-4_03"]
    assert len(weights) == 6 and {f.ud["ud6"] for f in weights} == {m["name"] for m in FIXTURE["materials"]}
    assert sum(f.amount for f in weights) == Decimal(EXPECTED["group"]["total"])
    assert sum(f.amount for f in rows if f.datapoint == "ESRS26_E5-4_04") == Decimal(EXPECTED["group"]["secondary"])
    totals = {f.entity: f.amount for f in rows if f.datapoint == "ESRS26_E5-4_02"}
    assert totals[fx.entities["A"].name] == Decimal(EXPECTED["A"]["total"])
    descriptions = [f.text for f in rows if f.datapoint == "ESRS26_E5-4_01"]
    assert "Battery cells: Lithium-ion cells for battery packs. (Cobalt, lithium, natural graphite)" in descriptions


def test_entity_facts_have_no_group_list_and_only_their_own_weights(fx, group, period, answers):
    rows = facts.facts(fx.users["user_b"], group, period, entity=fx.entities["B"])
    assert {f.entity for f in rows} == {fx.entities["B"].name}
    assert not [f for f in rows if f.datapoint == "ESRS26_E5-4_01"]


# Screens and access --------------------------------------------------------------------------------------------------

def test_pages(fx, client_for, group, period, section, answers):
    admin = client_for(fx.users["admin"])
    page = admin.get(reverse("calculations:materials_group", args=[group.id])).content.decode()
    assert "Key materials (E5-4)" in page and "222" in page and "90,1 %" in page and "25,2 %" in page
    lst = admin.get(reverse("disclosures:key_materials", args=[group.id, "E5", period.id])).content.decode()
    assert "Battery cells" in lst and "Add key material" in lst


def test_key_materials_page_posts(fx, client_for, group, period, section):
    admin = client_for(fx.users["admin"])
    url = reverse("disclosures:key_materials", args=[group.id, "E5", period.id])
    assert admin.post(url, {"name": "Steel", "description": "Sheet steel.", "raw_materials": ""}).status_code == 302
    assert [m.name for m in services.key_materials(period)] == ["Steel"]


def test_entity_users_see_only_their_own_key_materials(fx, client_for, group, period, answers):
    client = client_for(fx.users["user_a"])
    assert client.get(reverse("calculations:materials_entity", args=[fx.entities["A"].id])).status_code == 200
    assert client.get(reverse("calculations:materials_entity", args=[fx.entities["B"].id])).status_code == 403
    assert client.get(reverse("calculations:materials_group", args=[group.id])).status_code == 403
    assert client.get(reverse("disclosures:key_materials", args=[group.id, "E5", period.id])).status_code == 403


def test_other_tenant_cannot_see_key_materials(fx, client_for, group, period, answers):
    client = client_for(fx.users["other_admin"])
    assert client.get(reverse("calculations:materials_group", args=[group.id])).status_code in (403, 404)
    assert client.get(reverse("disclosures:key_materials", args=[group.id, "E5", period.id])).status_code in (403, 404)


def test_key_materials_page_is_only_for_e5(fx, client_for, group, period, section):
    assert client_for(fx.users["admin"]).get(reverse("disclosures:key_materials", args=[group.id, "E1", period.id])).status_code == 404
