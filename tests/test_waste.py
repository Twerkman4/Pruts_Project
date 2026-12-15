"""Waste, ESRS E5-5 (step 24, tasks/step-24-waste.md). Expected values are calculated by hand in the fixture."""

import json
from decimal import Decimal
from pathlib import Path

import pytest
from django.urls import reverse

from calculations import waste
from datarequests import services as dr
from datarequests.models import QuestionCatalogue
from disclosures import services, structure
from esrs.catalogue import load
from facts import dimensions as dim
from facts import mapping
from facts import services as facts
from tests.test_datarequests import DEADLINE, approved_dma

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "step24_waste.json").read_text(encoding="utf-8"))
EXPECTED = FIXTURE["expected"]
KEYS = ["E5_1", "E5_2"]


@pytest.fixture
def period(fx):
    return fx.periods[("northwind", "fy2026")]


@pytest.fixture
def group(fx):
    return fx.groups["northwind"]


@pytest.fixture
def request_(fx, group, period):
    approved_dma(fx, period, ("E1.1", "E5.3"))
    return dr.start_request(fx.users["admin"], group, period, DEADLINE)


@pytest.fixture
def users(fx):
    return {"A": fx.users["user_a"], "B": fx.users["user_b"]}


@pytest.fixture
def answers(fx, request_, users):
    for a in FIXTURE["answers"]:
        rq = request_.requested_questions.get(question__key=a["q"])
        dr.save_answer(users[a["entity"]], fx.entities[a["entity"]], rq, kind=a.get("kind", ""), value=a["value"],
                       text=a.get("text", ""))
    return request_


def _d(value):
    return None if value is None else Decimal(value)


def _summary(t_):
    return {"total": t_.total, **{g: t_.share(g) for g in waste.GROUPS}, "radioactive": t_.radioactive}


def _expected_summary(key):
    return {k: _d(EXPECTED[key][k]) for k in ("total", "diverted", "disposal", "unknown", "radioactive")}


# Catalogue -----------------------------------------------------------------------------------------------------------

def test_catalogue_v5_adds_the_waste_questions(db):
    v4, v5 = (QuestionCatalogue.objects.get(version=v) for v in ("v4", "v5"))
    assert list(v5.questions.values_list("key", flat=True)) == list(v4.questions.values_list("key", flat=True)) + KEYS
    q1, q2 = v5.questions.get(key="E5_1"), v5.questions.get(key="E5_2")
    assert (q1.level, q1.unit, q1.sub_topic_codes, q1.esrs_references, q1.evidence_required) == ("entity", "t", ["E5.3"], ["E5-5"], True)
    assert (q2.level, q2.unit, q2.sub_topic_codes, q2.esrs_references, q2.evidence_required) == ("entity", "kg", ["E5.3"], ["E5-5"], False)
    assert len(q1.kinds) == 14 and {k["unit"] for k in q1.kinds} == {"t"}
    assert [k["key"] for k in q1.kinds if k.get("text_required")] == ["hazardous.other_recovery", "non_hazardous.other_recovery"]


def test_waste_questions_only_when_waste_is_material(fx, period, group):
    approved_dma(fx, period, ("E1.1", "E5.1"))
    request = dr.start_request(fx.users["admin"], group, period, DEADLINE)
    assert not request.requested_questions.filter(question__key__in=KEYS, is_required=True).exists()


def test_waste_questions_come_in_their_own_grid_with_14_cells(fx, request_):
    from datarequests import grid

    assert grid.topics_for(request_, fx.entities["A"]) == [grid.PROFILE_TOPIC, "E1", "E5"]
    (section,) = grid.build(request_, fx.entities["A"], "E5")
    waste_rows = [r for r in section.rows if r.question.key == "E5_1"]
    assert len(waste_rows) == 14 and len([r for r in section.rows if r.question.key == "E5_2"]) == 1
    assert [r.kind for r in waste_rows if r.has_text] == ["hazardous.other_recovery", "non_hazardous.other_recovery"]


def test_other_recovery_needs_a_short_text(fx, request_, users):
    rq = request_.requested_questions.get(question__key="E5_1")
    with pytest.raises(dr.DataRequestError, match="answer.error.text_required"):
        dr.save_answer(users["A"], fx.entities["A"], rq, kind="hazardous.other_recovery", value="1")
    dr.save_answer(users["A"], fx.entities["A"], rq, kind="hazardous.recycling", value="1")  # no text needed here


