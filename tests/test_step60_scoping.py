"""Scoping status, phase-in until a financial year, BP-2 and GDR-P (SPEC 5.6 and 5.12, tasks/step-60-scoping-and-phase-in.md)."""

from types import SimpleNamespace

import pytest
from django.urls import reverse

from audit.models import AuditLogEntry
from datarequests.conditions import condition_met
from disclosures import services as disclosure_services
from disclosures import structure
from disclosures.esrs2 import derived
from disclosures.forms import PolicyForm
from esrs import catalogue, phase_in, scoping, services
from tests.test_disclosures import _dma, dma, group, period, section  # noqa: F401 (shared scenario fixtures)
from tests.test_esrs import _all_material

DISABILITY = "ESRS26_S1-11_01"  # other undertakings: "first FY of reporting"; fed by the entity question S1_9


def _column(fx, period, category="other_undertakings", first_year=None):
    _all_material(fx, period)
    services.set_group_column(fx.users["admin"], period, category, "" if first_year is None else str(first_year))


# Phase-in until a financial year (pure code) --------------------------------------------------------------------------

@pytest.mark.parametrize("text, first, last, partial, needs", [
    ("prior to FY 2027", None, 2026, False, False),
    ("first FY of reporting", 2027, 2027, False, False),
    ("first two FY of reporting", 2027, 2028, False, False),
    ("first four FY of reporting", 2027, 2030, False, False),
    ("first two FY of reporting", None, None, False, True),
    ("For non-employees: first FY of reporting", 2027, 2027, True, False),
    ("Qualitative info: first two FY of reporting / Quantitative info: first four FY of reporting", 2027, None, False, False),
    ("Some other text", 2027, None, False, False),
])
def test_until_reads_only_the_known_patterns(text, first, last, partial, needs):
    found = phase_in.until(text, first)
    assert (found.last_year, found.partial, found.needs_first_year) == (last, partial, needs)


# Coverage: the overview knows what the rest of the tool holds ---------------------------------------------------------

def test_datapoints_from_entity_grids_are_no_longer_missing(db):
    """Before step 60 the overview showed E2-4, E2-5, E3-4, E5-4 and E5-5 as 'not yet in the tool'."""
    for datapoint_id in ("ESRS26_E2-4_01", "ESRS26_E2-5_10", "ESRS26_E3-4_01", "ESRS26_E5-4_03", "ESRS26_E5-5_10"):
        assert catalogue.where_in_tool(datapoint_id) == "calc", datapoint_id
    missing = {d["id"] for d in catalogue.load().datapoints if not catalogue.where_in_tool(d["id"])}
    # Left: SBM-1 to SBM-3 (out of scope, SPEC 9) and the GDR-M metrics of the group's own entity-specific metrics
    assert {d.split("_")[1] for d in missing} == {"SBM-1", "SBM-2", "SBM-3", "GDR-M"}


def test_scoping_status_per_datapoint(db):
    dp = catalogue.load().datapoint
    assert scoping.status(dp("ESRS26_E1-7_01"), False) == scoping.ENTITY
    assert scoping.status(dp("ESRS26_E3-4_03"), False) == scoping.ENTITY
    assert scoping.status(dp("ESRS26_E5-4_01"), False) == scoping.GROUP  # the group's list of key materials
    assert scoping.status(dp("ESRS26_E1-1_01"), False) == scoping.GROUP
    assert scoping.status(dp("ESRS26_SBM-1_01"), False) == scoping.OUT_OF_SCOPE
    assert scoping.status(dp("ESRS26_GDR-M_01"), False) == scoping.NONE
    assert scoping.status(dp(DISABILITY), True) == scoping.EXCLUDED


def test_overview_counts_add_up(db):
    for topic in services.overview(None):
        assert sum(topic[f"scope_{key}"] for key in scoping.STATUSES) == topic["total"], topic["code"]
    e3 = services.overview(None, "E3")[0]
    assert e3["scope_none"] == 0 and e3["scope_entity"] == 6


# First reporting year and an ended phase-in -----------------------------------------------------------------------------

def test_first_year_is_stored_with_the_column_and_logged(fx, period):
    _column(fx, period, first_year=2026)
    assert services.first_reporting_year(period) == 2026
    entry = AuditLogEntry.objects.filter(object_type="esrs.PhaseInColumn").latest("id")
    assert entry.new_value == {"category": "other_undertakings", "first_reporting_year": 2026}
    with pytest.raises(services.PhaseInError, match="first_year"):
        services.set_group_column(fx.users["admin"], period, "other_undertakings", "twenty")
    with pytest.raises(services.PhaseInError, match="first_year_after_period"):
        services.set_group_column(fx.users["admin"], period, "other_undertakings", str(phase_in.period_year(period) + 1))


def test_ended_phase_in_cannot_be_used_and_blocks_an_old_choice(fx, period):
    year = phase_in.period_year(period)
    _column(fx, period, first_year=year)  # first FY of reporting = this period: the phase-in applies
    services.set_omitted(fx.users["admin"], period, DISABILITY, True, "First year of reporting.")
    assert services.mismatched_omissions(period) == []
    services.set_group_column(fx.users["admin"], period, "other_undertakings", str(year - 1))  # now it ended last year
    assert services.mismatched_omissions(period) == [DISABILITY]
    services.set_omitted(fx.users["admin"], period, DISABILITY, False)
    with pytest.raises(services.PhaseInError, match="expired"):
        services.set_omitted(fx.users["admin"], period, DISABILITY, True, "Too late.")


