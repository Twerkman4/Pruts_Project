"""Water, ESRS E3 (step 23, tasks/step-23-water.md). Expected values are calculated by hand in the fixture."""

import json
from decimal import Decimal
from pathlib import Path

import pytest
from django.urls import reverse

from access.policy import AccessDenied
from audit.models import AuditAction, AuditLogEntry
from calculations import water
from datarequests import services as dr
from datarequests.models import QuestionCatalogue
from disclosures import services
from disclosures.models import Action as GroupAction
from esrs.catalogue import load
from facts import mapping
from facts import services as facts
from tests.test_datarequests import DEADLINE, approved_dma

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "step23_water.json").read_text(encoding="utf-8"))
KEYS = ["E3_1", "E3_2", "E3_3", "E3_4"]


@pytest.fixture
def period(fx):
    return fx.periods[("northwind", "fy2026")]


@pytest.fixture
def group(fx):
    return fx.groups["northwind"]


@pytest.fixture
def request_(fx, group, period):
    approved_dma(fx, period, ("E1.1", "E3.1"))
    return dr.start_request(fx.users["admin"], group, period, DEADLINE)


@pytest.fixture
def sites(fx, request_):
    users = {"A": fx.users["user_a"], "B": fx.users["user_b"]}
    out = {s["name"]: dr.add_site(users[s["entity"]], fx.entities[s["entity"]], s["name"], s["site_type"], s["country"])
           for s in FIXTURE["sites"]}
    for a in FIXTURE["answers"]:
        rq = request_.requested_questions.get(question__key=a["q"])
        dr.save_answer(users[a["entity"]], fx.entities[a["entity"]], rq, site=out[a["site"]], value=a["value"])
    return out


@pytest.fixture
def section(fx, group, period, request_):
    return services.start_section(fx.users["admin"], group, period, "E3")


@pytest.fixture
def marked(fx, section, sites):
    for s in FIXTURE["sites"]:
        services.set_water_stress(fx.users["admin"], section, sites[s["name"]], s["water_stress"], "WRI Aqueduct 4.0, baseline water stress.")
    return section


def _decimals(totals):
    return {m: (None if v is None else v.normalize()) for m, v in totals.items()}


def _expected(key):
    return {m: (None if v is None else Decimal(v).normalize()) for m, v in FIXTURE["expected"][key].items()}


# Catalogue -----------------------------------------------------------------------------------------------------------

def test_catalogue_v4_adds_the_water_questions(db):
    v3, v4 = (QuestionCatalogue.objects.get(version=v) for v in ("v3", "v4"))
    assert list(v4.questions.values_list("key", flat=True)) == list(v3.questions.values_list("key", flat=True)) + KEYS
    for q in v4.questions.filter(key__in=KEYS):
        assert (q.level, q.unit, q.sub_topic_codes, q.esrs_references) == ("site", "m3", ["E3.1"], ["E3-4"])
    assert v4.questions.get(key="E3_1").evidence_required and not v4.questions.get(key="E3_2").evidence_required


def test_water_questions_only_when_water_is_material(fx, period, group):
    approved_dma(fx, period, ("E1.1",))
    request = dr.start_request(fx.users["admin"], group, period, DEADLINE)
    assert not request.requested_questions.filter(question__key__in=KEYS, is_required=True).exists()


def test_water_questions_come_in_their_own_grid(fx, request_, sites):
    from datarequests import grid

    assert grid.topics_for(request_, fx.entities["A"]) == [grid.PROFILE_TOPIC, "E1", "E3"]
    profile, section = grid.build(request_, fx.entities["A"], "E3")
    rows = section.rows
    assert {r.question.key for r in rows} == set(KEYS) and len(rows) == 8  # 2 sites x 4 questions


def test_every_water_question_maps_to_its_datapoint(db):
    catalogue = load()
    for key, datapoint in [("E3_1", "E3-4_03"), ("E3_2", "E3-4_04"), ("E3_3", "E3-4_05"), ("E3_4", "E3-4_06")]:
        assert mapping.question_datapoint(key) == f"ESRS26_{datapoint}"
    for datapoint in water.DATAPOINTS.values():
        assert catalogue.datapoint(datapoint)["data_type"] == "volume"


# Calculation ---------------------------------------------------------------------------------------------------------

def test_water_totals_match_the_hand_calculation(fx, request_, sites, marked, period):
    stress = services.water_stress_site_ids(period)
    rows = water.sites(request_, [fx.entities["A"], fx.entities["B"]], stress)
    total = water.totals(rows)
    assert _decimals(total.totals) == _expected("group")
    assert [s.site.name for s in total.negative_sites] == FIXTURE["expected"]["negative_sites"]
    assert [s.site.name for s in total.open_sites] == FIXTURE["expected"]["open_sites"]
    for key in ("A", "B"):
        assert _decimals(water.totals([r for r in rows if r.entity_id == fx.entities[key].id]).totals) == _expected(key)


def test_an_empty_value_is_not_delivered_and_0_is(fx, request_, sites, period):
    rows = water.sites(request_, [fx.entities["B"]])
    office = next(r for r in rows if r.site.name == "Office B2")
    plant = next(r for r in rows if r.site.name == "Plant B1")
    assert office.consumption is None and "discharge" not in office.values
    assert plant.values["recycled"] == Decimal("0")


def test_consumption_in_water_stress_is_0_when_no_site_is_marked(fx, request_, sites):
    total = water.totals(water.sites(request_, [fx.entities["A"]]))
    assert total.totals["consumption"] == Decimal("730.5") and total.totals["consumption_water_stress"] == Decimal("0")


