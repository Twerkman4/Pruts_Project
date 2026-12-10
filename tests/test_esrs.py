"""ESRS datapoint catalogue and phase-in choices (SPEC 5.6, tasks/step-12-datapoints-phase-in.md)."""

import hashlib
import json
from pathlib import Path

import pytest
from django.conf import settings
from django.urls import reverse

from access.policy import AccessDenied
from audit.models import AuditLogEntry
from disclosures import services as disclosure_services
from esrs import catalogue, services
from esrs.models import PhaseInChoice
from tests.test_disclosures import _complete, dma, group, period, section  # noqa: F401 (shared scenario fixtures)

E1_14 = "ESRS26_E1-2_04"  # a datapoint the E1 disclosures ask, with a phase-in (checked below)
REF = Path(settings.REPO_DIR) / "reference"


def _with_phase_in(topic):
    return next(d for d in catalogue.load().datapoints if d["topic"] == topic and d["phase_in"])


# Catalogue --------------------------------------------------------------------------------------------------------

def test_catalogue_has_every_topic_and_matches_the_official_files(db):
    data = catalogue.load().data
    assert [t["code"] for t in data["topics"]] == ["ESRS2", "E1", "E2", "E3", "E4", "E5", "S1", "S2", "S3", "S4", "G1"]
    counts = {t["code"]: sum(1 for d in data["datapoints"] if d["topic"] == t["code"]) for t in data["topics"]}
    assert counts == {"ESRS2": 94, "E1": 87, "E2": 20, "E3": 11, "E4": 12, "E5": 18, "S1": 52, "S2": 15, "S3": 15, "S4": 12, "G1": 23}
    old = json.loads((REF / "esrs-e1-gdr-2026-1563.json").read_text(encoding="utf-8"))
    assert data["source_file"]["sha256"] == old["source_file"]["sha256"]
    assert data["datapoint_list"]["sha256"] == old["datapoint_list"]["sha256"]


def test_every_datapoint_has_official_paragraph_text(db):
    cat = catalogue.load()
    for d in cat.datapoints:
        assert cat.paragraph(d["paragraph_key"])["text"], d["id"]
    for t in cat.topics:
        assert all(dr["title"] for dr in t["disclosure_requirements"]), t["code"]


def test_paragraph_text_equals_the_hand_checked_e1_file(db):
    """The automatic extraction gives the same text as the hand-checked E1 reference of step 08."""
    old = json.loads((REF / "esrs-e1-gdr-2026-1563.json").read_text(encoding="utf-8"))["paragraphs"]
    new = catalogue.load().data["paragraphs"]
    for key, value in old.items():
        assert new[key]["text"] == value["text"], key


def test_e1_coverage_counts(db):
    e1 = services.overview(None, "E1")[0]
    # E1-1 to E1-6: 36 of 44 (8 target values by scope and intensity not yet); E1-7 and E1-8: 7 calculated
    assert e1["total"] == 87 and e1["in_tool"] == 43
    assert {dr["code"] for dr in e1["drs"] if not any(r["where"] for r in dr["rows"])} == {"E1-9", "E1-10", "E1-11"}


# Phase-in choices ----------------------------------------------------------------------------------------------------

def test_admin_leaves_out_a_datapoint_with_reason_and_log(fx, period):
    dp = _with_phase_in("E2")
    choice = services.set_omitted(fx.users["admin"], period, dp["id"], True, "Phase-in: first year of reporting.")
    assert services.omitted_ids(period) == {dp["id"]}
    entry = AuditLogEntry.objects.filter(object_type="esrs.PhaseInChoice").latest("id")
    assert entry.old_value == {"omitted": False, "reason": ""} and entry.new_value["omitted"] is True
    services.set_omitted(fx.users["admin"], period, dp["id"], False)
    choice.refresh_from_db()
    assert not choice.omitted and services.omitted_ids(period) == set()
    assert PhaseInChoice.objects.count() == 1  # never deleted


