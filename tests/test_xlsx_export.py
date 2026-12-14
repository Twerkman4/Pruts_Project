"""Excel export (SPEC 5.7, tasks/step-38-excel-export.md)."""

from decimal import Decimal
from io import BytesIO

import pytest
from django.urls import reverse
from openpyxl import load_workbook

from audit.models import AuditAction, AuditLogEntry
from core.texts import t
from facts import services as facts, xlsx
from tenancy import services as tenancy_services
from tests.test_calculations import answered, period, request_  # noqa: F401 (shared scenario fixtures)
from tests.test_scope3 import amounts, group, run, short_list  # noqa: F401


def _book(response):
    assert response.status_code == 200, response.status_code
    return load_workbook(BytesIO(response.content))


def _group_url(fx, query=""):
    return reverse("facts:group_export_xlsx", args=[fx.groups["northwind"].id]) + query


def test_theme_of_datapoint():
    assert xlsx.theme_of("ESRS26_E1-7_04") == "E1"
    assert xlsx.theme_of("ESRS26_S1-13_05") == "S1"
    assert xlsx.theme_of("ESRS26_BP-2_01") == "ESRS2"


def test_facts_sheet_has_the_rows_of_the_csv(fx, client_for, run):
    book = _book(client_for(fx.users["admin"]).get(_group_url(fx)))
    sheet = book[t("xlsx.sheet.facts")]
    expected = facts.facts(fx.users["admin"], fx.groups["northwind"], run.period)
    assert sheet.max_row == len(expected) + 2  # names and descriptions on top
    assert [c.value for c in sheet[1]] == [t(f"facts.col.{c}") for c in xlsx.dim.COLUMNS]
    assert t("quality.title") in book.sheetnames and t("grid.topic.E1") in book.sheetnames
    assert AuditLogEntry.objects.filter(action=AuditAction.EXPORT, new_value__export="facts_xlsx").exists()


def test_subtotals_are_exact_sums_and_shares_are_not_added(fx, client_for, run):
    admin = fx.users["admin"]
    unit = tenancy_services.create_unit(admin, fx.groups["northwind"], "Manufacturing")
    for key in ["A", "B"]:
        tenancy_services.update_entity(admin, fx.entities[key], unit=unit)
    sheet = _book(client_for(admin).get(_group_url(fx)))[t("grid.topic.E1")]
    rows = {r[0].strip(): r for r in sheet.iter_rows(min_row=4, values_only=True)}
    a, b = fx.entities["A"].name, fx.entities["B"].name
    group_row, unit_row = rows[fx.groups["northwind"].cons_name], rows["Manufacturing (cons)"]  # step 45
    units = [c.value for c in sheet[3]]
    all_facts = facts.facts(admin, fx.groups["northwind"], run.period)
    checked = 0
    for col, unit_name in enumerate(units[1:], start=1):
        va, vb = rows[a][col], rows[b][col]
        if va is None or vb is None:
            continue
        datapoint = sheet.cell(row=1, column=col + 1).value
        summable = all(xlsx.summable(f) for f in all_facts if f.datapoint == datapoint and f.unit == unit_name)
        if summable:
            # Excel keeps numbers as 15-digit floats: the sum is exact in the tool, the file can differ in the 15th digit
            assert unit_row[col] == pytest.approx(va + vb, rel=1e-12) and group_row[col] == unit_row[col]
            checked += 1
        else:
            assert unit_row[col] is None
    assert checked > 0


def test_theme_and_unit_filters(fx, client_for, run):
    admin = fx.users["admin"]
    unit = tenancy_services.create_unit(admin, fx.groups["northwind"], "Trade")
    tenancy_services.update_entity(admin, fx.entities["B"], unit=unit)
    book = _book(client_for(admin).get(_group_url(fx, f"?theme=E1&unit={unit.id}")))
    names = {r[0] for r in book[t("xlsx.sheet.facts")].iter_rows(min_row=3, values_only=True)}
    assert names == {fx.entities["B"].name}
    assert t("grid.topic.ESRS2") not in book.sheetnames


def test_entity_export_has_only_own_data(fx, client_for, run):
    book = _book(client_for(fx.users["user_a"]).get(reverse("facts:entity_export_xlsx", args=[fx.entities["A"].id])))
    names = {r[0] for r in book[t("xlsx.sheet.facts")].iter_rows(min_row=3, values_only=True)}
    assert names == {fx.entities["A"].name}
    assert t("quality.title") not in book.sheetnames


@pytest.mark.parametrize("role", ["user_a", "manager_a", "other_admin"])
def test_entity_users_cannot_download_the_group_or_another_entity(fx, client_for, run, role):
    client = client_for(fx.users[role])
    assert client.get(_group_url(fx)).status_code in (403, 404)
    assert client.get(reverse("facts:entity_export_xlsx", args=[fx.entities["B"].id])).status_code in (403, 404)


@pytest.mark.parametrize("name, args", [
    ("calculations:overview", "group"), ("calculations:water_group", "group"), ("calculations:waste_group", "group"),
    ("calculations:workforce_group", "group"), ("calculations:conduct_group", "group"), ("datarequests:overview", "group"),
    ("review:quality", "group"), ("calculations:entity", "entity"),
])
def test_download_button_on_the_overviews(fx, client_for, run, name, args):
    arg = fx.groups["northwind"].id if args == "group" else fx.entities["A"].id
    page = client_for(fx.users["admin"]).get(reverse(name, args=[arg])).content.decode()
    assert t("xlsx.download") in page, name
