"""Pollution, ESRS E2-4 (step 30a, tasks/step-30a-pollution.md). Expected values are calculated by hand in the fixture.
The Annex II list comes from the owner's draft file (11 December 2026)."""

import json
from decimal import Decimal
from pathlib import Path

import pytest
from django.urls import reverse

from access.policy import AccessDenied
from audit.models import AuditAction, AuditLogEntry
from calculations import pollution
from datarequests import grid
from datarequests import services as dr
from datarequests.kinds import keys_of, label, pollutant_part
from datarequests.models import QuestionCatalogue
from disclosures import pollutants as annex
from disclosures import services
from esrs.catalogue import load
from facts import mapping
from facts import services as facts
from tests.test_datarequests import DEADLINE, approved_dma

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "step30a_pollution.json").read_text(encoding="utf-8"))
EXPECTED = FIXTURE["expected"]


@pytest.fixture
def period(fx):
    return fx.periods[("northwind", "fy2026")]


@pytest.fixture
def group(fx):
    return fx.groups["northwind"]


@pytest.fixture
def request_(fx, group, period):
    approved_dma(fx, period, ("E1.1", "E2.1", "E2.2", "E2.5"))
    return dr.start_request(fx.users["admin"], group, period, DEADLINE)


@pytest.fixture
def section(fx, group, period, request_):
    return services.start_section(fx.users["admin"], group, period, "E2")


@pytest.fixture
def listed(fx, section):
    return {p["key"]: services.add_pollutant(fx.users["admin"], section, p["medium"], annex_row=p.get("annex_row"), name=p.get("name", ""))
            for p in FIXTURE["pollutants"]}


@pytest.fixture
def answers(fx, request_, listed):
    users = {"A": fx.users["user_a"], "B": fx.users["user_b"]}
    sites = {s["name"]: dr.add_site(users[s["entity"]], fx.entities[s["entity"]], s["name"], s["site_type"], s["country"])
             for s in FIXTURE["sites"]}
    rq1 = request_.requested_questions.get(question__key="E2_1")
    rq2 = request_.requested_questions.get(question__key="E2_2")
    for a in FIXTURE["answers"]:
        dr.save_answer(users[a["entity"]], fx.entities[a["entity"]], rq1, site=sites[a["site"]],
                       kind=pollutant_part(listed[a["pollutant"]].id), value=a["value"])
    for a in FIXTURE["microplastics"]:
        dr.save_answer(users[a["entity"]], fx.entities[a["entity"]], rq2, kind=a["kind"], value=a["value"])
    return request_


def _by_key(t_, listed):
    names = {p.id: k for k, p in listed.items()}
    out = {names[r.pollutant.id]: r.kg for r in t_.rows}
    out.update(t_.microplastics)
    return out


def _expected(key):
    return {k: (None if v is None else Decimal(v)) for k, v in EXPECTED[key].items()}


# Reference -----------------------------------------------------------------------------------------------------------

def test_annex_ii_is_loaded_unchanged_with_its_draft_status(db):
    ref = annex.load()
    assert len(ref.rows) == 94 and not ref.verified and ref.data["status"] == "draft_unverified"
    assert ref.rows[7]["name"] == "Non-methane volatile organic compounds (NMVOC)" and ref.rows[7]["media"] == ["air"]
    assert ref.rows[12]["media"] == ["water", "soil"]  # the 'Land' column of Annex II is soil in ESRS E2


def test_svhc_hazard_classes_file_is_in_reference(db):
    data = json.loads((Path(annex.FILE).parent / "e2-svhc-hazard-classes.json").read_text(encoding="utf-8"))
    assert [c["id"] for c in data["hazard_classes"]] == [f"SVHC0{n}" for n in range(1, 10)] and data["status"] == "draft_unverified"


# Catalogue and list --------------------------------------------------------------------------------------------------

def test_catalogue_v10_adds_the_pollution_questions(db):
    v9, v10 = (QuestionCatalogue.objects.get(version=v) for v in ("v9", "v10"))
    assert list(v10.questions.values_list("key", flat=True)) == list(v9.questions.values_list("key", flat=True)) + ["E2_1", "E2_2"]
    q1, q2 = v10.questions.get(key="E2_1"), v10.questions.get(key="E2_2")
    assert (q1.level, q1.unit, q1.sub_topic_codes, q1.kinds) == ("site", "kg", ["E2.1", "E2.2", "E2.3"], [])
    assert (q2.level, q2.unit, q2.sub_topic_codes, [k["key"] for k in q2.kinds]) == ("entity", "kg", ["E2.5"], pollution.MICRO_KINDS)