def test_reason_is_required_and_only_phase_in_datapoints(fx, period):
    with pytest.raises(services.PhaseInError, match="reason_required"):
        services.set_omitted(fx.users["admin"], period, _with_phase_in("S1")["id"], True, " ")
    without = next(d for d in catalogue.load().datapoints if not d["phase_in"])
    with pytest.raises(services.PhaseInError, match="no_phase_in"):
        services.set_omitted(fx.users["admin"], period, without["id"], True, "No.")
    with pytest.raises(services.PhaseInError, match="unknown"):
        services.set_omitted(fx.users["admin"], period, "ESRS26_XX_99", True, "No.")


@pytest.mark.parametrize("role", ["reviewer", "auditor", "manager_a", "user_a", "other_admin"])
def test_only_the_group_admin_leaves_out(fx, period, role):
    with pytest.raises(AccessDenied):
        services.set_omitted(fx.users[role], period, _with_phase_in("G1")["id"], True, "Not now.")


def test_left_out_datapoint_is_not_needed_for_approval(fx, section, dma):
    _complete(fx, section, dma)
    admin = fx.users["admin"]
    disclosure_services.set_switch(admin, section, "uses_scenario_analysis", True)
    assert catalogue.load().datapoint(E1_14)["phase_in"]
    open_ = {label for _, label in disclosure_services.problems(section)}
    assert E1_14 in open_
    services.set_omitted(admin, section.period, E1_14, True, "Phase-in for scenario analysis.")
    assert E1_14 not in {label for _, label in disclosure_services.problems(section)}


def test_cannot_change_after_the_topic_is_approved(fx, section, dma):
    _complete(fx, section, dma)
    disclosure_services.approve(fx.users["admin"], section)
    with pytest.raises(services.PhaseInError, match="topic_approved"):
        services.set_omitted(fx.users["admin"], section.period, E1_14, True, "Too late.")
    assert disclosure_services.content(section)["omitted_by_phase_in"] == []


# Screens -------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("role", ["admin", "reviewer", "auditor"])
def test_group_roles_see_the_overview(fx, client_for, period, role):
    client = client_for(fx.users[role])
    group = fx.groups["northwind"]
    page = client.get(reverse("esrs:overview", args=[group.id])).content.decode()
    assert "ESRS E2 Pollution" in page and "ESRS G1 Business conduct" in page
    page = client.get(reverse("esrs:topic", args=[group.id, "E1"])).content.decode()
    assert "E1-11" in page and "Not yet in the tool" in page and "Calculated" in page
    assert ("Leave out" in page) == (role == "admin")


@pytest.mark.parametrize("role", ["user_a", "manager_a", "other_admin"])
def test_entity_users_and_other_tenants_get_403(fx, client_for, period, role):
    client = client_for(fx.users[role])
    group = fx.groups["northwind"]
    assert client.get(reverse("esrs:overview", args=[group.id])).status_code == 403
    assert client.post(reverse("esrs:phase_in", args=[group.id]), {"datapoint_id": _with_phase_in("E1")["id"], "omitted": "1", "reason": "x"}).status_code == 403
    assert not PhaseInChoice.objects.exists()


@pytest.mark.parametrize("role", ["reviewer", "auditor"])
def test_readers_cannot_post(fx, client_for, period, role):
    response = client_for(fx.users[role]).post(reverse("esrs:phase_in", args=[fx.groups["northwind"].id]),
                                               {"datapoint_id": _with_phase_in("E1")["id"], "omitted": "1", "reason": "x"})
    assert response.status_code == 403 and not PhaseInChoice.objects.exists()


def test_admin_switch_over_http(fx, client_for, period):
    dp = _with_phase_in("S1")
    client = client_for(fx.users["admin"])
    response = client.post(reverse("esrs:phase_in", args=[fx.groups["northwind"].id]), {"datapoint_id": dp["id"], "omitted": "1", "reason": "Phase-in."})
    assert response.status_code == 302 and response.url.endswith(f"/topic/S1/#{dp['id']}")
    page = client.get(reverse("esrs:topic", args=[fx.groups["northwind"].id, "S1"])).content.decode()
    assert "Left out (phase-in)" in page and "Report again" in page


def test_unknown_topic_is_not_found(fx, client_for, period):
    assert client_for(fx.users["admin"]).get(reverse("esrs:topic", args=[fx.groups["northwind"].id, "X9"])).status_code == 404