# Water stress marks --------------------------------------------------------------------------------------------------

def test_marks_are_logged_and_need_a_basis(fx, section, sites):
    admin = fx.users["admin"]
    with pytest.raises(services.DisclosureError, match="basis_required"):
        services.set_water_stress(admin, section, sites["Plant A1"], True, " ")
    services.set_water_stress(admin, section, sites["Plant A1"], True, "WRI Aqueduct, High.")
    services.set_water_stress(admin, section, sites["Plant A1"], False, "Local water authority: no stress.")
    entries = AuditLogEntry.objects.filter(object_type="disclosures.WaterStressSite").order_by("id")
    assert [e.action for e in entries] == [AuditAction.CREATE, AuditAction.UPDATE]
    assert entries.last().old_value == {"in_area": True, "basis": "WRI Aqueduct, High."}


def test_only_the_group_admin_marks_sites(fx, section, sites):
    for role in ["reviewer", "auditor", "manager_a", "user_a"]:
        with pytest.raises(AccessDenied):
            services.set_water_stress(fx.users[role], section, sites["Plant A1"], True, "x")


def test_marks_only_in_the_water_section(fx, group, period, request_, sites):
    climate = services.start_section(fx.users["admin"], group, period, "E1")
    with pytest.raises(services.DisclosureError):
        services.set_water_stress(fx.users["admin"], climate, sites["Plant A1"], True, "x")


def test_every_site_must_be_marked_before_approval(fx, section, sites):
    problems = [label for key, label in services.problems(section) if key == "disclosures.problem.water_stress_unmarked"]
    assert len(problems) == 4 and any(p.endswith("· Plant A1") for p in problems)


def test_approved_record_holds_the_marks(fx, marked):
    admin = fx.users["admin"]
    for kind in ("policies", "actions", "targets"):
        services.set_no_items_reason(admin, marked, kind, "Planned for 2028.")
    services.save_answer(admin, marked, "ESRS26_E3-1_01", text="no")
    services.approve(admin, marked)
    marked.refresh_from_db()
    assert len(marked.approval_record["water_stress_sites"]) == 4


def test_e3_1_asks_one_yes_or_no(fx, section):
    assert [k for k, label in services.problems(section) if label == "ESRS26_E3-1_01"] == ["disclosures.problem.datapoint_open"]


def test_an_action_can_be_related_to_water_stress_in_e3_only(fx, group, period, section):
    fields = {"name": "Rainwater tanks", "description": "Collect rainwater.", "timeframe": "2027", "scope": "Plant A1.",
              "expected_outcomes": "Less tap water.", "resources_type": "", "preconditions": "", "resources_amount_eur": None,
              "resources_line_item": "", "future_resources_min_eur": None, "future_resources_max_eur": None,
              "related_to_water_stress": True}
    action = services.save_item(fx.users["admin"], section, GroupAction, fields, {})
    assert action.related_to_water_stress
    climate = services.start_section(fx.users["admin"], group, period, "E1")
    with pytest.raises(services.DisclosureError, match="water_stress_only_e3"):
        services.save_item(fx.users["admin"], climate, GroupAction, {**fields, "kind": "adaptation"}, {})


# Facts and screens ---------------------------------------------------------------------------------------------------

def test_facts_hold_consumption_per_site(fx, group, period, marked):
    rows = [f for f in facts.facts(fx.users["admin"], group, period) if f.datapoint.startswith("ESRS26_E3-4")]
    by = {(f.datapoint, f.site): f.amount for f in rows}
    assert by[("ESRS26_E3-4_01", "Plant A1")] == Decimal("720") and by[("ESRS26_E3-4_02", "Plant A1")] == Decimal("720")
    assert ("ESRS26_E3-4_02", "Office A2") not in by and ("ESRS26_E3-4_01", "Plant B1") not in by
    assert by[("ESRS26_E3-4_03", "Office B2")] == Decimal("150")


def test_entity_facts_have_only_their_own_water(fx, group, period, marked):
    rows = facts.facts(fx.users["user_b"], group, period, entity=fx.entities["B"])
    assert rows and all(f.entity == fx.entities["B"].name for f in rows)


def test_water_pages(fx, client_for, group, marked):
    admin = client_for(fx.users["admin"])
    page = admin.get(reverse("calculations:water_group", args=[group.id])).content.decode()
    assert "Water consumption in areas with water stress" in page and "Plant B1" in page
    assert "Water metrics (E3-4)" in admin.get(reverse("core:home")).content.decode()
    stress = admin.get(reverse("disclosures:water_stress", args=[group.id, "E3", marked.period.id])).content.decode()
    assert "WRI Aqueduct 4.0" in stress


def test_entity_users_see_only_their_own_water(fx, client_for, group, marked):
    client = client_for(fx.users["user_a"])
    assert client.get(reverse("calculations:water_entity", args=[fx.entities["A"].id])).status_code == 200
    assert client.get(reverse("calculations:water_entity", args=[fx.entities["B"].id])).status_code == 403
    assert client.get(reverse("calculations:water_group", args=[group.id])).status_code == 403
    assert client.get(reverse("disclosures:water_stress", args=[group.id, "E3", marked.period.id])).status_code == 403


def test_water_stress_page_is_only_for_e3(fx, client_for, group, period, marked):
    services.start_section(fx.users["admin"], group, period, "E1")
    assert client_for(fx.users["admin"]).get(reverse("disclosures:water_stress", args=[group.id, "E1", period.id])).status_code == 404