def test_every_waste_datapoint_is_in_the_catalogue(db):
    catalogue = load()
    assert mapping.question_datapoint("E5_1") == waste.DATAPOINTS["total"] == "ESRS26_E5-5_06"
    assert mapping.question_datapoint("E5_2") == waste.DATAPOINTS["radioactive"] == "ESRS26_E5-5_10"
    types = {k: catalogue.datapoint(d)["data_type"] for k, d in waste.DATAPOINTS.items()}
    assert types == {"total": "mass", "diverted": "percent", "disposal": "percent", "unknown": "percent", "radioactive": "mass"}


# Calculation ---------------------------------------------------------------------------------------------------------

def test_waste_totals_match_the_hand_calculation(fx, answers):
    rows = waste.entities(answers, [fx.entities["A"], fx.entities["B"]])
    group_total = waste.totals(rows)
    assert _summary(group_total) == _expected_summary("group")
    assert [e.name for e in group_total.incomplete] == [fx.entities[k].name for k in EXPECTED["incomplete"]]
    for key in ("A", "B"):
        assert _summary(waste.totals([r for r in rows if r.entity.id == fx.entities[key].id])) == _expected_summary(key)


def test_breakdowns_by_hazardousness_and_treatment(fx, answers):
    t_ = waste.totals(waste.entities(answers, [fx.entities["A"]]))
    for hazard in waste.HAZARDS:
        e = EXPECTED["A"][hazard]
        assert t_.tonnes(hazard) == Decimal(e["tonnes"])
        assert {g: t_.share(g, hazard) for g in waste.GROUPS} == {g: Decimal(e[g]) for g in waste.GROUPS}
    assert {tr: t_.treatment_share(tr) for tr in waste.TREATMENTS} == {k: Decimal(v) for k, v in EXPECTED["A"]["treatments"].items()}


def test_shares_are_rounded_half_up_each_on_its_own(db):
    assert waste.percentage(Decimal("1"), Decimal("8")) == Decimal("12.5")  # exactly 12.5
    assert waste.percentage(Decimal("1"), Decimal("16")) == Decimal("6.3")  # 6.25 rounds up
    assert waste.percentage(Decimal("1"), Decimal("0")) is None and waste.percentage(None, Decimal("1")) is None


def test_empty_is_not_delivered_and_0_is(fx, request_, users):
    rq = request_.requested_questions.get(question__key="E5_1")
    assert waste.entities(request_, [fx.entities["A"]]) == []
    for kind in rq.question.kind_keys:
        dr.save_answer(users["A"], fx.entities["A"], rq, kind=kind, value="0", text="None")
    t_ = waste.totals(waste.entities(request_, [fx.entities["A"]]))
    assert t_.total == Decimal("0") and t_.share("diverted") is None and t_.incomplete == []


# Group disclosures ---------------------------------------------------------------------------------------------------

def test_e5_asks_circular_principles_and_waste_streams(fx, group, period, request_):
    section = services.start_section(fx.users["admin"], group, period, "E5")
    asks = {code: [a.datapoint_id for a in r.asks] for code, r in structure.narrative_for("E5").items()}
    assert asks == {"E5-1": ["ESRS26_E5-1_01"], "E5-5": ["ESRS26_E5-5_05"]}
    problems = services.problems(section)
    assert ("disclosures.problem.question_open", "disclosures.switch.applies_circular_principles") in problems
    assert [label for k, label in problems if k == "disclosures.problem.datapoint_open"] == ["ESRS26_E5-5_05"]


def test_e5_1_starts_with_a_yes_or_no(fx, group, period, request_):
    """Owner, 11 December 2026: first a yes/no, then the text of E5-1_01 only for yes."""
    section = services.start_section(fx.users["admin"], group, period, "E5")
    services.set_switch(fx.users["admin"], section, "applies_circular_principles", True)
    assert "ESRS26_E5-1_01" in [label for k, label in services.problems(section) if k == "disclosures.problem.datapoint_open"]
    services.set_switch(fx.users["admin"], section, "applies_circular_principles", False)
    problems = services.problems(section)
    assert "ESRS26_E5-1_01" not in [label for _, label in problems]
    assert ("disclosures.problem.question_open", "disclosures.switch.applies_circular_principles") not in problems
    with pytest.raises(services.DisclosureError):
        services.set_switch(fx.users["admin"], section, "has_transition_plan", True)  # an E1 question


# Facts ---------------------------------------------------------------------------------------------------------------

