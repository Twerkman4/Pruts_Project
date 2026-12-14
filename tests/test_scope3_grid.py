"""Scope 3 amounts in a grid and the "other" category (SPEC 6.3, tasks/step-34-scope3-grid.md)."""

from decimal import Decimal

import pytest
from django.urls import reverse

from audit.models import AuditAction, AuditLogEntry
from core.texts import t
from scope3 import grid, services
from scope3.models import SpendLine
from tests.test_calculations import answered, period, request_  # noqa: F401 (shared scenario fixtures)
from tests.test_scope3 import _category, amounts, group, short_list  # noqa: F401


def _url(fx, key="A"):
    return reverse("scope3:entity", args=[fx.entities[key].id])


def _new(sc):
    return f"n{sc.id}"


def _line_log():
    return AuditLogEntry.objects.filter(object_type="scope3.SpendLine")


def test_every_active_spend_category_is_a_fixed_row(fx, client_for, group, short_list):
    page = client_for(fx.users["user_a"]).get(_url(fx)).content.decode()
    for sc in group.spend_categories.filter(is_active=True):
        assert f'name="a-{_new(sc)}"' in page, sc.name
    assert 'data-columns="a,c,k,d,l,r"' in page


def test_grid_saves_new_lines_with_the_user_notation(fx, client_for, group, short_list):
    steel, paper = _category(group, "steel_iron"), group.spend_categories.exclude(name=_category(group, "steel_iron").name).first()
    data = {f"a-{_new(steel)}": "2.500,50", f"c-{_new(steel)}": "eur", f"k-{_new(steel)}": "nld", f"l-{_new(steel)}": "measured",
            f"a-{_new(paper)}": "100", f"c-{_new(paper)}": "EUR", f"k-{_new(paper)}": "DEU", f"l-{_new(paper)}": "estimated",
            f"r-{_new(paper)}": "From the budget."}
    before = _line_log().count()
    assert client_for(fx.users["user_a"]).post(_url(fx), data).status_code == 302
    lines = {ln.spend_category_id: ln for ln in SpendLine.objects.filter(entity=fx.entities["A"])}
    assert lines[steel.id].amount == Decimal("2500.50") and lines[steel.id].currency == "EUR"
    assert lines[paper.id].supplier_country == "DEU" and lines[paper.id].label == "estimated"
    assert _line_log().count() == before + 2


def test_one_wrong_row_saves_nothing(fx, client_for, group, short_list):
    steel = _category(group, "steel_iron")
    other = group.spend_categories.exclude(pk=steel.pk).first()
    data = {f"a-{_new(steel)}": "100", f"c-{_new(steel)}": "EUR", f"k-{_new(steel)}": "NLD", f"l-{_new(steel)}": "measured",
            f"a-{_new(other)}": "-5", f"c-{_new(other)}": "EUR", f"k-{_new(other)}": "NLD", f"l-{_new(other)}": "measured"}
    response = client_for(fx.users["user_a"]).post(_url(fx), data)
    page = response.content.decode()
    assert response.status_code == 200 and "Nothing was saved" in page and "Rows with an error: 1" in page
    assert 'value="-5"' in page  # the user keeps what they typed
    assert not SpendLine.objects.filter(entity=fx.entities["A"]).exists()


def test_unchanged_grid_changes_nothing_and_cleared_amount_removes_the_line(fx, client_for, group, amounts):
    client = client_for(fx.users["user_a"])
    from core import numbers

    token = numbers.activate("nl")
    try:
        groups = grid.build(fx.entities["A"], fx.periods[("northwind", "fy2026")])
    finally:
        numbers.reset(token)
    data = {}
    for row in [r for g in groups for r in g.rows]:
        data.update({f"a-{row.key}": row.amount, f"c-{row.key}": row.currency, f"k-{row.key}": row.country,
                     f"d-{row.key}": row.description, f"l-{row.key}": row.label, f"r-{row.key}": row.reason})
    before = _line_log().count()
    assert client.post(_url(fx), data).status_code == 302
    assert _line_log().count() == before
    line = SpendLine.objects.filter(entity=fx.entities["A"]).first()
    data[f"a-l{line.id}"] = ""
    client.post(_url(fx), data)
    assert not SpendLine.objects.filter(pk=line.pk).exists()
    assert _line_log().order_by("id").last().action == AuditAction.DELETE


