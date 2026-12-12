"""Compare with the previous period (SPEC 5.11, tasks/step-41-compare-previous-period.md). Expected values are the
hand calculations in tests/fixtures/step41_compare.json."""

import csv
import io
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from django.urls import reverse

from access.policy import AccessDenied
from audit.models import AuditAction, AuditLogEntry
from calculations import services as calc
from datarequests import services as dr
from datarequests.models import Site
from facts import compare, services
from facts.xlsx import _column
from materiality import services as dma_services
from materiality.models import MaterialityAssessment
from tenancy import rollover
from tenancy.models import ReportingPeriod
from tests.test_calculations import answered, period, request_, run  # noqa: F401 (shared scenario)

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "step41_compare.json").read_text(encoding="utf-8"))
VERSION = "Delegated Regulation (EU) 2026/1563"


@pytest.fixture
def two_periods(fx, run):  # noqa: F811
    """FY2026 with the step 05 answers and a run; FY2027 started from it, with the FY2027 answers and a run."""
    admin, group = fx.users["admin"], fx.groups["northwind"]
    fy2026 = run.period
    fy2026.status = "closed"
    fy2026.save()
    fy2027 = ReportingPeriod.objects.create(group=group, name="FY2027", start_date=date(2027, 1, 1), end_date=date(2027, 12, 31),
                                            status="open", esrs_version=VERSION)
    rollover.start_from_previous(admin, fy2027)
    dma_services.approve(admin, MaterialityAssessment.objects.get(period=fy2027))
    request = dr.start_request(admin, group, fy2027, date(2028, 3, 31))
    for a in FIXTURE["fy2027_answers"]:
        dr.save_answer(fx.users["user_a"], fx.entities[a["entity"]], request.requested_questions.get(question__key=a["q"]),
                       site=Site.objects.get(entity=fx.entities[a["entity"]], name=a["site"]), kind=a.get("kind", ""),
                       value=a["value"], label=a.get("label", "measured"), reason=a.get("reason", ""))
    calc.run_calculation(admin, group)
    return fy2026, fy2027


def _key(fx, period, q, kind=""):
    for f in services.facts(fx.users["admin"], fx.groups["northwind"], period, entity=fx.entities["A"]):
        if f.line.startswith("ANS-") and f.method == (f"{q}:{kind}" if kind else q):
            return _column(f)
    raise AssertionError((q, kind))


def _value(text):
    return None if text is None else Decimal(text)


@pytest.mark.parametrize("expected", FIXTURE["expected_entity_A"], ids=lambda e: f"{e['q']}{e.get('kind', '')}")
def test_entity_rows_match_the_hand_calculation(fx, two_periods, expected):
    fy2026, fy2027 = two_periods
    result = compare.compare(fx.users["admin"], fx.groups["northwind"], fy2027, {fx.entities["A"].name})
    key = _key(fx, fy2026, expected["q"], expected.get("kind", ""))
    row = next(r for r in result.rows if (r.datapoint, r.dimensions, r.unit) == key)
    assert (row.previous, row.current) == (_value(expected["previous"]), _value(expected["current"]))
    assert row.difference == _value(expected["difference"])
    assert row.change_percent == _value(expected["change"])


def test_previous_zero_and_missing_side_give_no_change():
    assert compare.Row("E1", "x", (), "kWh", previous=Decimal(0), current=Decimal(5)).change_percent is None
    assert compare.Row("E1", "x", (), "kWh", previous=Decimal(0), current=Decimal(5)).difference == Decimal(5)
    assert compare.Row("E1", "x", (), "kWh", previous=None, current=Decimal(5)).difference is None
    assert compare.Row("E1", "x", (), "kWh", previous=Decimal("3"), current=Decimal("4")).change_percent == Decimal("33.3")
    assert compare.Row("E1", "x", (), "kWh", previous=Decimal("8"), current=Decimal("9")).change_percent == Decimal("12.5")


def test_group_adds_up_entities_and_shows_unapproved_runs(fx, two_periods):
    fy2026, fy2027 = two_periods
    group = fx.groups["northwind"]
    result = compare.compare(fx.users["admin"], group, fy2027)
    assert result.previous == fy2026
    assert result.current_run_approved is False and result.previous_run_approved is False
    emissions = [r for r in result.rows if r.datapoint == "ESRS26_E1-8_01" and r.unit == "tCO2e"]
    assert emissions and all(r.previous is not None for r in emissions)
    group_prev = sum((r.previous for r in emissions), Decimal(0))
    a = compare.compare(fx.users["admin"], group, fy2027, {fx.entities["A"].name})
    b = compare.compare(fx.users["admin"], group, fy2027, {fx.entities["B"].name})
    by_part = sum((r.previous for r in a.rows + b.rows if r.datapoint == "ESRS26_E1-8_01" and r.unit == "tCO2e"), Decimal(0))
    assert group_prev == by_part == Decimal("80.56576")  # scope 1 of A + B (step05_emissions.json)


