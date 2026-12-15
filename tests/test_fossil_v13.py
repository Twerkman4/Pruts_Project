"""Catalogue v13 (tasks/step-58): coal and other fossil fuels (E1-7_05 and E1-7_08) behind the group start question
'high climate impact sectors' (Simplified ESRS E1, paragraph 27). Expected values are calculated by hand in each test."""

from decimal import Decimal

import pytest

from calculations import energy_mix, engine
from datarequests import services
from datarequests.services import DataRequestError
from disclosures.models import DisclosureSection
from facts.mapping import QUESTION_KIND_DATAPOINT
from tests.test_calculations import FIXTURE, answered, period, request_  # noqa: F401 (shared scenario fixtures)


def _a(i, key, value, unit, kind=""):
    return engine.AnswerIn(i, 1, 1, "NL", key, kind, Decimal(value), unit, "measured")


def _switch(fx, period, value):
    DisclosureSection.objects.update_or_create(
        group=fx.groups["northwind"], period=period, topic_code="E1",
        defaults={"reference_sha256": "0" * 64, "high_climate_impact": value})


def _e1_4(request):
    return request.requested_questions.get(question__key="E1_4")


@pytest.mark.parametrize("value", [None, False])
def test_coal_lines_are_hidden_until_the_group_says_yes(fx, period, answered, value):
    _switch(fx, period, value)
    keys = services.kind_keys_of(_e1_4(answered).question, answered)
    assert "coal" not in keys and "other_fossil_fuel" not in keys and "lpg" in keys
    site = fx.entities["A"].sites.get(name="Plant A1")
    with pytest.raises(DataRequestError, match="answer.error.kind_required"):
        services.save_answer(fx.users["user_a"], fx.entities["A"], _e1_4(answered), site=site, kind="coal", value="10")


def test_coal_lines_are_asked_when_the_group_says_yes(fx, period, answered):
    _switch(fx, period, True)
    keys = services.kind_keys_of(_e1_4(answered).question, answered)
    assert "coal" in keys and "other_fossil_fuel" in keys
    site = fx.entities["A"].sites.get(name="Plant A1")
    answer = services.save_answer(fx.users["user_a"], fx.entities["A"], _e1_4(answered), site=site, kind="coal", value="1500")
    assert answer.unit == "kg" and answer.value == Decimal("1500")


def test_entity_b_cannot_enter_coal_for_entity_a(fx, period, answered):
    _switch(fx, period, True)
    site = fx.entities["A"].sites.get(name="Plant A1")
    with pytest.raises(Exception):
        services.save_answer(fx.users["user_b"], fx.entities["A"], _e1_4(answered), site=site, kind="coal", value="1")


def test_coal_has_no_invented_factor():
    result = engine.calculate([_a(1, "E1_4", "1500", "kg", "coal")], [])
    assert [(e.status, e.kg_co2e) for e in result.emissions] == [("factor_missing", None)]
    assert (result.energy[0].status, result.energy[0].mwh) == ("factor_missing", None)
    assert result.biogenic[0].status == "factor_missing"


def test_other_fossil_fuel_in_gj_becomes_mwh():
    result = engine.calculate([_a(1, "E1_4", "36", "GJ", "other_fossil_fuel")], [])
    assert result.energy[0].mwh == Decimal("10") and result.energy[0].status == "ok"  # 36 GJ / 3.6 = 10 MWh
    assert result.emissions[0].status == "factor_missing"  # no uniform emission factor: TODO


@pytest.mark.parametrize("kind, unit", [("coal", "kg"), ("other_fossil_fuel", "GJ"), ("heating_oil", "L")])
def test_an_explicit_zero_is_zero_and_not_factor_missing(kind, unit):
    result = engine.calculate([_a(1, "E1_4", "0", unit, kind)], [])
    assert (result.emissions[0].status, result.emissions[0].kg_co2e) == ("ok", Decimal("0"))
    assert (result.energy[0].status, result.energy[0].mwh) == ("ok", Decimal("0"))
    assert result.biogenic[0].kg_co2 == Decimal("0")


def test_coal_and_other_fossil_have_their_own_mix_rows():
    lines = [energy_mix.LineIn("coal", Decimal("12"), Decimal("0"), "ok", "NL"),
             energy_mix.LineIn("other_fossil_fuel", Decimal("10"), Decimal("0"), "ok", "NL")]
    mix = energy_mix.calculate(lines, mixes={})
    assert mix.totals["coal"] == Decimal("12") and mix.totals["other_fossil"] == Decimal("10")
    assert mix.totals["total"] == Decimal("22")
    assert energy_mix.DATAPOINTS["coal"] == "ESRS26_E1-7_05" and energy_mix.DATAPOINTS["other_fossil"] == "ESRS26_E1-7_08"


def test_facts_map_to_the_right_datapoints():
    assert QUESTION_KIND_DATAPOINT[("E1_4", "coal")] == "ESRS26_E1-7_05"
    assert QUESTION_KIND_DATAPOINT[("E1_4", "other_fossil_fuel")] == "ESRS26_E1-7_08"
