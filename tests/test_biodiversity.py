"""Biodiversity and ecosystems, ESRS E4 (step 31, tasks/step-31-biodiversity.md). Only the group fills in E4: texts,
the locations of the material IROs in the own operations and the group's own metrics. Fictional test data."""

from decimal import Decimal

import pytest
from django.urls import reverse

from access.policy import AccessDenied
from audit.models import AuditAction, AuditLogEntry
from datarequests import services as dr
from disclosures import services, structure
from esrs.catalogue import load, where_in_tool
from facts import services as facts
from materiality import services as dma_services


@pytest.fixture
def period(fx):
    return fx.periods[("northwind", "fy2026")]


@pytest.fixture
def group(fx):
    return fx.groups["northwind"]


@pytest.fixture
def iros(fx, group, period):
    """An approved DMA with E4.1 material and two IROs: one in the own operations, one upstream."""
    admin = fx.users["admin"]
    dma = dma_services.start_assessment(admin, group, period)
    out = {}
    for item in dma.items.select_related("sub_topic"):
        dma_services.assess_item(admin, item, 4 if item.code in ("E1.1", "E4.1") else 1, 1, "Workshop, 12 Nov 2026.")
        if item.code == "E4.1":
            out["own"] = dma_services.add_iro(admin, item, description="Land take for the new warehouse", iro_type="impact",
                                              actuality="actual", effect="negative", value_chain_location="own_operations",
                                              time_horizon="short")
            out["upstream"] = dma_services.add_iro(admin, item, description="Timber from forests at risk", iro_type="impact",
                                                   actuality="potential", effect="negative", value_chain_location="upstream",
                                                   time_horizon="medium")
    dma_services.approve(admin, dma)
    return out


@pytest.fixture
def section(fx, group, period, iros):
    return services.start_section(fx.users["admin"], group, period, "E4")


@pytest.fixture
def sites(fx):
    return {"A1": dr.add_site(fx.users["user_a"], fx.entities["A"], "Plant A1", "production", "NL"),
            "B1": dr.add_site(fx.users["user_b"], fx.entities["B"], "Plant B1", "production", "DE")}


@pytest.fixture
def location(fx, section, sites, iros):
    return services.save_biodiversity_location(fx.users["admin"], section, sites["A1"], iros["own"], "Fictional Heath",
                                               "Natura 2000 site", "Building on 2 ha next to the heath")


@pytest.fixture
def metric(fx, section):
    from core import numbers

    token = numbers.activate(numbers.NL)  # the notation 1.234,56 (SPEC 5.7)
    try:
        return services.save_biodiversity_metric(fx.users["admin"], section, "Land converted", "ha", "2,5", "Site survey 2026")
    finally:
        numbers.reset(token)


# Structure -----------------------------------------------------------------------------------------------------------

def test_every_e4_datapoint_is_in_the_tool(db):
    for d in load().datapoints:
        if d["topic"] == "E4":
            assert where_in_tool(d["id"]) == "disclosures", d["id"]


def test_e4_1_and_offsets_follow_the_start_questions(fx, section):
    asks = {a.datapoint_id: a for r in structure.E4_NARRATIVE.values() for a in r.asks}
    assert not structure.applies(asks["ESRS26_E4-1_01"], section) and not structure.applies(asks["ESRS26_E4-3_01"], section)
    services.set_switch(fx.users["admin"], section, structure.BIODIVERSITY_PLAN, True)
    services.set_switch(fx.users["admin"], section, structure.BIODIVERSITY_OFFSETS, True)
    section.refresh_from_db()
    assert all(structure.applies(a, section) for a in asks.values())


def test_offset_financing_is_an_amount_in_eur(fx, section):
    services.set_switch(fx.users["admin"], section, structure.BIODIVERSITY_OFFSETS, True)
    answer = services.save_answer(fx.users["admin"], section, "ESRS26_E4-3_01", "financing", amount=Decimal("15000.50"))
    assert answer.amount == Decimal("15000.50") and answer.text == ""
    aim = services.save_answer(fx.users["admin"], section, "ESRS26_E4-3_01", "aim", text="No net loss of heathland.")
    assert aim.text and aim.amount is None
    with pytest.raises(services.DisclosureError, match="negative"):
        services.save_answer(fx.users["admin"], section, "ESRS26_E4-3_01", "financing", amount=Decimal("-1"))


# Locations -----------------------------------------------------------------------------------------------------------

def test_the_group_admin_links_sites_to_iros_with_audit(fx, section, location, iros):
    assert location.iro == iros["own"] and location.sensitive_area == "Fictional Heath"
    assert AuditLogEntry.objects.filter(object_type="disclosures.BiodiversityLocation", action=AuditAction.CREATE).count() == 1
    services.save_biodiversity_location(fx.users["admin"], section, location.site, iros["own"], location=location)
    location.refresh_from_db()
    assert location.sensitive_area == "" and AuditLogEntry.objects.filter(
        object_type="disclosures.BiodiversityLocation", action=AuditAction.UPDATE).count() == 1


@pytest.mark.parametrize("area, area_type, activity", [("Heath", "", "Building"), ("Heath", "Natura 2000", ""), ("", "Natura 2000", "")])
def test_a_sensitive_area_needs_type_and_activity(fx, section, sites, iros, area, area_type, activity):
    with pytest.raises(services.DisclosureError, match="biodiversity_area_fields"):
        services.save_biodiversity_location(fx.users["admin"], section, sites["A1"], iros["own"], area, area_type, activity)