def test_rows_are_numbers_only_and_in_esrs_order(fx, two_periods):
    _, fy2027 = two_periods
    result = compare.compare(fx.users["admin"], fx.groups["northwind"], fy2027)
    assert all(r.previous is not None or r.current is not None for r in result.rows)
    themes = result.themes()
    assert themes == sorted(themes, key=compare.theme_order)


@pytest.mark.parametrize("role", ["manager_a", "user_a", "manager_b", "other_admin"])
def test_entity_users_and_other_groups_get_nothing(fx, client_for, two_periods, role):
    group = fx.groups["northwind"]
    with pytest.raises(AccessDenied):
        compare.compare(fx.users[role], group, two_periods[1])
    for name in ("facts:compare", "facts:compare_export"):
        assert client_for(fx.users[role]).get(reverse(name, args=[group.id])).status_code in (403, 404)


@pytest.mark.parametrize("role", ["admin", "reviewer", "auditor"])
def test_group_roles_see_the_page(fx, client_for, two_periods, role):
    group = fx.groups["northwind"]
    page = client_for(fx.users[role]).get(reverse("facts:compare", args=[group.id]), {"theme": "E1", "scope": f"e{fx.entities['A'].id}"})
    assert page.status_code == 200
    html = page.content.decode()
    assert "FY2026" in html and "FY2027" in html
    assert "-4,9 %" in html and "9,6 %" in html


def test_csv_has_the_rows_and_is_logged(fx, client_for, two_periods):
    group = fx.groups["northwind"]
    response = client_for(fx.users["reviewer"]).get(reverse("facts:compare_export", args=[group.id]),
                                                    {"theme": "E1", "scope": f"e{fx.entities['A'].id}"})
    rows = list(csv.reader(io.StringIO(response.content.decode())))
    assert rows[0][6:8] == ["FY2026", "FY2027"]
    assert ["420550", "400000", "-20550", "-4.9"] in [r[6:] for r in rows[1:]]
    entry = AuditLogEntry.objects.filter(action=AuditAction.EXPORT, new_value__export="compare").get()
    assert entry.new_value["theme"] == "E1" and entry.new_value["rows"] == len(rows) - 1


def test_no_previous_period_is_said_plainly(fx, client_for, run):  # noqa: F811
    group = fx.groups["northwind"]
    html = client_for(fx.users["admin"]).get(reverse("facts:compare", args=[group.id])).content.decode()
    assert "There is no earlier period to compare with." in html


# The previous period in the entity screens --------------------------------------------------------------------------

def test_grid_shows_the_answer_of_the_previous_period_read_only(fx, client_for, two_periods):
    entity = fx.entities["A"]
    html = client_for(fx.users["user_a"]).get(reverse("datarequests:topic", args=[entity.id, "E1"])).content.decode()
    assert "FY2026 (previous)" in html
    assert '<td class="num previous">412.350</td>' in html  # E1_1 of FY2026, in the default notation 1.234,56
    assert '<td class="num previous">1.200</td>' in html  # LPG: answered last year, open this year
    assert 'name="v-' in html and 'value="412.350"' not in html  # never filled in as a value of this period


def test_grid_of_another_entity_shows_only_its_own_previous_answers(fx, client_for, two_periods):
    entity = fx.entities["B"]
    html = client_for(fx.users["user_b"]).get(reverse("datarequests:topic", args=[entity.id, "E1"])).content.decode()
    assert "412.350" not in html and "1.200" not in html
    assert client_for(fx.users["user_b"]).get(reverse("datarequests:topic", args=[fx.entities["A"].id, "E1"])).status_code in (403, 404)


def test_scope3_screen_shows_last_years_amount_per_spend_category(fx, client_for, two_periods):
    from scope3.models import SpendCategory, SpendLine

    fy2026, _ = two_periods
    entity, admin = fx.entities["A"], fx.users["admin"]
    steel = SpendCategory.objects.create(group=entity.group, name="Steel", scope3_number=1, sector_code="331110", created_by=admin)
    for amount in ("600.00", "400.50"):
        SpendLine.objects.create(entity=entity, period=fy2026, spend_category=steel, amount=Decimal(amount), currency="EUR",
                                 supplier_country="NLD", label="measured", entered_by=fx.users["user_a"])
    html = client_for(fx.users["user_a"]).get(reverse("scope3:entity", args=[entity.id])).content.decode()
    assert "FY2026 (previous): 1.000,50 EUR" in html  # 600.00 + 400.50
    assert 'value="1.000,50"' not in html
