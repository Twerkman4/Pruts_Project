"""ESRS 2 basis (step 43, SPEC 5.12): BP-1, GOV-1 to GOV-4, IRO-1 and IRO-2 on a group page. Always applies once the
DMA is approved. The tool derives seven datapoints; the group admin answers the rest."""

from decimal import Decimal

import pytest
from django.urls import reverse

from access.policy import AccessDenied
from disclosures import esrs2, services, structure
from esrs import services as esrs
from esrs.catalogue import load, where_in_tool
from materiality.models import IRO
from tests.test_datarequests import approved_dma

GENERAL = structure.GENERAL


@pytest.fixture
def period(fx):
    return fx.periods[("northwind", "fy2026")]


@pytest.fixture
def group(fx):
    return fx.groups["northwind"]


@pytest.fixture
def dma(fx, period):
    dma = approved_dma(fx, period, ("E1.1", "S1.1"))
    esrs.set_group_column(fx.users["admin"], period, "other_undertakings")
    return dma


def _section(fx, group, period):
    return services.start_section(fx.users["admin"], group, period, GENERAL)


def _ids():
    return {d["id"] for d in load().datapoints if d["topic"] == GENERAL and d["dr"] in structure.ESRS2_DRS}


def test_every_datapoint_of_the_six_requirements_is_asked_or_derived(db):
    asked = {a.datapoint_id for r in structure.narrative_for(GENERAL).values() for a in r.asks}
    # Step 60: BP-2 (9 datapoints) joins the basis, and GDR-P_05 and _06 (human rights policy) are asked on this page
    assert asked | set(structure.ESRS2_DERIVED) == _ids() | {"ESRS26_GDR-P_05", "ESRS26_GDR-P_06"}
    assert not asked & set(structure.ESRS2_DERIVED)
    assert len(_ids()) == 43
    assert all(where_in_tool(i) == "disclosures" for i in _ids())
    kinds = {a.datapoint_id: a.kind for r in structure.narrative_for(GENERAL).values() for a in r.asks}
    assert {i for i, k in kinds.items() if k == structure.PERCENT} == set(structure.ESRS2_PERCENT)


def test_starts_without_materiality_but_needs_an_approved_dma(fx, group, period):
    with pytest.raises(services.DisclosureError, match="disclosures.error.dma_not_approved"):
        _section(fx, group, period)
    approved_dma(fx, period, ())  # nothing material: ESRS 2 still applies
    assert _section(fx, group, period).topic_code == GENERAL


def test_only_the_group_admin_starts_and_edits(fx, group, period, dma):
    for user in ("reviewer", "auditor", "user_a", "manager_a", "other_admin"):
        with pytest.raises(AccessDenied):
            services.start_section(fx.users[user], group, period, GENERAL)
    section = _section(fx, group, period)
    with pytest.raises(AccessDenied):
        services.save_answer(fx.users["reviewer"], section, "ESRS26_GOV-3_01", text="Text.")


def test_percentage_from_0_to_100(fx, group, period, dma):
    section = _section(fx, group, period)
    admin = fx.users["admin"]
    with pytest.raises(services.DisclosureError, match="disclosures.error.percent"):
        services.save_answer(admin, section, "ESRS26_GOV-1_01", amount=Decimal("100.01"))
    with pytest.raises(services.DisclosureError, match="disclosures.error.negative"):
        services.save_answer(admin, section, "ESRS26_GOV-1_01", amount=Decimal("-1"))
    answer = services.save_answer(admin, section, "ESRS26_GOV-1_01", amount=Decimal("37.50"))
    assert answer.amount == Decimal("37.50") and answer.text == ""


def test_climate_not_material_explanation_only_when_e1_is_not_material(fx, group, period):
    approved_dma(fx, period, ("S1.1",))
    section = _section(fx, group, period)
    open_ids = {label for key, label in services.problems(section) if key == "disclosures.problem.datapoint_open"}
    assert "ESRS26_IRO-2_03" in open_ids


