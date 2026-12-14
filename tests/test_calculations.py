"""Emission calculation scope 1 and 2 (SPEC 6, tasks/step-05-emissions.md). Expected values are calculated by hand
in tests/fixtures/step05_emissions.json."""

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from django.db import DatabaseError, transaction
from django.urls import reverse

from access.policy import AccessDenied
from audit.models import AuditAction, AuditLogEntry
from calculations import engine, services
from calculations.models import CalculationRun, EmissionResult, EnergyResult
from datarequests import services as dr
from factors.extract import (
    AIB_MAP,
    CO2EF_MAP,
    extract_aib_residual_mix,
    extract_co2emissiefactoren,
    extract_path,
)
from factors.models import EmissionFactor, FactorLibraryVersion
from materiality import services as dma_services

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "step05_emissions.json").read_text(encoding="utf-8"))


# Factor libraries ----------------------------------------------------------------------------------

@pytest.mark.parametrize("map_path, extractor", [(CO2EF_MAP, extract_co2emissiefactoren), (AIB_MAP, extract_aib_residual_mix)])
def test_extract_matches_the_official_file(map_path, extractor):
    stored = json.loads(extract_path(map_path).read_text(encoding="utf-8"))
    assert extractor(map_path) == stored


def test_libraries_are_loaded_and_released(db):
    co2 = FactorLibraryVersion.objects.get(name="CO2emissiefactoren.nl")
    aib = FactorLibraryVersion.objects.get(name="AIB European Residual Mixes")
    assert co2.is_released and aib.is_released
    assert co2.factors.count() == 13 and aib.factors.count() == 31
    assert not aib.factors.filter(location__in=["NL", "AT", "CH"]).exists()
    assert aib.factors.get(location="FR").value == Decimal("0.01711")
    assert co2.factors.get(code="fuel.natural_gas").value == Decimal("1.779")
    assert co2.factors.get(code="refrigerant.r410a").gwp_set == "IPCC AR6"


def test_released_factors_cannot_change(db):
    factor = EmissionFactor.objects.get(code="electricity.location", location="NL")
    for change in [
        lambda: EmissionFactor.objects.filter(pk=factor.pk).update(value=Decimal("0.1")),
        lambda: EmissionFactor.objects.filter(pk=factor.pk).delete(),
        lambda: FactorLibraryVersion.objects.filter(pk=factor.library_version_id).update(version="x"),
    ]:
        with pytest.raises(DatabaseError), transaction.atomic():
            change()


# Scenario ------------------------------------------------------------------------------------------

@pytest.fixture
def period(fx):
    return fx.periods[("northwind", "fy2026")]


@pytest.fixture
def request_(fx, period):
    admin = fx.users["admin"]
    dma = dma_services.start_assessment(admin, fx.groups["northwind"], period)
    for item in dma.items.select_related("sub_topic"):
        dma_services.assess_item(admin, item, 4 if item.code in ("E1.1", "E1.3") else 1, 1, "Workshop, 12 Nov 2026.")
    dma_services.approve(admin, dma)
    return dr.start_request(admin, fx.groups["northwind"], period, date(2027, 3, 31))


@pytest.fixture
def answered(fx, request_):
    users = {"A": fx.users["user_a"], "B": fx.users["user_b"]}
    sites = {}
    for s in FIXTURE["sites"]:
        sites[s["name"]] = dr.add_site(users[s["entity"]], fx.entities[s["entity"]], s["name"], s["site_type"], s["country"])
    for a in FIXTURE["answers"]:
        rq = request_.requested_questions.get(question__key=a["q"])
        dr.save_answer(
            users[a["entity"]],
            fx.entities[a["entity"]],
            rq,
            site=sites.get(a.get("site")),
            kind=a.get("kind", ""),
            value=a.get("value"),
            text=a.get("text", ""),
            label=a.get("label", "measured"),
            reason=a.get("reason", ""),
        )
    return request_


@pytest.fixture
def run(fx, answered):
    return services.run_calculation(fx.users["admin"], fx.groups["northwind"])


def _matches(row, expected, fx):
    if row.entity_id != fx.entities[expected["entity"]].id or row.question_key != expected["q"] or row.method != expected["method"]:
        return False
    if row.kind != expected.get("kind", ""):
        return False
    return "site" not in expected or (row.site and row.site.name == expected["site"])


