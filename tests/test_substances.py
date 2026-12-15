"""Substances of concern and SVHC, ESRS E2-5 (step 30b, tasks/step-30b-substances.md). Expected values are calculated by
hand in the fixture. The hazard classes come from the owner's draft file (11 December 2026)."""

import json
from decimal import Decimal
from pathlib import Path

import pytest
from django.urls import reverse

from calculations import substances
from datarequests import grid
from datarequests import services as dr
from datarequests.kinds import label
from datarequests.models import QuestionCatalogue
from disclosures import pollutants as annex
from disclosures import services, structure
from esrs.catalogue import load
from facts import dimensions, mapping
from facts import services as facts
from tests.test_datarequests import DEADLINE, approved_dma

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "step30b_substances.json").read_text(encoding="utf-8"))
EXPECTED = FIXTURE["expected"]


def _dec(v):
    return None if v is None else Decimal(v)


@pytest.fixture
def period(fx):
    return fx.periods[("northwind", "fy2026")]


@pytest.fixture
def group(fx):
    return fx.groups["northwind"]


@pytest.fixture
def request_(fx, group, period):
    approved_dma(fx, period, ("E1.1", "E2.4"))
    return dr.start_request(fx.users["admin"], group, period, DEADLINE)


@pytest.fixture
def section(fx, group, period, request_):
    return services.start_section(fx.users["admin"], group, period, "E2")


@pytest.fixture
def switched_on(fx, section):
    for s in (structure.MAKES_SUBSTANCES, structure.USES_SUBSTANCES):
        services.set_switch(fx.users["admin"], section, s, True)
    section.refresh_from_db()
    return section


@pytest.fixture
def answers(fx, request_, switched_on):
    users = {"A": fx.users["user_a"], "B": fx.users["user_b"]}
    for a in FIXTURE["answers"]:
        rq = request_.requested_questions.get(question__key=a["question"])
        dr.save_answer(users[a["entity"]], fx.entities[a["entity"]], rq, kind=a["kind"], value=a["value"])
    return request_


def _keys(request, entity):
    (sec,) = grid.build(request, entity, "E2")
    return sorted({r.question.key for r in sec.rows})


# Reference and catalogue ---------------------------------------------------------------------------------------------

def test_hazard_classes_come_from_the_owners_draft_file(db):
    ref = annex.hazard_classes()
    assert ref.ids == [f"svhc0{n}" for n in range(1, 10)] and not ref.verified
    assert mapping.HAZARD_CLASSES == ref.ids and set(ref.ids) <= dimensions.MEMBERS["ud2"]


def test_kind_labels_follow_the_file(db):
    from core.texts import t

    for h in annex.hazard_classes().data["hazard_classes"]:
        assert t(f"kind.{h['id'].lower()}").startswith(h["hazard_class"])
    assert label("svhc06.procured") == "Toxic for reproduction, category 1B · Procured"


def test_catalogue_v11_adds_the_substances_questions(db):
    v10, v11 = (QuestionCatalogue.objects.get(version=v) for v in ("v10", "v11"))
    assert list(v11.questions.values_list("key", flat=True)) == list(v10.questions.values_list("key", flat=True)) + ["E2_3", "E2_4", "E2_5"]
    q3, q4, q5 = (v11.questions.get(key=k) for k in ("E2_3", "E2_4", "E2_5"))
    assert [k["key"] for k in q3.kinds] == [f"soc_{a}" for a in substances.SOC_ACTIONS]
    assert len(q4.kinds) == 9 * 4 and len(q5.kinds) == 9 * 2
    assert {q.unit for q in (q3, q4, q5)} == {"kg"} and all(q.sub_topic_codes == ["E2.4"] for q in (q3, q4, q5))


def test_datapoints_are_in_the_catalogue(db):
    catalogue = load()
    for (key, kind), d in mapping.QUESTION_KIND_DATAPOINT.items():
        if key in ("E2_3", "E2_4", "E2_5"):
            assert catalogue.datapoint(d)["data_type"] == "mass" and catalogue.datapoint(d)["dr"] == "E2-5"
    for d in ("ESRS26_E2-5_11", "ESRS26_E2-5_12"):
        assert catalogue.datapoint(d)["data_type"] == "narrative"


# Start questions of the group ----------------------------------------------------------------------------------------

def test_start_questions_need_sub_topic_e2_4(fx, group, period):
    approved_dma(fx, period, ("E1.1", "E2.1"))
    section = services.start_section(fx.users["admin"], group, period, "E2")
    assert not any(structure.switch_applies(s, section) for s in structure.E2_SWITCHES)


def test_entity_questions_wait_for_the_start_questions(fx, request_, section):
    assert "E2_3" not in _keys(request_, fx.entities["A"]) and "E2_5" not in _keys(request_, fx.entities["A"])
    services.set_switch(fx.users["admin"], section, structure.USES_SUBSTANCES, True)
    assert "E2_5" in _keys(request_, fx.entities["A"]) and "E2_3" not in _keys(request_, fx.entities["A"])
    services.set_switch(fx.users["admin"], section, structure.MAKES_SUBSTANCES, True)
    assert {"E2_3", "E2_4", "E2_5"} <= set(_keys(request_, fx.entities["A"]))