def test_the_group_admin_lists_pollutants_with_audit(fx, section, listed):
    assert listed["nmvoc"].cas == "" and listed["fume"].annex_row is None
    entries = AuditLogEntry.objects.filter(object_type="disclosures.Pollutant", action=AuditAction.CREATE)
    assert entries.count() == 4


@pytest.mark.parametrize("role", ["reviewer", "auditor", "manager_a", "user_a"])
def test_only_the_group_admin_lists_pollutants(fx, section, role):
    with pytest.raises(AccessDenied):
        services.add_pollutant(fx.users[role], section, "air", annex_row=7)


@pytest.mark.parametrize("medium, row, name, error", [
    ("soil", 13, "", "pollutant_medium_not_material"),  # E2.3 is not material in this fixture
    ("air", 12, "", "pollutant_not_in_annex"),  # total nitrogen has no air column
    ("air", 999, "", "pollutant_not_in_annex"),
    ("air", None, " ", "pollutant_name"),
])
def test_wrong_pollutants_are_refused(fx, section, medium, row, name, error):
    with pytest.raises(services.DisclosureError, match=error):
        services.add_pollutant(fx.users["admin"], section, medium, annex_row=row, name=name)


def test_a_pollutant_is_listed_once_per_medium(fx, section, listed):
    with pytest.raises(services.DisclosureError, match="pollutant_exists"):
        services.add_pollutant(fx.users["admin"], section, "air", name="welding FUME")


def test_a_used_pollutant_cannot_be_removed(fx, section, listed, answers):
    with pytest.raises(services.DisclosureError, match="pollutant_in_use"):
        services.delete_pollutant(fx.users["admin"], section, listed["nmvoc"])
    extra = services.add_pollutant(fx.users["admin"], section, "air", annex_row=1)
    services.delete_pollutant(fx.users["admin"], section, extra)
    assert AuditLogEntry.objects.filter(object_type="disclosures.Pollutant", action=AuditAction.DELETE).count() == 1


def test_e2_needs_pollutants_for_each_material_medium(fx, section):
    labels = [label for k, label in services.problems(section) if k == "disclosures.problem.no_pollutants"]
    assert labels == ["disclosures.pollutants.medium.air", "disclosures.pollutants.medium.water"]
    services.add_pollutant(fx.users["admin"], section, "air", annex_row=7)
    labels = [label for k, label in services.problems(section) if k == "disclosures.problem.no_pollutants"]
    assert labels == ["disclosures.pollutants.medium.water"]


# Entity input --------------------------------------------------------------------------------------------------------

def test_the_question_waits_until_the_group_lists_pollutants(fx, request_, section):
    dr.add_site(fx.users["user_a"], fx.entities["A"], "Plant A1", "production", "NL")
    _, sec = grid.build(request_, fx.entities["A"], "E2")
    assert [s.question.key for s in sec.waiting] == ["E2_1"]


def test_one_row_per_site_and_pollutant(fx, request_, listed):
    dr.add_site(fx.users["user_a"], fx.entities["A"], "Plant A1", "production", "NL")
    dr.add_site(fx.users["user_a"], fx.entities["A"], "Office A2", "office", "NL")
    _, sec = grid.build(request_, fx.entities["A"], "E2")
    rows = [r for r in sec.rows if r.question.key == "E2_1"]
    assert len(rows) == 8 and len(keys_of(rows[0].question, request_)) == 4
    assert label(pollutant_part(listed["fume"].id)) == "Welding fume (Air)"


def test_an_amount_needs_a_listed_pollutant(fx, request_, listed):
    site = dr.add_site(fx.users["user_a"], fx.entities["A"], "Plant A1", "production", "NL")
    rq = request_.requested_questions.get(question__key="E2_1")
    for kind in ("", "pl999999"):
        with pytest.raises(dr.DataRequestError, match="kind_required"):
            dr.save_answer(fx.users["user_a"], fx.entities["A"], rq, site=site, kind=kind, value="1")