def test_every_line_matches_the_hand_calculation(fx, run):
    rows = list(run.emissions.filter(scope__in=[1, 2]).select_related("site"))
    assert len(rows) == len(FIXTURE["expected_lines"])
    for expected in FIXTURE["expected_lines"]:
        found = [r for r in rows if _matches(r, expected, fx)]
        assert len(found) == 1, expected
        row = found[0]
        if "kg" in expected:
            assert row.status == "ok" and row.kg_co2e == Decimal(expected["kg"]), (expected, row.kg_co2e)
        else:
            assert row.status == expected["status"] and row.kg_co2e is None


def test_totals_match_the_hand_calculation(fx, run):
    for key, expected in FIXTURE["expected_totals_tonnes"].items():
        s = services.summary(run.emissions.filter(entity=fx.entities[key]))
        for name in ["scope1", "scope2_location", "scope2_market"]:
            assert s["tonnes"][name] == Decimal(expected[name]), (key, name)


def test_energy_matches_the_hand_calculation(fx, run):
    rows = list(run.energy.select_related("answer__requested_question__question"))
    for expected in FIXTURE["expected_energy_mwh"]:
        found = [
            r for r in rows
            if r.entity_id == fx.entities[expected["entity"]].id and r.carrier == expected["carrier"]
            and ("q" not in expected or r.answer.requested_question.question.key == expected["q"])
        ]
        assert len(found) == 1, expected
        row = found[0]
        if "mwh" in expected:
            assert row.status == "ok" and row.mwh == Decimal(expected["mwh"]), (expected, row.mwh)
            assert row.renewable_mwh == Decimal(expected.get("renewable", "0"))
        else:
            assert row.status == expected["status"] and row.mwh is None


def test_each_line_shows_its_origin(fx, run):
    row = run.emissions.filter(scope__in=[1, 2]).get(question_key="E1_3", entity=fx.entities["A"])
    assert row.factor.library_version.name == "CO2emissiefactoren.nl"
    assert row.factor_source == "CO2emissiefactoren.nl 2026 (downloaded 2026-12-09)"
    assert row.factor_basis == "combustion (TTW)" and row.factor_unit == "kg CO2e/m3"
    assert row.entered_by == fx.users["user_a"] and row.entered_at is not None
    assert row.data_quality == "calculated_from_quantity"
    oil = run.emissions.filter(scope__in=[1, 2]).get(kind="heating_oil")
    assert oil.data_quality == "estimated_quantity"
    fr = run.emissions.filter(scope__in=[1, 2]).get(site__name="Office B2", method="market_based")
    assert fr.factor_unit == "kg CO2/kWh" and fr.factor_basis == "direct CO2 only"
    assert run.libraries[0]["file_sha256"] and len(run.libraries) == 3  # with the well-to-tank factors of category 3


def test_no_double_counting(fx, run):
    """One line per answer and method; market-based for a site is split, never added to location-based."""
    seen = set()
    for row in run.emissions.filter(scope__in=[1, 2]):
        key = (row.answer_id, row.method)
        assert key not in seen
        seen.add(key)
    e1 = run.emissions.filter(site__name="Plant A1", method="market_based").exclude(question_key="E1_5")
    assert sum(r.quantity for r in e1) == Decimal("412350")


def test_results_cannot_change(fx, run):
    row = run.emissions.first()
    for change in [
        lambda: EmissionResult.objects.filter(pk=row.pk).update(kg_co2e=1),
        lambda: EmissionResult.objects.filter(pk=row.pk).delete(),
        lambda: EnergyResult.objects.filter(run=run).delete(),
        lambda: CalculationRun.objects.filter(pk=run.pk).delete(),
    ]:
        with pytest.raises(DatabaseError), transaction.atomic():
            change()


def test_new_run_keeps_old_run_and_is_logged(fx, run, answered):
    second = services.run_calculation(fx.users["admin"], fx.groups["northwind"])
    assert CalculationRun.objects.count() == 2 and run.emissions.count() == second.emissions.count()
    assert services.latest_run(fx.groups["northwind"], run.period) == second
    entry = AuditLogEntry.objects.filter(action=AuditAction.CREATE, object_type="calculations.CalculationRun").last()
    assert entry.new_value["missing"] == 4 + 4  # scope 1 and 2, and category 3 (heating oil and the sites outside NL)


# Engine rules ---------------------------------------------------------------------------------------

def _factors():
    factors, _ = services._factors()
    return factors


def _a(i, key, value, kind="", site=1, country="NL", label="measured", unit="kWh"):
    return engine.AnswerIn(i, 1, site, country, key, kind, Decimal(value) if value is not None else None, unit, label)


