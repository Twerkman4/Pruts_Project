"""Catalogue v12 (tasks/step-57): cooling bought (E1_10), electricity made on site from non-renewable sources (E1_11)
and the country of the guarantees of origin (E1_12). Expected values are calculated by hand in each test."""

from decimal import Decimal

import pytest
from django.urls import reverse

from calculations import energy_mix, engine
from datarequests import grid, services
from datarequests.services import DataRequestError
from tests.test_calculations import FIXTURE, answered, period, request_  # noqa: F401 (shared scenario fixtures)


def _a(i, key, value, unit, kind="", country="NL"):
    return engine.AnswerIn(i, 1, 1, country, key, kind, Decimal(value), unit, "measured")


def test_cooling_has_no_invented_factor_but_counts_as_energy(db):
    result = engine.calculate([_a(1, "E1_10", "120", "GJ")], [])
    assert [(line.method, line.status, line.kg_co2e) for line in result.emissions] == [
        ("location_based", "factor_missing", None), ("market_based", "factor_missing", None)]
    assert result.energy[0].carrier == "cooling" and result.energy[0].mwh == Decimal("33.333333333333")  # 120 / 3.6


def test_cooling_is_an_open_line_in_the_energy_mix(db):
    line = energy_mix.LineIn("cooling", Decimal("33.333333333333"), Decimal("0"), "ok", "NL")
    mix = energy_mix.calculate([line], mixes={})
    assert mix.totals["total"] == Decimal("33.333333333333") and mix.open == [("cooling_source", "cooling", Decimal("33.333333333333"))]


def test_non_renewable_production_is_production_only_and_not_consumption(db):
    result = engine.calculate([_a(1, "E1_11", "48000", "kWh"), _a(2, "E1_6", "95000", "kWh")], [])
    assert not result.emissions  # its fuel is already counted under the fuel questions
    lines = [energy_mix.LineIn(e.carrier, e.mwh, e.renewable_mwh, e.status, "NL") for e in result.energy]
    mix = energy_mix.calculate(lines, mixes={})
    assert mix.totals["non_renewable_production"] == Decimal("48")  # 48,000 kWh / 1,000
    assert mix.totals["renewable_production"] == Decimal("95")
    assert mix.totals["total"] == Decimal("95")  # only the solar power counts as consumption here, not the 48 MWh


@pytest.mark.parametrize("text, ok", [("no", True), ("NL", True), ("XX", False), ("NOR", False), ("Norway", False)])
def test_country_of_guarantees_must_be_a_country_code(fx, answered, text, ok):
    rq = answered.requested_questions.get(question__key="E1_12")
    site = fx.entities["A"].sites.get(name="Plant A1")
    if ok:
        answer = services.save_answer(fx.users["user_a"], fx.entities["A"], rq, site=site, text=text)
        assert answer.text == text.upper()
    else:
        with pytest.raises(DataRequestError, match="answer.error.country"):
            services.save_answer(fx.users["user_a"], fx.entities["A"], rq, site=site, text=text)


def test_guarantees_from_outside_the_eea_warn_but_save(fx, client_for, answered):
    rq = answered.requested_questions.get(question__key="E1_12")
    site = fx.entities["A"].sites.get(name="Plant A1")
    services.save_answer(fx.users["user_a"], fx.entities["A"], rq, site=site, text="CH")  # Switzerland: not EU or EEA
    row = next(r for s in grid.build(answered, fx.entities["A"], "E1") for r in s.rows if r.question.key == "E1_12" and r.site == site)
    assert row.warning == "grid.warning.go_outside_eea"
    page = client_for(fx.users["user_a"]).get(reverse("datarequests:topic", args=[fx.entities["A"].id, "E1"])).content.decode()
    assert "This country is outside the EU and EEA" in page
    services.save_answer(fx.users["user_a"], fx.entities["A"], rq, site=site, text="NO")  # Norway: EEA, no warning
    row = next(r for s in grid.build(answered, fx.entities["A"], "E1") for r in s.rows if r.question.key == "E1_12" and r.site == site)
    assert row.warning == ""


def test_entity_b_cannot_answer_the_new_questions_for_a(fx, answered):
    rq = answered.requested_questions.get(question__key="E1_10")
    site = fx.entities["A"].sites.get(name="Plant A1")
    with pytest.raises(Exception):
        services.save_answer(fx.users["user_b"], fx.entities["A"], rq, site=site, value="1")


def test_electricity_questions_follow_each_other_in_the_grid(fx, answered):
    e1 = next(s for s in grid.build(answered, fx.entities["A"], "E1") if s.topic == "E1")
    keys = [r.question.key for r in e1.rows if r.site and r.site.name == "Plant A1"]
    first = keys.index("E1_1")
    assert keys[first:first + 4] == ["E1_1", "E1_2", "E1_12", "E1_9"]