def test_approval_needs_the_required_datapoints_and_stores_the_derived_values(fx, group, period, dma):
    section = _section(fx, group, period)
    admin = fx.users["admin"]
    services.set_switch(admin, section, structure.INCENTIVES, False)  # step 62: no incentive schemes, GOV-2 not asked
    section.refresh_from_db()
    open_ids = {label for key, label in services.problems(section) if key == "disclosures.problem.datapoint_open"}
    required = {a.datapoint_id for r in structure.narrative_for(GENERAL).values() for a in r.asks
                if not a.optional and structure.applies(a, section)}
    assert open_ids == required
    assert "ESRS26_IRO-2_03" not in open_ids  # E1 is material
    assert not any(k.startswith("disclosures.problem.no_") for k, _ in services.problems(section))  # no GDR lists
    with pytest.raises(services.DisclosureError, match="disclosures.error.incomplete"):
        services.approve(admin, section)
    kinds = {a.datapoint_id: a.kind for r in structure.narrative_for(GENERAL).values() for a in r.asks}
    assert "ESRS26_GDR-P_05" in required  # S1 is material: the human rights policy is asked (step 60)
    for datapoint_id in required:
        if datapoint_id in structure.ESRS2_PERCENT:
            services.save_answer(admin, section, datapoint_id, amount=Decimal("40"))
        elif kinds[datapoint_id] == structure.YES_NO:
            services.save_answer(admin, section, datapoint_id, text="yes")
        else:
            services.save_answer(admin, section, datapoint_id, text="Fictional text of the group.")
    approved = services.approve(admin, section)
    derived = {d["datapoint_id"]: d["value"] for d in approved.approval_record["derived"]}
    assert set(derived) == set(structure.ESRS2_DERIVED)
    assert derived["ESRS26_BP-1_04"] == f"Prepared in accordance with ESRS, {period.esrs_version}."
    with pytest.raises(AccessDenied):
        services.save_answer(admin, section, "ESRS26_GOV-3_01", text="Changed.")
    services.reopen(admin, section, "Board changed.")


def test_derived_values_by_hand(fx, group, period, dma):
    admin = fx.users["admin"]
    item = dma.items.get(sub_topic__code="E1.1")
    IRO.objects.create(item=item, description="Emissions from own boilers.", iro_type="impact", actuality="actual",
                       effect="negative", value_chain_location="own_operations", time_horizon="short")
    esrs.set_omitted(admin, period, "ESRS26_S1-14_01", True, "First year (ESRS 1 par. 127).")
    values = {d.datapoint_id: d.value for d in esrs2.derived(period)}
    assert values["ESRS26_BP-1_01"].startswith("Consolidated")
    assert values["ESRS26_IRO-1_06"] == dma.approved_at.date().isoformat()
    assert values["ESRS26_IRO-2_01"] == "E1.1 · Impact (Actual, Negative) · Emissions from own boilers."
    assert values["ESRS26_IRO-2_02"] == "E1"
    assert values["ESRS26_BP-1_05"].startswith("ESRS26_S1-14_01 ")
    assert values["ESRS26_BP-2_02"] == "S1: 1 datapoints left out"  # step 60
    assert values["ESRS26_BP-2_09"].startswith("Yes.")
    reported = values["ESRS26_IRO-2_05"].split(", ")
    assert reported[:8] == list(structure.ESRS2_DRS)
    assert "E1-1" in reported and "S1-5" in reported and "E2-1" not in reported


def test_page_menu_and_access(fx, client_for, group, period, dma):
    _section(fx, group, period)
    overview = reverse("disclosures:overview", args=[group.id, GENERAL])
    narrative = reverse("disclosures:narrative", args=[group.id, GENERAL, period.id, "GOV-1"])
    admin = client_for(fx.users["admin"])
    page = admin.get(f"{overview}?period={period.id}")
    assert page.status_code == 200 and "Filled in by the tool" in page.content.decode()
    assert overview in admin.get(reverse("core:home")).content.decode()
    assert admin.post(narrative, {"ESRS26_GOV-1_01____value": "45,5"}).status_code in (200, 302)
    assert admin.get(reverse("disclosures:items", args=[group.id, GENERAL, period.id, "policies"])).status_code == 404
    for user in ("reviewer", "auditor"):
        assert client_for(fx.users[user]).get(narrative).status_code == 200
    for user in ("user_a", "other_admin"):
        assert client_for(fx.users[user]).get(narrative).status_code in (403, 404)
