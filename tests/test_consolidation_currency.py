"""Consolidation columns for money and ratio inputs (step 48, SPEC 5.1 and 6.3): Local in the entity's currency,
Translated in EUR at the Cornerstone rate, ratios calculated again at the node, inputs per kind. Expected values are the
hand calculations of the step 28b fixture (business conduct; B in GBP: GBP 0.74283 and EUR 0.85878 per USD)."""

from decimal import Decimal

from calculations.working_conditions import rates_for
from facts import account_catalogue as ac
from facts import hierarchy, services
from facts.consolidation import node_ratios
from tests.test_business_conduct import EXPECTED, answers, group, material, period, request_, users  # noqa: F401

CENT = Decimal("0.01")


def _build(fx, group, period, entities):
    names = {e.name for e in entities}
    facts = [f for f in services.facts(fx.users["admin"], group, period) if f.entity in names]
    return hierarchy.build(facts, "G1", rates=rates_for(period), ratios=node_ratios(period, entities))


def _row(rows, suffix):
    return next(r for r in rows if r.key.endswith(suffix))


def test_money_is_translated_to_eur(fx, group, period, answers):  # noqa: F811
    b = fx.entities["B"]
    b.local_currency = "GBP"
    b.save()
    entities = [fx.entities["A"], b]
    rows = _build(fx, group, period, entities)
    assert ac.violations(services.facts(fx.users["admin"], group, period)) == []
    total = _row(rows, "/ESRS26_G1-5_01|EUR")
    # by hand: A 4000 EUR + B 500 GBP / 0.74283 x 0.85878 = 4000 + 578.046 = 4578.05 EUR
    assert total.value.translated.quantize(CENT) == Decimal(EXPECTED["group_gbp"]["contributions"])
    assert total.value.local is None  # two currencies: no local amount
    assert total.value.share == total.value.translated and total.value.elimination == 0
    assert total.amount == total.value.translated
    only_b = _row(_build(fx, group, period, [b]), "/ESRS26_G1-5_01|EUR")
    assert only_b.value.local == Decimal("500") and only_b.value.local_unit == "GBP"
    assert only_b.value.translated.quantize(CENT) == Decimal(EXPECTED["group_gbp"]["contributions_b"])


def test_currency_without_rate_has_no_translated_amount(fx, group, period, answers):  # noqa: F811
    b = fx.entities["B"]
    b.local_currency = "XXX"
    b.save()
    rows = _build(fx, group, period, [b])
    total = _row(rows, "/ESRS26_G1-5_01|EUR")
    assert total.value.local == Decimal("500") and total.value.translated is None and total.amount is None


def test_invoices_within_terms_are_calculated_again_and_inputs_stay_apart(fx, group, period, answers):  # noqa: F811
    rows = _build(fx, group, period, [fx.entities["A"], fx.entities["B"]])
    share = _row(rows, "/ESRS26_G1-6_04|percent")
    assert share.amount == Decimal("85.5")  # (3600 + 1100) / (4000 + 1500), not the average 81.65
    inputs = {r.label: r.amount for r in rows if r.parent == share.key and r.kind == "input"}
    assert inputs == {"Input: All invoices paid": Decimal("5500"), "Input: Paid within standard terms": Decimal("4700")}


def test_excel_shows_local_and_translated_amounts(fx, client_for, group, period, answers):  # noqa: F811
    from io import BytesIO

    from django.urls import reverse
    from openpyxl import load_workbook

    from esrs import catalogue

    b = fx.entities["B"]
    b.local_currency = "GBP"
    b.save()
    response = client_for(fx.users["admin"]).get(reverse("facts:group_export_xlsx", args=[group.id]) + "?theme=G1")
    sheet = load_workbook(BytesIO(response.content))["Accounts and dimensions"]
    name = catalogue.load().datapoint("ESRS26_G1-5_01")["name"]
    rows = {r[0].strip(): r[3:] for r in sheet.iter_rows(min_row=3, values_only=True) if r[2].strip() == name}
    # by hand: B 500 GBP / 0.74283 x 0.85878 = 578.05 EUR; the group 4000 + 578.05 = 4578.05 EUR, no local amount
    unit, local, local_unit, translated, share, elimination, consolidated = rows[b.name]
    assert (unit, local, local_unit) == ("EUR", 500, "GBP")
    assert Decimal(str(translated)).quantize(CENT) == Decimal(EXPECTED["group_gbp"]["contributions_b"])
    assert elimination == 0 and consolidated == translated
    unit, local, local_unit, translated, *_ = rows[group.cons_name]
    assert local is None and Decimal(str(translated)).quantize(CENT) == Decimal(EXPECTED["group_gbp"]["contributions"])