def test_only_own_operations_iros_and_group_sites(fx, section, sites, iros):
    with pytest.raises(services.DisclosureError, match="biodiversity_iro"):
        services.save_biodiversity_location(fx.users["admin"], section, sites["A1"], iros["upstream"])
    from datarequests.models import Site

    other = Site.objects.create(entity=fx.entities["X"], name="Plant X1", site_type="production", country="BE")
    with pytest.raises(services.DisclosureError, match="biodiversity_site"):
        services.save_biodiversity_location(fx.users["admin"], section, other, iros["own"])


def test_a_site_is_linked_once_per_iro(fx, section, location, iros):
    with pytest.raises(services.DisclosureError, match="biodiversity_location_exists"):
        services.save_biodiversity_location(fx.users["admin"], section, location.site, iros["own"])


def test_e4_needs_a_location_for_material_own_operations_iros(fx, section, sites, iros):
    assert ("disclosures.problem.no_biodiversity_locations", "") in services.problems(section)
    services.save_biodiversity_location(fx.users["admin"], section, sites["B1"], iros["own"])
    assert ("disclosures.problem.no_biodiversity_locations", "") not in services.problems(section)


@pytest.mark.parametrize("role", ["reviewer", "auditor", "manager_a", "user_a"])
def test_only_the_group_admin_edits_the_lists(fx, section, sites, iros, role):
    with pytest.raises(AccessDenied):
        services.save_biodiversity_location(fx.users[role], section, sites["A1"], iros["own"])
    with pytest.raises(AccessDenied):
        services.save_biodiversity_metric(fx.users[role], section, "Land converted", "ha", "1", "Survey")


# Metrics -------------------------------------------------------------------------------------------------------------

def test_metrics_keep_the_exact_value_of_the_group(fx, section, metric):
    assert metric.value == Decimal("2.5") and metric.unit == "ha"
    with pytest.raises(services.DisclosureError, match="biodiversity_metric_exists"):
        services.save_biodiversity_metric(fx.users["admin"], section, "land CONVERTED", "ha", Decimal("1"), "Survey")
    with pytest.raises(services.DisclosureError, match="biodiversity_metric_value"):
        services.save_biodiversity_metric(fx.users["admin"], section, "Trees planted", "count", "many", "Count")
    services.delete_biodiversity_metric(fx.users["admin"], section, metric)
    assert AuditLogEntry.objects.filter(object_type="disclosures.BiodiversityMetric", action=AuditAction.DELETE).count() == 1


# Approval, facts, screens --------------------------------------------------------------------------------------------

def test_lists_are_in_the_approval_record_and_locked(fx, section, location, metric):
    admin = fx.users["admin"]
    for kind in ("policies", "actions", "targets"):
        services.set_no_items_reason(admin, section, kind, "Not yet adopted; planned for 2028.")
    for switch in (structure.BIODIVERSITY_PLAN, structure.BIODIVERSITY_OFFSETS):
        services.set_switch(admin, section, switch, False)
    for dp in ("ESRS26_E4-2_01", "ESRS26_E4-2_02"):
        services.save_answer(admin, section, dp, "", text="Fictional policy text for the test.")
    services.approve(admin, section)
    section.refresh_from_db()
    record = section.approval_record
    assert record["biodiversity_locations"][0]["sensitive_area"] == "Fictional Heath"
    assert record["biodiversity_metrics"][0]["value"] == "2.5000"
    with pytest.raises(AccessDenied):
        services.save_biodiversity_metric(admin, section, "Trees planted", "count", "10", "Count")


def test_facts_carry_locations_and_metrics(fx, group, period, location, metric):
    rows = facts.facts(fx.users["admin"], group, period)
    by_dp = {f.datapoint: f for f in rows if f.datapoint.startswith("ESRS26_E4-5")}
    assert by_dp["ESRS26_E4-5_01"].site == "Plant A1" and "Land take" in by_dp["ESRS26_E4-5_01"].text
    assert by_dp["ESRS26_E4-5_02"].text == "Fictional Heath (Natura 2000 site)"
    assert by_dp["ESRS26_E4-5_04"].amount == Decimal("2.5") and by_dp["ESRS26_E4-5_04"].unit == "ha"


def test_entity_facts_have_no_group_biodiversity(fx, group, period, location, metric):
    rows = facts.facts(fx.users["user_a"], group, period, entity=fx.entities["A"])
    assert not [f for f in rows if f.datapoint.startswith("ESRS26_E4-")]


def test_biodiversity_page_posts_and_shows(fx, client_for, group, period, section, sites, iros):
    admin = client_for(fx.users["admin"])
    url = reverse("disclosures:biodiversity", args=[group.id, "E4", period.id])
    assert admin.post(url, {"list": "location", "site": sites["A1"].id, "iro": iros["own"].id}).status_code == 302
    assert admin.post(url, {"list": "metric", "name": "Land converted", "unit": "ha", "value": "2,5", "method": "Survey"}).status_code == 302
    page = admin.get(url).content.decode()
    assert "Plant A1" in page and "Land converted" in page and "2,5" in page
    overview = admin.get(reverse("disclosures:overview", args=[group.id, "E4"]) + f"?period={period.id}").content.decode()
    assert "Biodiversity locations and metrics (E4-5)" in overview and "transition plan for biodiversity" in overview


def test_entity_users_and_other_tenants_cannot_open_the_page(fx, client_for, group, period, section):
    url = reverse("disclosures:biodiversity", args=[group.id, "E4", period.id])
    for user in ("user_a", "manager_a"):
        assert client_for(fx.users[user]).get(url).status_code == 403
        assert client_for(fx.users[user]).post(url, {"list": "metric", "name": "x"}).status_code == 403
    assert client_for(fx.users["other_admin"]).get(url).status_code in (403, 404)


def test_biodiversity_page_is_only_for_e4(fx, client_for, group, period, section):
    assert client_for(fx.users["admin"]).get(reverse("disclosures:biodiversity", args=[group.id, "E1", period.id])).status_code == 404