def test_without_a_first_year_nothing_changes(fx, period):
    _column(fx, period)
    services.set_omitted(fx.users["admin"], period, DISABILITY, True, "First year of reporting.")
    assert services.mismatched_omissions(period) == []
    row = next(r for dr in services.overview(period, "S1")[0]["drs"] for r in dr["rows"] if r["dp"]["id"] == DISABILITY)
    assert row["until"].needs_first_year and not row["expired"]


# Excluded at group level: entities are not asked ------------------------------------------------------------------------

def test_excluded_datapoint_switches_the_entity_question_off(fx, period):
    _column(fx, period, first_year=phase_in.period_year(period))
    request = SimpleNamespace(period_id=period.id, period=period)
    question = SimpleNamespace(key="S1_9")
    assert scoping.question_datapoints()["S1_9"] == {DISABILITY}
    assert condition_met(question, request)
    services.set_omitted(fx.users["admin"], period, DISABILITY, True, "First year of reporting.")
    assert not condition_met(question, request)
    assert condition_met(SimpleNamespace(key="S1_1"), request)  # other questions stay
    services.set_omitted(fx.users["admin"], period, DISABILITY, False)
    assert condition_met(question, request)


# BP-2 and GDR-P on the ESRS 2 page --------------------------------------------------------------------------------------

def test_bp2_is_asked_only_after_a_phase_in_is_used(fx, period):
    _column(fx, period, first_year=phase_in.period_year(period))
    esrs2 = disclosure_services.start_section(fx.users["admin"], period.group, period, topic=structure.GENERAL)
    bp2 = structure.ESRS2_NARRATIVE["BP-2"].asks
    assert {a.datapoint_id for a in bp2} == {f"ESRS26_BP-2_0{n}" for n in (1, 3, 4, 5, 6, 7, 8)}
    assert not any(structure.applies(a, esrs2) for a in bp2)
    values = {d.datapoint_id: d.value for d in derived(period)}
    assert values["ESRS26_BP-2_09"].startswith("No.")
    services.set_omitted(fx.users["admin"], period, DISABILITY, True, "First year of reporting.")
    assert all(structure.applies(a, esrs2) for a in bp2)
    values = {d.datapoint_id: d.value for d in derived(period)}
    assert values["ESRS26_BP-2_02"] == "S1: 1 datapoints left out" and values["ESRS26_BP-2_09"].startswith("Yes.")
    assert all(a.optional for a in bp2)  # conditional in the catalogue: the group answers when it applies


def test_human_rights_policy_is_needed_when_a_social_topic_is_material(fx, group, period):
    _dma(fx, group, period, material=("E1.1", "S1.1"))
    esrs2 = disclosure_services.start_section(fx.users["admin"], group, period, topic=structure.GENERAL)
    asks = {a.datapoint_id: a for a in structure.ESRS2_NARRATIVE["GDR-P"].asks}
    assert structure.applies(asks["ESRS26_GDR-P_05"], esrs2)
    assert "ESRS26_GDR-P_05" in {label for _, label in disclosure_services.problems(esrs2)}
    assert "ESRS26_GDR-P_06" not in {label for _, label in disclosure_services.problems(esrs2)}  # optional


def test_human_rights_policy_is_not_asked_without_social_topics(fx, group, period, dma):
    esrs2 = disclosure_services.start_section(fx.users["admin"], group, period, topic=structure.GENERAL)
    assert not structure.applies(structure.ESRS2_NARRATIVE["GDR-P"].asks[0], esrs2)


def test_stakeholder_interests_only_on_social_policies(fx, group, period):
    _dma(fx, group, period, material=("E1.1", "S1.1"))
    admin = fx.users["admin"]
    e1 = disclosure_services.start_section(admin, group, period)
    s1 = disclosure_services.start_section(admin, group, period, topic="S1")
    assert "stakeholder_interests" not in PolicyForm(section=e1, status=disclosure_services.topic_status(period, "E1")).fields
    form = PolicyForm(section=s1, status=disclosure_services.topic_status(period, "S1"))
    assert "stakeholder_interests" in form.fields and "[ESRS26_GDR-P_04]" in form.fields["stakeholder_interests"].help_text


# Screens -----------------------------------------------------------------------------------------------------------------

def test_topic_page_shows_scoping_and_the_last_year(fx, client_for, period):
    _column(fx, period, first_year=phase_in.period_year(period))
    page = client_for(fx.users["admin"]).get(reverse("esrs:topic", args=[period.group.id, "S1"])).content.decode()
    assert "In scope (entity level)" in page and "Reported at group level only" in page
    assert f"Phase-in until FY {phase_in.period_year(period)}" in page
    overview = client_for(fx.users["admin"]).get(reverse("esrs:overview", args=[period.group.id])).content.decode()
    assert "First reporting year" in overview and "Entity level" in overview


def test_column_form_saves_the_year_over_http(fx, client_for, period):
    _all_material(fx, period)
    response = client_for(fx.users["admin"]).post(reverse("esrs:phase_in_column", args=[period.group.id]),
                                                  {"category": "other_undertakings", "first_year": "2026"})
    assert response.status_code == 302 and services.first_reporting_year(period) == 2026


@pytest.mark.parametrize("role", ["reviewer", "auditor", "manager_a", "user_a", "other_admin"])
def test_only_the_group_admin_sets_the_first_year(fx, client_for, period, role):
    _all_material(fx, period)
    response = client_for(fx.users[role]).post(reverse("esrs:phase_in_column", args=[period.group.id]),
                                               {"category": "other_undertakings", "first_year": "2026"})
    assert response.status_code in (403, 404) and services.first_reporting_year(period) is None
