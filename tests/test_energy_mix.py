"""Energy mix for ESRS E1-7 (SPEC 5.6, tasks/step-14-energy-mix.md). Expected values are calculated by hand in
tests/fixtures/step14_energy_mix.json."""

import json
from decimal import Decimal
from pathlib import Path

import pytest
from django.urls import reverse

from calculations import energy_mix
from calculations.energy_mix import LineIn
from factors.extract import AIB_COMPOSITION_MAP, extract_aib_composition, extract_path
from tests.test_calculations import answered, period, request_, run  # noqa: F401  (shared scenario)

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "step14_energy_mix.json").read_text(encoding="utf-8"))


def test_extract_matches_the_official_file():
    stored = json.loads(extract_path(AIB_COMPOSITION_MAP).read_text(encoding="utf-8"))
    assert extract_aib_composition(AIB_COMPOSITION_MAP) == stored


def test_residual_mix_shares_are_read_as_printed():
    mixes, source = energy_mix.residual_mixes()
    assert len(mixes) == 31 and "NL" not in mixes
    assert mixes["FR"] == {"renewable": Decimal("9.86"), "nuclear": Decimal("85.83"), "fossil": Decimal("4.31")}
    assert mixes["DE"] == {"renewable": Decimal("1.60"), "nuclear": Decimal("0.00"), "fossil": Decimal("98.40")}
    for shares in mixes.values():
        assert abs(sum(shares.values()) - 100) <= Decimal("0.01")
    assert source.startswith("AIB European Residual Mixes")


@pytest.mark.parametrize("key", ["A", "B"])
def test_mix_of_the_scenario_matches_the_hand_calculation(fx, run, key):  # noqa: F811
    mix = energy_mix.calculate(energy_mix.lines_of_run(run, fx.entities[key]))
    expected = FIXTURE[key]
    for name, value in expected["totals"].items():
        assert mix.totals[name] == Decimal(value), (key, name, mix.totals[name])
    got = sorted((r, c, None if m is None else Decimal(m)) for r, c, m in mix.open)
    want = sorted((r, c, None if m is None else Decimal(m)) for r, c, m in expected["open"])
    assert got == want


def test_group_mix_is_the_sum_of_the_entities(fx, run):  # noqa: F811
    group = energy_mix.calculate(energy_mix.lines_of_run(run))
    for name in energy_mix.DATAPOINTS:
        assert group.totals[name] == Decimal(FIXTURE["A"]["totals"][name]) + Decimal(FIXTURE["B"]["totals"][name])
    assert len(group.open) == len(FIXTURE["A"]["open"]) + len(FIXTURE["B"]["open"])


def _line(carrier, mwh, renewable="0", country="FR", status="ok", supplier=False):
    return LineIn(carrier, None if mwh is None else Decimal(mwh), Decimal(renewable), status, country, supplier)


def test_guarantees_of_origin_are_renewable_and_the_rest_follows_the_residual_mix():
    mixes = {"FR": {"renewable": Decimal("10"), "nuclear": Decimal("80"), "fossil": Decimal("10")}}
    mix = energy_mix.calculate([_line("electricity", "100", renewable="60")], mixes)
    assert mix.totals["renewable"] == Decimal("64")  # 60 + 40 x 10 %
    assert mix.totals["nuclear"] == Decimal("32")
    assert mix.totals["fossil"] == mix.totals["purchased_fossil"] == Decimal("4")
    assert mix.totals["total"] == Decimal("100") and mix.open == []


def test_no_double_counting_and_fossil_is_the_sum_of_its_parts():
    mixes = {"FR": {"renewable": Decimal("10"), "nuclear": Decimal("80"), "fossil": Decimal("10")}}
    lines = [_line("electricity", "50"), _line("natural_gas", "20"), _line("diesel", "5"), _line("own_generation", "3")]
    t = energy_mix.calculate(lines, mixes).totals
    assert t["fossil"] == t["natural_gas"] + t["petroleum"] + t["purchased_fossil"]
    assert t["total"] == t["fossil"] + t["nuclear"] + t["renewable"]


@pytest.mark.parametrize("line, reason", [
    (_line("electricity", "10", country="NL"), "no_residual_mix"),
    (_line("electricity", "10", supplier=True), "supplier_mix"),
    (_line("heat", "10"), "heat_source"),
    (_line("steam", "10"), "unknown_source"),
    (_line("heating_oil", None, status="factor_missing"), "factor_missing"),
])
def test_lines_without_a_source_are_open_and_not_guessed(line, reason):
    mix = energy_mix.calculate([line], {})
    assert [r for r, _, _ in mix.open] == [reason]
    for name in ["fossil", "nuclear", "renewable", "petroleum", "natural_gas", "purchased_fossil"]:
        assert mix.totals[name] == 0


# Screens -------------------------------------------------------------------------------------------------------------

def test_group_sees_the_mix_with_datapoints_and_open_lines(fx, client_for, run):  # noqa: F811
    page = client_for(fx.users["admin"]).get(reverse("calculations:overview", args=[fx.groups["northwind"].id])).content.decode()
    for text in ["Energy mix (ESRS E1-7)", "ESRS26_E1-7_02", "ESRS26_E1-7_11", "AIB European Residual Mixes",
                 "395,493", "4,292", "The residual mix file has no value for this country"]:
        assert text in page, text


def test_entity_sees_only_its_own_mix(fx, client_for, run):  # noqa: F811
    entity_b = fx.entities["B"]
    page = client_for(fx.users["user_b"]).get(reverse("calculations:entity", args=[entity_b.id])).content.decode()
    assert "4,292" in page and "mix of sources for this supplier" in page
    assert "395,000" not in page and "The residual mix file has no value" not in page
    denied = client_for(fx.users["user_b"]).get(reverse("calculations:entity", args=[fx.entities["A"].id]))
    assert denied.status_code == 403


def test_summary_and_mix_give_the_same_energy_numbers(fx, run):  # noqa: F811
    """One source: the totals on every screen and in the export come from the energy mix."""
    from calculations import consolidation

    for key in ["A", "B"]:
        rows = list(run.energy.filter(entity=fx.entities[key]).select_related("site", "entity"))
        totals = consolidation.totals([], rows, energy_mix.supplier_sites(run))
        assert totals.energy["renewable"] == Decimal(FIXTURE[key]["totals"]["renewable"])
        assert totals.energy["total"] == Decimal(FIXTURE[key]["totals"]["total"])
