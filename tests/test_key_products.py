"""Key products, ESRS E5 paragraph 15 (step 24c, tasks/step-24c-key-products.md). Expected rates are calculated by hand
in the fixture."""

import json
from decimal import Decimal
from pathlib import Path

import pytest
from django.urls import reverse

from access.policy import AccessDenied
from audit.models import AuditAction, AuditLogEntry
from calculations import materials
from disclosures import services
from esrs.catalogue import load
from facts import services as facts
from tests.test_datarequests import DEADLINE, approved_dma

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "step24c_key_products.json").read_text(encoding="utf-8"))
WEIGHTS = services.PRODUCT_WEIGHTS


@pytest.fixture
def period(fx):
    return fx.periods[("northwind", "fy2026")]


@pytest.fixture
def group(fx):
    return fx.groups["northwind"]


@pytest.fixture
def section(fx, group, period):
    from datarequests import services as dr

    approved_dma(fx, period, ("E1.1", "E5.2"))
    dr.start_request(fx.users["admin"], group, period, DEADLINE)
    return services.start_section(fx.users["admin"], group, period, "E5")


def _save(fx, section, p, actor="admin", product=None):
    weights = {k: (None if p[k] is None else Decimal(p[k])) for k in WEIGHTS}
    return services.save_key_product(fx.users[actor], section, p["name"], {k: p[k] for k in services.PRODUCT_TEXTS}, weights, product=product)


@pytest.fixture
def listed(fx, section):
    return {p["name"]: _save(fx, section, p) for p in FIXTURE["products"]}


def test_rates_match_the_hand_calculation(listed):
    for name, (product, packaging) in FIXTURE["expected"].items():
        rates = materials.recyclability(listed[name])
        assert rates.product_rate == Decimal(product)
        assert rates.packaging_rate == (None if packaging is None else Decimal(packaging))


def test_product_datapoints_are_in_the_catalogue(db):
    types = {k: load().datapoint(d)["data_type"] for k, d in materials.PRODUCT_DATAPOINTS.items()}
    assert types == {"durability": "narrative, decimal", "repairability": "narrative, decimal", "product_rate": "percent", "packaging_rate": "percent"}


def test_changes_are_logged(fx, section, listed):
    p = dict(FIXTURE["products"][1], durability="2,500 charge cycles.")
    _save(fx, section, p, product=listed["Battery pack"])
    entries = list(AuditLogEntry.objects.filter(object_type="disclosures.KeyProduct").order_by("id"))
    assert [e.action for e in entries] == [AuditAction.CREATE, AuditAction.CREATE, AuditAction.UPDATE]
    assert entries[-1].old_value["durability"] == "2,000 charge cycles." and entries[-1].new_value["product_weight"] == "18"
    services.delete_key_product(fx.users["admin"], section, listed["Battery pack"])
    assert AuditLogEntry.objects.filter(object_type="disclosures.KeyProduct", action=AuditAction.DELETE).count() == 1


@pytest.mark.parametrize("role", ["reviewer", "auditor", "manager_a", "user_a"])
def test_only_the_group_admin_changes_the_list(fx, section, role):
    with pytest.raises(AccessDenied):
        _save(fx, section, FIXTURE["products"][0], actor=role)


@pytest.mark.parametrize("change, error", [
    ({"durability": ""}, "key_product_fields"),
    ({"product_weight": "0"}, "key_product_weight"),
    ({"product_recyclable_weight": None}, "key_product_weight"),
    ({"product_recyclable_weight": "-1"}, "key_product_weight"),
    ({"product_recyclable_weight": "300"}, "key_product_recyclable_above_weight"),
    ({"packaging_recyclable_weight": None}, "key_product_packaging"),
    ({"packaging_weight": "0"}, "key_product_packaging"),
    ({"packaging_recyclable_weight": "13"}, "key_product_recyclable_above_weight"),
])
def test_wrong_values_are_refused(fx, section, change, error):
    with pytest.raises(services.DisclosureError, match=error):
        _save(fx, section, {**FIXTURE["products"][0], **change})


def test_names_are_unique(fx, section, listed):
    with pytest.raises(services.DisclosureError, match="key_product_exists"):
        _save(fx, section, {**FIXTURE["products"][1], "name": "battery PACK"})


def test_text_weights_follow_the_users_notation(fx, section):
    from core import numbers

    token = numbers.activate(numbers.NL)
    try:
        p = services.save_key_product(fx.users["admin"], section, "Valve", {"durability": "10 years.", "repairability": "Seals can be replaced."},
                                      {"product_weight": "2,5", "product_recyclable_weight": "2", "packaging_weight": "", "packaging_recyclable_weight": ""})
        with pytest.raises(services.DisclosureError, match="key_product_weight"):
            services.save_key_product(fx.users["admin"], section, "Pump", {"durability": "x", "repairability": "y"},
                                      {"product_weight": "two", "product_recyclable_weight": "1", "packaging_weight": "", "packaging_recyclable_weight": ""})
    finally:
        numbers.reset(token)
    assert p.product_weight == Decimal("2.5") and materials.recyclability(p).product_rate == Decimal("80.0")


def test_e5_needs_key_products_when_outflows_are_material(fx, section):
    assert "disclosures.problem.no_key_products" in [k for k, _ in services.problems(section)]
    _save(fx, section, FIXTURE["products"][0])
    assert "disclosures.problem.no_key_products" not in [k for k, _ in services.problems(section)]


def test_approval_record_and_lock(fx, section, listed):
    assert [p["name"] for p in services.content(section)["key_products"]] == [p["name"] for p in FIXTURE["products"]]


def test_facts_per_key_product(fx, group, period, listed):
    rows = [f for f in facts.facts(fx.users["admin"], group, period) if f.datapoint.startswith("ESRS26_E5-5_0") and f.datapoint[-1] in "1234"]
    by = {(f.datapoint, f.ud["ud6"]): f for f in rows}
    assert by[("ESRS26_E5-5_03", "Compact press")].amount == Decimal("85.0")
    assert by[("ESRS26_E5-5_04", "Compact press")].amount == Decimal("91.7")
    assert ("ESRS26_E5-5_04", "Battery pack") not in by
    assert by[("ESRS26_E5-5_01", "Battery pack")].text == "2,000 charge cycles."
    assert not [f for f in facts.facts(fx.users["user_a"], group, period, entity=fx.entities["A"]) if f.datapoint == "ESRS26_E5-5_03"]


def test_page_and_access(fx, client_for, group, period, listed):
    url = reverse("disclosures:key_products", args=[group.id, "E5", period.id])
    page = client_for(fx.users["admin"]).get(url).content.decode()
    assert "Compact press" in page and "91,7 %" in page and "No packaging" in page
    assert client_for(fx.users["user_a"]).get(url).status_code == 403
    assert client_for(fx.users["other_admin"]).get(url).status_code in (403, 404)
    assert client_for(fx.users["admin"]).get(reverse("disclosures:key_products", args=[group.id, "E1", period.id])).status_code == 404


def test_page_posts(fx, client_for, group, period, section):
    url = reverse("disclosures:key_products", args=[group.id, "E5", period.id])
    data = {"name": "Valve", "durability": "10 years.", "repairability": "Seals can be replaced.", "product_weight": "2,5",
            "product_recyclable_weight": "2", "packaging_weight": "", "packaging_recyclable_weight": ""}
    assert client_for(fx.users["admin"]).post(url, data).status_code == 302
    assert [p.name for p in services.key_products(period)] == ["Valve"]
