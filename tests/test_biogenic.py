"""Biogenic CO2 (ESRS E1 par. 31, ESRS26_E1-8_06; tasks/step-58). Expected values are the hand calculation in
tests/fixtures/step05_emissions.json (expected_biogenic_kg): quantity x the 'Biogene emissies' column of the same
CO2emissiefactoren.nl row. The result is reported apart from scope 1 and never added to any scope."""

from decimal import Decimal

import pytest
from django.db import DatabaseError, transaction
from django.urls import reverse

from calculations import engine, services
from calculations.models import BiogenicResult
from facts import services as facts
from tests.test_calculations import FIXTURE, answered, period, request_, run  # noqa: F401 (shared scenario fixtures)


def test_every_biogenic_line_matches_the_hand_calculation(fx, run):
    rows = list(run.biogenic.select_related("answer__requested_question__question", "entity"))
    assert len(rows) == len(FIXTURE["expected_biogenic_kg"])
    for expected in FIXTURE["expected_biogenic_kg"]:
        row = next(r for r in rows if r.entity == fx.entities[expected["entity"]] and r.fuel == expected["fuel"]
                   and r.answer.requested_question.question.key == expected["q"])
        if "kg" in expected:
            assert row.status == "ok" and row.kg_co2 == Decimal(expected["kg"]), (expected, row.kg_co2)
            assert row.factor_id and "CO2emissiefactoren" in row.factor_source and row.factor_unit.startswith("kg CO2/")
        else:
            assert row.status == expected["status"] and row.kg_co2 is None


def test_biogenic_total_per_entity_and_not_delivered_is_not_zero(fx, run):
    for key, expected in FIXTURE["expected_biogenic_tonnes"].items():
        if key.startswith("_"):
            continue
        s = services.biogenic_summary(list(run.biogenic.filter(entity=fx.entities[key])))
        assert s["tonnes"] == (Decimal(expected) if expected is not None else None), key
        assert s["missing"] == 1


def test_biogenic_is_never_part_of_a_scope_total(fx, run):
    for key, expected in FIXTURE["expected_totals_tonnes"].items():  # the same totals as before step 58
        s = services.summary(run.emissions.filter(entity=fx.entities[key]))
        for name in ["scope1", "scope2_location", "scope2_market"]:
            assert s["tonnes"][name] == Decimal(expected[name]), (key, name)
    assert not run.emissions.filter(category__icontains="biogenic").exists()


def test_biogenic_results_cannot_change(fx, run):
    row = run.biogenic.first()
    for change in [lambda: BiogenicResult.objects.filter(pk=row.pk).update(kg_co2=1),
                   lambda: BiogenicResult.objects.filter(pk=row.pk).delete()]:
        with pytest.raises(DatabaseError), transaction.atomic():
            change()


def test_no_factor_row_or_no_biogenic_value_gives_factor_missing(db):
    answer = engine.AnswerIn(1, 1, 1, "NL", "E1_7", "diesel", Decimal("10"), "litre", "measured")
    without = engine.FactorIn(1, "fuel.diesel", "NL", Decimal("2.462"), "litre", "test 1", "combustion (TTW)")
    with_value = engine.FactorIn(1, "fuel.diesel", "NL", Decimal("2.462"), "litre", "test 1", "combustion (TTW)",
                                 biogenic=Decimal("0.176"))
    assert engine.calculate([answer], [without]).biogenic[0].status == "factor_missing"
    line = engine.calculate([answer], [with_value]).biogenic[0]
    assert line.status == "ok" and line.kg_co2 == Decimal("1.760")  # 10 x 0.176


def test_estimated_quantity_keeps_its_label(db):
    answer = engine.AnswerIn(1, 1, 1, "NL", "E1_7", "petrol", Decimal("100"), "litre", "estimated")
    f = engine.FactorIn(1, "fuel.petrol", "NL", Decimal("2.139"), "litre", "test 1", "combustion (TTW)", biogenic=Decimal("0.149"))
    assert engine.calculate([answer], [f]).biogenic[0].data_quality == "estimated_quantity"


def test_biogenic_facts_use_their_own_datapoint(fx, run):
    rows = [f for f in facts.facts(fx.users["admin"], fx.groups["northwind"], run.period) if f.datapoint == "ESRS26_E1-8_06"]
    assert sorted((f.ud["ud1"], f.amount) for f in rows) == sorted(
        [("natural_gas", Decimal("0")), ("lpg", Decimal("0")), ("diesel", Decimal("2.5168")), ("petrol", Decimal("0.149"))])
    assert all(f.unit == "tCO2e" and ("kg CO2/litre" in f.factor or "kg CO2/m3" in f.factor) for f in rows)
    from facts.account_catalogue import violations

    assert not violations(rows)


def test_entity_sees_own_biogenic_total_and_not_that_of_b(fx, client_for, run):
    page = client_for(fx.users["user_a"]).get(reverse("calculations:entity", args=[fx.entities["A"].id])).content.decode()
    assert "Biogenic CO2 (outside the scopes)" in page and "2,666 t CO2" in page  # 2.6658 t, 3 decimals, notation 1.234,56
    assert client_for(fx.users["user_a"]).get(reverse("calculations:entity", args=[fx.entities["B"].id])).status_code in (403, 404)


def test_group_overview_shows_the_group_total(fx, client_for, run):
    page = client_for(fx.users["admin"]).get(reverse("calculations:overview", args=[fx.groups["northwind"].id])).content.decode()
    assert "Biogenic CO2 (outside the scopes)" in page and "2,666 t CO2" in page  # A 2.6658 + B not delivered


def test_grid_preview_shows_biogenic_apart(fx, client_for, answered):
    page = client_for(fx.users["user_a"]).get(reverse("datarequests:topic", args=[fx.entities["A"].id, "E1"]) + "?calculate=1").content.decode()
    assert "Biogenic CO2 (outside the scopes)" in page and "2,666 t CO2" in page