def test_waste_answer_facts_carry_hazardousness_and_treatment(fx, group, period, answers):
    rows = [f for f in facts.facts(fx.users["admin"], group, period) if f.datapoint == "ESRS26_E5-5_06"]
    assert len(rows) == 17  # 14 cells of A, 3 of B
    assert all(f.ud["ud2"] in dim.MEMBERS["ud2"] and f.ud["ud7"] in dim.MEMBERS["ud7"] and f.unit == "t" for f in rows)
    assert sum(f.amount for f in rows) == Decimal(EXPECTED["group"]["total"])
    radioactive = [f for f in facts.facts(fx.users["admin"], group, period) if f.datapoint == "ESRS26_E5-5_10"]
    assert [(f.entity, f.amount, f.unit) for f in radioactive] == [(fx.entities["A"].name, Decimal("0"), "kg")]


def test_waste_share_facts_per_entity(fx, group, period, answers):
    rows = {(f.entity, f.datapoint, tuple(sorted((k, v) for k, v in f.ud.items() if k != "ud5"))): f.amount
            for f in facts.facts(fx.users["admin"], group, period) if f.method == "share_of_total_waste"}
    a = fx.entities["A"].name
    assert rows[(a, "ESRS26_E5-5_07", ())] == Decimal(EXPECTED["A"]["diverted"])
    assert rows[(a, "ESRS26_E5-5_08", (("ud2", "hazardous"),))] == Decimal(EXPECTED["A"]["hazardous"]["disposal"])
    assert rows[(a, "ESRS26_E5-5_07", (("ud7", "recycling"),))] == Decimal(EXPECTED["A"]["treatments"]["recycling"])
    assert rows[(a, "ESRS26_E5-5_09", ())] == Decimal(EXPECTED["A"]["unknown"])
    assert rows[(fx.entities["B"].name, "ESRS26_E5-5_07", ())] == Decimal(EXPECTED["B"]["diverted"])


def test_entity_facts_have_only_their_own_waste(fx, group, period, answers):
    rows = facts.facts(fx.users["user_b"], group, period, entity=fx.entities["B"])
    assert rows and {f.entity for f in rows} == {fx.entities["B"].name}


# Screens and access --------------------------------------------------------------------------------------------------

def test_waste_pages(fx, client_for, group, answers):
    admin = client_for(fx.users["admin"])
    page = admin.get(reverse("calculations:waste_group", args=[group.id])).content.decode()
    assert "Waste metrics (E5-5)" in page and "102,5" in page and "57,1 %" in page and fx.entities["B"].name in page
    assert "These entities have not filled in all 14 waste cells yet" in page
    entity_page = admin.get(reverse("calculations:waste_entity", args=[fx.entities["A"].id])).content.decode()
    assert "92,5" in entity_page and "55,1 %" in entity_page


def test_menu_links_to_waste_when_e5_is_material(fx, client_for, group, answers):
    services.start_section(fx.users["admin"], group, answers.period, "E5")
    home = client_for(fx.users["admin"]).get(reverse("core:home")).content.decode()
    assert reverse("calculations:waste_group", args=[group.id]) in home


def test_entity_users_see_only_their_own_waste(fx, client_for, group, answers):
    client = client_for(fx.users["user_a"])
    assert client.get(reverse("calculations:waste_entity", args=[fx.entities["A"].id])).status_code == 200
    assert client.get(reverse("calculations:waste_entity", args=[fx.entities["B"].id])).status_code == 403
    assert client.get(reverse("calculations:waste_group", args=[group.id])).status_code == 403


def test_other_tenant_cannot_see_waste(fx, client_for, group, answers):
    client = client_for(fx.users["other_admin"])
    assert client.get(reverse("calculations:waste_group", args=[group.id])).status_code in (403, 404)
    assert client.get(reverse("calculations:waste_entity", args=[fx.entities["A"].id])).status_code in (403, 404)


def test_answers_are_logged(fx, answers):
    from audit.models import AuditAction, AuditLogEntry

    created = AuditLogEntry.objects.filter(action=AuditAction.CREATE, object_type="datarequests.Answer")
    assert created.count() >= len(FIXTURE["answers"])


def test_e5_overview_shows_the_start_question(fx, client_for, group, period, request_):
    services.start_section(fx.users["admin"], group, period, "E5")
    page = client_for(fx.users["admin"]).get(reverse("disclosures:overview", args=[group.id, "E5"]) + f"?period={period.id}").content.decode()
    assert "Does the group apply circular economy principles" in page
