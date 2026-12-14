"""GHG accounts like OneStream (step 46, SPEC 6.6). Parents are the sums of their children; totals on top; per node of
the entity tree; in the Excel export. Expected values are the hand calculations of the step 05 and step 06 fixtures."""

import io
import json
from decimal import Decimal
from pathlib import Path

import pytest
from django.urls import reverse
from openpyxl import load_workbook

from calculations import accounts
from tenancy import services as tenancy_services
from tests.test_calculations import answered, period, request_  # noqa: F401 (shared scenario)
from tests.test_scope3 import amounts, group, run, short_list  # noqa: F401 (shared scenario)

FIXTURES = Path(__file__).parent / "fixtures"
EMISSIONS = json.loads((FIXTURES / "step05_emissions.json").read_text(encoding="utf-8"))
SCOPE3 = json.loads((FIXTURES / "step06_scope3.json").read_text(encoding="utf-8"))


def _by_key(emissions):
    return {a.key: a for a in accounts.build(emissions)}


def _expected(entity, key):
    return Decimal(EMISSIONS["expected_totals_tonnes"][entity][key])


def test_scopes_and_totals_match_the_hand_calculation(fx, run):  # noqa: F811
    a = _by_key(list(run.emissions.select_related("spend_line__spend_category")))
    scope1 = _expected("A", "scope1") + _expected("B", "scope1")
    location = _expected("A", "scope2_location") + _expected("B", "scope2_location")
    market = _expected("A", "scope2_market") + _expected("B", "scope2_market")
    scope3 = sum(Decimal(v) for v in SCOPE3["expected_scope3_tonnes"].values())
    assert a["scope1"].tonnes == scope1
    assert a["scope2_location"].tonnes == location and a["scope2_market"].tonnes == market
    assert a["scope3"].tonnes == scope3
    assert a["total_location"].tonnes == scope1 + location + scope3
    assert a["total_market"].tonnes == scope1 + market + scope3
    for number, expected in SCOPE3["expected_by_category_tonnes"].items():
        assert a[f"cat{number}"].tonnes == Decimal(expected), number


def test_every_parent_is_the_sum_of_its_children_and_order_is_parent_first(fx, run):  # noqa: F811
    built = accounts.build(list(run.emissions.select_related("spend_line__spend_category")))
    seen = set()
    for account in built:
        assert not account.parent or account.parent in seen
        seen.add(account.key)
        if account.is_parent and account.children:
            given = [c.kg for c in account.children if c.kg is not None]
            assert account.kg == (sum(given, Decimal(0)) if given else None)
            assert account.open == sum(c.open for c in account.children)
    assert built[0].label.startswith("Total GHG emissions, location-based")
    assert [a.key for a in built if a.depth == 1 and a.parent == "scope3"] == sorted(
        [a.key for a in built if a.depth == 1 and a.parent == "scope3"], key=lambda k: int(k[3:]))


def test_no_result_is_a_dash_not_zero(db):
    a = _by_key([])
    assert a["scope1"].tonnes is None and a["total_location"].tonnes is None


def test_page_per_node_and_rights(fx, client_for, group, run):  # noqa: F811
    admin = fx.users["admin"]
    unit = tenancy_services.create_unit(admin, group, "Manufacturing")
    tenancy_services.update_entity(admin, fx.entities["B"], unit=unit)
    url = reverse("calculations:overview", args=[group.id])
    page = client_for(admin).get(url).content.decode()
    assert "GHG accounts" in page and f"{group.name} (cons)" in page and "Manufacturing (cons)" in page
    only_b = client_for(admin).get(f"{url}?scope=e{fx.entities['B'].id}")
    rows = {r["a"].key: r["a"] for r in only_b.context["account_rows"]}
    assert rows["scope1"].tonnes is None  # entity B has no scope 1 result
    assert rows["scope3"].tonnes == Decimal(SCOPE3["expected_scope3_tonnes"]["B"])
    unit_rows = {r["a"].key: r["a"] for r in client_for(admin).get(f"{url}?scope=u{unit.id}").context["account_rows"]}
    assert unit_rows["scope3"].tonnes == rows["scope3"].tonnes
    for user in ("reviewer", "auditor"):
        assert client_for(fx.users[user]).get(url).status_code == 200
    for user in ("user_a", "other_admin"):
        assert client_for(fx.users[user]).get(url).status_code in (403, 404)


def test_excel_sheet_has_a_column_per_node(fx, client_for, group, run):  # noqa: F811
    response = client_for(fx.users["admin"]).get(reverse("facts:group_export_xlsx", args=[group.id]))
    sheet = load_workbook(io.BytesIO(response.content))["GHG accounts"]
    header = [c.value for c in sheet[2]]
    assert header[1] == f"{group.name} (cons)"
    rows = {r[0].strip(): r for r in sheet.iter_rows(min_row=3, values_only=True)}
    scope1 = rows["Scope 1 GHG emissions (total)"]
    assert Decimal(str(scope1[1])) == _expected("A", "scope1") + _expected("B", "scope1")
    a_col = header.index(fx.entities["A"].name)
    assert Decimal(str(scope1[a_col])) == _expected("A", "scope1")


def test_account_dimension_total_ghg_equals_the_scopes(fx, group, run):  # noqa: F811 (step 47)
    from facts import hierarchy, services

    rows = hierarchy.build(services.facts(fx.users["admin"], group, run.period), "E1")
    total = next(r for r in rows if r.key.endswith("/ghg_total_location|tCO2e"))
    scope1 = _expected("A", "scope1") + _expected("B", "scope1")
    location = _expected("A", "scope2_location") + _expected("B", "scope2_location")
    scope3 = sum(Decimal(v) for v in SCOPE3["expected_scope3_tonnes"].values())
    assert total.amount == scope1 + location + scope3
    children = [r for r in rows if r.parent == total.key and r.kind == "account"]
    assert [c.key.split("/")[-1] for c in children] == ["ESRS26_E1-8_01|tCO2e", "ESRS26_E1-8_03|tCO2e", "ESRS26_E1-8_05|tCO2e"]
