"""S1-7 split by the EEA (step 27f, tasks/step-27f-eea-split.md). The EEA list is the owner's Excel file in
reference/lists/, without an external link. Expected values come from the hand-calculated fixture of step 27: A (NL) 70
employees, 55 under a collective bargaining agreement (78.6 %), 60 with workers' representatives (85.7 %); B (DE) 50
employees, 50 covered (100.0 %), 0 with representatives (0.0 %)."""

import json
from decimal import Decimal
from pathlib import Path

import pytest
from django.conf import settings
from django.urls import reverse

from calculations import eea, workforce
from esrs.catalogue import load, where_in_tool
from facts import services as facts
from tests.test_workforce import FIXTURE, _save, answers, group, period, request_, users  # noqa: F401

REPO = Path(settings.REPO_DIR)


def _total(fx, request):
    return workforce.totals(workforce.entities(request, [fx.entities["A"], fx.entities["B"]]))


def _move_b(fx, country):
    entity = fx.entities["B"]
    entity.country = country
    entity.save()
    return entity


# Reference list ------------------------------------------------------------------------------------------------------

def test_eea_list_has_30_countries():
    codes = eea.countries()
    assert len(codes) == 30
    assert {"NL", "DE", "GR", "BG", "IS", "LI", "NO"} <= codes
    assert not {"CH", "GB", "TR", "US", "EL"} & codes
    assert eea.is_eea("nl") and not eea.is_eea("") and not eea.is_eea(None)


def test_extract_matches_the_owners_excel_file():
    import importlib.util

    spec = importlib.util.spec_from_file_location("build_eea_list", REPO / "reference" / "tools" / "build_eea_list.py")
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)
    stored = json.loads((REPO / eea.FILE).read_text(encoding="utf-8"))
    assert stored == builder.build()


def test_datapoints_are_in_the_catalogue(db):
    for key in ("bargaining_eea_any", "bargaining_eea", "bargaining_outside_eea"):
        assert load().datapoint(workforce.DATAPOINTS[key]) is not None
        assert where_in_tool(workforce.DATAPOINTS[key]) == "calc"


# Calculation ---------------------------------------------------------------------------------------------------------

def test_both_entities_in_the_eea(fx, answers):  # noqa: F811
    total = _total(fx, answers)
    assert [c["country"] for c in total.significant_eea_countries()] == ["NL", "DE"]
    assert total.bargaining_in_eea is True
    assert total.outside_eea is None


def test_entity_outside_the_eea(fx, answers):  # noqa: F811
    _move_b(fx, "CH")
    total = _total(fx, answers)
    assert [c["country"] for c in total.significant_eea_countries()] == ["NL"]
    assert total.outside_eea.bargaining == Decimal(FIXTURE["expected"]["B"]["bargaining"])
    assert total.bargaining == Decimal(FIXTURE["expected"]["group"]["bargaining"])  # 24 (a) stays the total


def test_no_agreement_in_the_eea(fx, answers, users):  # noqa: F811
    rq = answers.requested_questions.get(question__key="S1_6")
    for key in ("A", "B"):
        _save(fx, answers, users, [{"entity": key, "q": "S1_6", "value": "0"}])
    assert rq and _total(fx, answers).bargaining_in_eea is False
    _move_b(fx, "CH")
    _save(fx, answers, users, [{"entity": "B", "q": "S1_6", "value": "50"}])
    assert _total(fx, answers).bargaining_in_eea is False  # only outside the EEA


def test_without_answers_there_is_no_eea_answer(fx, request_):  # noqa: F811
    assert _total(fx, request_).bargaining_in_eea is None


# Facts and screens ---------------------------------------------------------------------------------------------------

def test_facts_follow_the_eea(fx, group, period, answers):  # noqa: F811
    _move_b(fx, "CH")
    rows = {(f.entity, f.datapoint): f for f in facts.facts(fx.users["admin"], group, period) if f.method.startswith("workforce_")}
    a, b = fx.entities["A"].name, fx.entities["B"].name
    assert rows[(a, "ESRS26_S1-7_03")].amount == Decimal(FIXTURE["expected"]["A"]["bargaining"])
    assert (a, "ESRS26_S1-7_04") not in rows and (a, "ESRS26_S1-7_05") in rows
    assert rows[(b, "ESRS26_S1-7_04")].amount == Decimal(FIXTURE["expected"]["B"]["bargaining"])
    assert (b, "ESRS26_S1-7_03") not in rows and (b, "ESRS26_S1-7_05") not in rows
    assert rows[(group.name, "ESRS26_S1-7_02")].text == "yes"


def test_entity_facts_have_no_group_answer(fx, group, period, answers):  # noqa: F811
    rows = facts.facts(fx.users["user_a"], group, period, entity=fx.entities["A"])
    assert not any(f.datapoint == "ESRS26_S1-7_02" for f in rows)


def test_page_shows_the_split(fx, client_for, group, answers):  # noqa: F811
    _move_b(fx, "CH")
    page = client_for(fx.users["admin"]).get(reverse("calculations:workforce_group", args=[group.id])).content.decode()
    assert "Collective bargaining agreement in the EEA" in page and "Collective bargaining coverage outside the EEA" in page
    assert "100,0 %" in page and "not in the tool yet" not in page


@pytest.mark.parametrize("user", ["user_b", "other_admin"])
def test_others_cannot_see_the_group_split(fx, client_for, group, answers, user):  # noqa: F811
    assert client_for(fx.users[user]).get(reverse("calculations:workforce_group", args=[group.id])).status_code == 403