def test_svhc_names_are_asked_only_for_articles(fx, section):
    asks = structure.E2_NARRATIVE["E2-5"].asks
    assert not any(structure.applies(a, section) for a in asks)
    services.set_switch(fx.users["admin"], section, structure.SVHC_IN_ARTICLES, True)
    section.refresh_from_db()
    assert all(structure.applies(a, section) for a in asks)


@pytest.mark.parametrize("role", ["reviewer", "auditor", "manager_a", "user_a"])
def test_only_the_group_admin_answers_the_start_questions(fx, section, role):
    from access.policy import AccessDenied

    with pytest.raises(AccessDenied):
        services.set_switch(fx.users[role], section, structure.MAKES_SUBSTANCES, True)


# Calculation and facts -----------------------------------------------------------------------------------------------

def test_totals_match_the_hand_calculation(fx, answers):
    t_ = substances.totals(substances.values(answers, [fx.entities["A"], fx.entities["B"]]))
    g = EXPECTED["group"]
    assert t_.soc == {k: _dec(v) for k, v in g["soc"].items()}
    svhc = dict(t_.svhc)
    for h, row in g["svhc"].items():
        assert svhc[h] == {k: _dec(v) for k, v in row.items()}
    assert svhc["svhc01"] == {a: None for a in substances.SVHC_ACTIONS}
    assert t_.svhc_total == {k: _dec(v) for k, v in g["svhc_total"].items()}
    used = dict(t_.used)
    for h, row in g["used"].items():
        assert used[h] == {k: _dec(v) for k, v in row.items()}
    assert t_.used_total == {k: _dec(v) for k, v in g["used_total"].items()}
    b = substances.totals(substances.values(answers, [fx.entities["B"]]))
    assert (b.soc, b.svhc_total, b.used_total) == tuple({k: _dec(v) for k, v in EXPECTED["B"][p].items()}
                                                       for p in ("soc", "svhc_total", "used_total"))


def test_switched_off_answers_do_not_count(fx, section, answers):
    services.set_switch(fx.users["admin"], section, structure.MAKES_SUBSTANCES, False)
    t_ = substances.totals(substances.values(answers, [fx.entities["A"], fx.entities["B"]]))
    assert set(t_.soc.values()) == {None} and set(t_.svhc_total.values()) == {None}
    assert t_.used_total["used"] == Decimal(EXPECTED["group"]["used_total"]["used"])


def test_facts_carry_the_datapoint_and_the_hazard_class(fx, group, period, answers):
    rows = facts.facts(fx.users["admin"], group, period)
    svhc = [f for f in rows if f.datapoint == "ESRS26_E2-5_05"]
    assert {f.ud["ud2"] for f in svhc} == {"svhc02", "svhc06", "svhc07"} and {f.unit for f in svhc} == {"kg"}
    assert sum(f.amount for f in svhc) == Decimal(EXPECTED["group"]["svhc_total"]["procured"])
    assert sum(f.amount for f in rows if f.datapoint == "ESRS26_E2-5_01") == Decimal(EXPECTED["group"]["soc"]["procured"])
    assert sum(f.amount for f in rows if f.datapoint == "ESRS26_E2-5_10") == Decimal(EXPECTED["group"]["used_total"]["released"])
    assert all("ud2" not in f.ud for f in rows if f.datapoint == "ESRS26_E2-5_01")


def test_entity_facts_have_only_their_own_substances(fx, group, period, answers):
    rows = facts.facts(fx.users["user_b"], group, period, entity=fx.entities["B"])
    assert rows and {f.entity for f in rows} == {fx.entities["B"].name}


# Screens and access --------------------------------------------------------------------------------------------------

def test_pages_show_substances_and_the_draft_status(fx, client_for, group, answers):
    page = client_for(fx.users["admin"]).get(reverse("calculations:pollution_group", args=[group.id])).content.decode()
    assert "Substances of very high concern per main hazard class" in page and "452,25" in page
    assert "Toxic for reproduction, category 1B" in page and "list of SVHC hazard classes is a draft" in page


def test_entity_users_see_only_their_own_substances(fx, client_for, group, answers):
    client = client_for(fx.users["user_b"])
    page = client.get(reverse("calculations:pollution_entity", args=[fx.entities["B"].id])).content.decode()
    assert "112,25" in page and "452,25" not in page
    assert client.get(reverse("calculations:pollution_entity", args=[fx.entities["A"].id])).status_code == 403
    assert client.get(reverse("calculations:pollution_group", args=[group.id])).status_code == 403


def test_group_pages_show_the_start_questions_and_e2_5(fx, client_for, group, period, section):
    admin = client_for(fx.users["admin"])
    page = admin.get(reverse("disclosures:overview", args=[group.id, "E2"]) + f"?period={period.id}").content.decode()
    assert "manufacture, formulate or import substances" in page and "E2-5" in page
    services.set_switch(fx.users["admin"], section, structure.SVHC_IN_ARTICLES, True)
    page = admin.get(reverse("disclosures:narrative", args=[group.id, "E2", period.id, "E2-5"])).content.decode()
    assert "ESRS26_E2-5_11" in page and "ESRS26_E2-5_12" in page