@pytest.mark.parametrize("role", ["user_a", "manager_a", "other_admin"])
def test_grid_of_another_entity_is_refused(fx, client_for, group, amounts, role):
    steel = _category(group, "steel_iron")
    client = client_for(fx.users[role])
    data = {f"a-{_new(steel)}": "5", f"c-{_new(steel)}": "EUR", f"k-{_new(steel)}": "NLD", f"l-{_new(steel)}": "measured"}
    before = SpendLine.objects.filter(entity=fx.entities["B"]).count()
    assert client.post(_url(fx, "B"), data).status_code in (403, 404)
    assert SpendLine.objects.filter(entity=fx.entities["B"]).count() == before


@pytest.mark.parametrize("role", ["reviewer", "auditor"])
def test_group_roles_read_the_grid_but_cannot_save(fx, client_for, group, amounts, role):
    client = client_for(fx.users[role])
    page = client.get(_url(fx)).content.decode()
    assert " disabled" in page and t("grid.read_only") in page
    steel = _category(group, "steel_iron")
    assert client.post(_url(fx), {f"a-{_new(steel)}": "5"}).status_code == 403


def test_grid_is_locked_after_submission(fx, client_for, group, amounts):
    services.submit(fx.users["manager_a"], fx.entities["A"], True)
    steel = _category(group, "steel_iron")
    client = client_for(fx.users["user_a"])
    assert client.post(_url(fx), {f"a-{_new(steel)}": "5", f"c-{_new(steel)}": "EUR", f"k-{_new(steel)}": "NLD",
                                  f"l-{_new(steel)}": "measured"}).status_code == 403


# Other category ----------------------------------------------------------------------------------------------------

def test_other_category_needs_a_description(fx, client_for, group, short_list):
    steel = _category(group, "steel_iron")
    services.set_requires_description(fx.users["admin"], steel, True)
    log = AuditLogEntry.objects.filter(object_type="scope3.SpendCategory", object_id=str(steel.id)).order_by("id").last()
    assert log.old_value["requires_description"] is False and log.new_value["requires_description"] is True
    client = client_for(fx.users["user_a"])
    row = {f"a-{_new(steel)}": "100", f"c-{_new(steel)}": "EUR", f"k-{_new(steel)}": "NLD", f"l-{_new(steel)}": "measured"}
    page = client.post(_url(fx), row).content.decode()
    assert t("scope3.error.description_required") in page and not SpendLine.objects.exists()
    assert client.post(_url(fx), {**row, f"d-{_new(steel)}": "Cleaning and catering"}).status_code == 302
    assert SpendLine.objects.get().description == "Cleaning and catering"


@pytest.mark.parametrize("role", ["user_a", "manager_a", "reviewer", "auditor", "other_admin"])
def test_only_the_group_admin_marks_an_other_category(fx, client_for, group, short_list, role):
    steel = _category(group, "steel_iron")
    assert client_for(fx.users[role]).post(reverse("scope3:spend_category_description", args=[steel.id])).status_code in (403, 404)
    steel.refresh_from_db()
    assert not steel.requires_description


def test_other_share_per_currency(fx, group, short_list):
    steel = _category(group, "steel_iron")
    services.set_requires_description(fx.users["admin"], steel, True)
    other = group.spend_categories.exclude(pk=steel.pk).first()

    class L:
        def __init__(self, sc, amount, currency):
            self.spend_category, self.amount, self.currency = sc, Decimal(amount), currency

    steel.refresh_from_db()
    shares = services.other_shares([L(steel, "250.00", "EUR"), L(other, "500.00", "EUR"), L(other, "100.00", "USD")])
    # hand calculation: EUR 250 / 750 = 33.33.. % -> 33.3 %; USD has no other amount
    assert shares == [
        {"currency": "EUR", "total": Decimal("750.00"), "other": Decimal("250.00"), "share": Decimal("33.3")},
        {"currency": "USD", "total": Decimal("100.00"), "other": Decimal("0"), "share": Decimal("0.0")},
    ]


def test_group_overview_shows_the_other_share(fx, client_for, group, amounts):
    steel = _category(group, "steel_iron")
    services.set_requires_description(fx.users["admin"], steel, True)
    page = client_for(fx.users["admin"]).get(reverse("scope3:overview", args=[group.id])).content.decode()
    assert t("scope3.col.other") in page and "% of the total" in page