def test_guarantees_of_origin_above_purchase_give_a_message(db):
    result = engine.calculate([_a(1, "E1_1", "100"), _a(2, "E1_2", "150")], _factors())
    market = [line for line in result.emissions if line.method == "market_based"]
    assert len(market) == 1 and market[0].status == "goo_exceeds" and market[0].kg_co2e is None


def test_all_electricity_with_guarantees_gives_zero_market(db):
    result = engine.calculate([_a(1, "E1_1", "100"), _a(2, "E1_2", "100")], _factors())
    market = [line for line in result.emissions if line.method == "market_based"]
    assert [(m.answer_id, m.kg_co2e) for m in market] == [(2, Decimal("0"))]


def test_unit_mismatch_gives_no_result(db):
    result = engine.calculate([_a(1, "E1_3", "10", unit="kWh")], _factors())
    assert result.emissions[0].status == "unit_mismatch" and result.emissions[0].kg_co2e is None


def test_not_applicable_answers_give_no_lines(db):
    assert engine.calculate([_a(1, "E1_3", None, unit="m3", label="not_applicable")], _factors()).emissions == []


def test_engine_refuses_duplicate_factors():
    f = engine.FactorIn(1, "x", "NL", Decimal("1"), "kWh", "s", "b")
    with pytest.raises(ValueError):
        engine.Factors([f, f])


def test_refrigerant_factor_applies_in_every_country(db):
    result = engine.calculate([_a(1, "E1_8", "2", kind="r32", site=None, country="CN", unit="kg")], _factors())
    assert result.emissions[0].kg_co2e == Decimal("1542")


# Rights and screens ---------------------------------------------------------------------------------

@pytest.mark.parametrize("role", ["reviewer", "auditor", "manager_a", "user_a", "dual", "other_admin"])
def test_only_group_admin_runs(fx, answered, role):
    with pytest.raises(AccessDenied):
        services.run_calculation(fx.users[role], fx.groups["northwind"])


def test_no_run_without_data_request(fx, period):
    with pytest.raises(services.CalculationError):
        services.run_calculation(fx.users["admin"], fx.groups["northwind"])


@pytest.mark.parametrize("role", ["user_a", "manager_a", "dual", "other_admin"])
def test_entity_roles_refused_on_group_screens(fx, client_for, run, role):
    client = client_for(fx.users[role])
    group_id = fx.groups["northwind"].id
    assert client.get(reverse("calculations:overview", args=[group_id])).status_code in (403, 404)
    assert client.post(reverse("calculations:start", args=[group_id])).status_code in (403, 404)


@pytest.mark.parametrize("role", ["user_a", "manager_a", "other_admin"])
def test_entity_a_cannot_see_results_of_b(fx, client_for, run, role):
    response = client_for(fx.users[role]).get(reverse("calculations:entity", args=[fx.entities["B"].id]))
    assert response.status_code in (403, 404)


def test_entity_sees_own_results_with_origin(fx, client_for, run):
    page = client_for(fx.users["user_a"]).get(reverse("calculations:entity", args=[fx.entities["A"].id])).content.decode()
    for text in ["Natural gas", "CO2emissiefactoren.nl", "Factor missing", "Calculated from quantity", "Uma User", "32,449", "160,360"]:
        assert text in page, text
    assert "Office B2" not in page


@pytest.mark.parametrize("role", ["reviewer", "auditor", "admin"])
def test_group_roles_read_results(fx, client_for, run, role):
    client = client_for(fx.users[role])
    page = client.get(reverse("calculations:overview", args=[fx.groups["northwind"].id])).content.decode()
    assert "80,566" in page and "Lines without a result" in page
    assert client.get(reverse("calculations:entity", args=[fx.entities["B"].id])).status_code == 200
    expected = 302 if role == "admin" else 403
    assert client.post(reverse("calculations:start", args=[fx.groups["northwind"].id])).status_code == expected


def test_lines_of_runs_before_catalogue_v3_show_the_new_key():
    """Runs cannot change, so old lines keep keys such as E3; they are read as E1_3 (step 21)."""
    from calculations.models import EmissionResult
    from core.texts import t

    assert EmissionResult(question_key="E3").current_question_key == "E1_3"
    assert EmissionResult(question_key="E1_9").current_question_key == "E1_9"
    assert t(f"q.{EmissionResult(question_key='E9').current_question_key}.title")