# Calculation and facts -----------------------------------------------------------------------------------------------

def test_totals_match_the_hand_calculation(fx, period, listed, answers):
    rows = pollution.values(answers, [fx.entities["A"], fx.entities["B"]])
    plist = services.pollutants(period)
    assert _by_key(pollution.totals(plist, rows), listed) == _expected("group")
    for key in ("A", "B"):
        assert _by_key(pollution.totals(plist, [r for r in rows if r[0] == fx.entities[key].id]), listed) == _expected(key)


def test_datapoints_are_in_the_catalogue(db):
    catalogue = load()
    for d in list(mapping.POLLUTANT_MEDIUM_DATAPOINT.values()) + ["ESRS26_E2-4_04", "ESRS26_E2-4_05"]:
        assert catalogue.datapoint(d)["data_type"] == "mass"


def test_facts_carry_the_medium_and_the_pollutant(fx, group, period, listed, answers):
    rows = facts.facts(fx.users["admin"], group, period)
    air = [f for f in rows if f.datapoint == "ESRS26_E2-4_01"]
    water = [f for f in rows if f.datapoint == "ESRS26_E2-4_02"]
    assert len(air) == 8 and len(water) == 3 and {f.unit for f in air} == {"kg"}
    assert sum(f.amount for f in air if f.ud["ud2"] == "Nitrogen oxides (NOx/NO2)") == Decimal(EXPECTED["group"]["nox"])
    assert sum(f.amount for f in water) == Decimal(EXPECTED["group"]["nitrogen"])
    assert sum(f.amount for f in rows if f.datapoint == "ESRS26_E2-4_05") == Decimal(EXPECTED["group"]["microplastics_released"])
    assert all(f.site != "None" for f in air)


def test_entity_facts_have_only_their_own_pollution(fx, group, period, answers):
    rows = facts.facts(fx.users["user_b"], group, period, entity=fx.entities["B"])
    assert rows and {f.entity for f in rows} == {fx.entities["B"].name}


# Screens and access --------------------------------------------------------------------------------------------------

def test_pages_show_totals_and_the_draft_status(fx, client_for, group, period, answers):
    admin = client_for(fx.users["admin"])
    page = admin.get(reverse("calculations:pollution_group", args=[group.id])).content.decode()
    assert "Pollution metrics (E2-4 and E2-5)" in page and "452,5" in page and "Welding fume" in page and "is a draft" in page
    lst = admin.get(reverse("disclosures:pollutants", args=[group.id, "E2", period.id])).content.decode()
    assert "Annex II, row 7" in lst and "is a draft" in lst and "Not material in the double materiality assessment" in lst


def test_pollutant_page_posts(fx, client_for, group, period, section):
    admin = client_for(fx.users["admin"])
    url = reverse("disclosures:pollutants", args=[group.id, "E2", period.id])
    assert admin.post(url, {"medium": "air", "annex_row": "8"}).status_code == 302
    assert admin.post(url, {"medium": "water", "name": "Oil in water"}).status_code == 302
    assert [(p.medium, p.name) for p in services.pollutants(period)] == [("air", "Nitrogen oxides (NOx/NO2)"), ("water", "Oil in water")]


def test_entity_users_see_only_their_own_pollution(fx, client_for, group, period, answers):
    client = client_for(fx.users["user_a"])
    assert client.get(reverse("calculations:pollution_entity", args=[fx.entities["A"].id])).status_code == 200
    assert client.get(reverse("calculations:pollution_entity", args=[fx.entities["B"].id])).status_code == 403
    assert client.get(reverse("calculations:pollution_group", args=[group.id])).status_code == 403
    assert client.get(reverse("disclosures:pollutants", args=[group.id, "E2", period.id])).status_code == 403


def test_other_tenant_cannot_see_pollution(fx, client_for, group, period, answers):
    client = client_for(fx.users["other_admin"])
    assert client.get(reverse("calculations:pollution_group", args=[group.id])).status_code in (403, 404)
    assert client.get(reverse("disclosures:pollutants", args=[group.id, "E2", period.id])).status_code in (403, 404)


def test_pollutant_page_is_only_for_e2(fx, client_for, group, period, section):
    assert client_for(fx.users["admin"]).get(reverse("disclosures:pollutants", args=[group.id, "E1", period.id])).status_code == 404
