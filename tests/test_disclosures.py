"""E1 reporting by the group (SPEC 5.5, tasks/step-08-e1-disclosures.md)."""

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from django.urls import reverse

from access.policy import AccessDenied, Action, decide
from audit.models import AuditAction, AuditLogEntry
from calculations.models import CalculationRun
from core.texts import t
from datarequests import services as dr
from disclosures import reference, services, structure
from disclosures.forms import ActionForm, NarrativeForm, NoItemsForm, PhaseInForm, PolicyForm, SwitchForm, TargetForm, TargetValueForm
from disclosures.models import Action as ClimateAction
from disclosures.models import NarrativeAnswer, Policy, Target, TargetValue
from materiality import services as dma_services
from materiality.models import IRO
from review.models import PeriodApproval

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "step08_e1.json").read_text(encoding="utf-8"))
ROLES = ["admin", "reviewer", "auditor", "manager_a", "user_a", "manager_b", "user_b", "dual", "other_admin"]
VERSION = "Delegated Regulation (EU) 2026/1563"


@pytest.fixture
def period(fx):
    return fx.periods[("northwind", "fy2026")]


@pytest.fixture
def group(fx):
    return fx.groups["northwind"]


def _dma(fx, group, period, material=("E1.1", "E1.2")):
    admin = fx.users["admin"]
    dma = dma_services.start_assessment(admin, group, period)
    for item in dma.items.select_related("sub_topic"):
        score = 4 if item.code in material else 1
        dma_services.assess_item(admin, item, score, 1, "Workshop, 12 Nov 2026.")
    e11 = dma.items.get(sub_topic__code="E1.1")
    s11 = dma.items.get(sub_topic__code="S1.1")
    iros = {
        "risk": dma_services.add_iro(admin, e11, description="Carbon price raises energy cost", iro_type="risk", value_chain_location="own_operations", time_horizon="medium"),
        "impact": dma_services.add_iro(admin, e11, description="GHG emissions from our plants", iro_type="impact", actuality="actual", effect="negative", value_chain_location="own_operations", time_horizon="short"),
        "other_topic": dma_services.add_iro(admin, s11, description="Working conditions", iro_type="risk", value_chain_location="own_operations", time_horizon="short"),
    }
    dma_services.approve(admin, dma)
    return dma, iros


@pytest.fixture
def dma(fx, group, period):
    return _dma(fx, group, period)


@pytest.fixture
def section(fx, group, period, dma):
    return services.start_section(fx.users["admin"], group, period)


def _policy(fx, section, dma, **extra):
    fields = {"name": "Climate policy", "key_contents": "Reduce GHG emissions of our plants.", "scope": "Own operations, all countries.", "third_party_standards": ""}
    fields.update(extra)
    return services.save_item(fx.users["admin"], section, Policy, fields, {"iros": [dma[1]["impact"]], "sub_topics": []})


def _action_fields(**extra):
    fields = {
        "name": "Heat pumps", "kind": "mitigation", "description": "Replace gas boilers.", "timeframe": "2027 to 2029", "scope": "Plant A1.",
        "expected_outcomes": "Less natural gas.", "decarbonisation_lever": "Electrification", "achieved_reduction_tco2e": None,
        "expected_reduction_tco2e": Decimal("40.000"), "resources_type": "", "preconditions": "", "resources_amount_eur": None,
        "resources_line_item": "", "future_resources_min_eur": None, "future_resources_max_eur": None,
    }
    fields.update(extra)
    return fields


def _target_fields(**extra):
    fields = {
        "name": "Scope 1 and 2", "relation_to_policies": "Supports the climate policy.", "is_ghg_target": True, "metric_kind": "absolute",
        "unit": "", "intensity_denominator": "", "scope_description": "Own operations.", "milestones_description": "", "methodology": "GHG Protocol.",
        "required_by_law": False, "scenarios": "", "science_based": True, "covers_scope1": True, "covers_scope2": True, "covers_scope3": False,
        "scope2_method": "market_based", "share_scope1": Decimal("55"), "share_scope2": Decimal("45"), "share_scope3": None,
        "diverges_from_inventory": False, "coverage_scope1": None, "coverage_scope2": None, "coverage_scope3": None, "gases_covered": "",
        "statement_1_5": "Not validated yet.", "framework_and_pathway": "Own absolute contraction.", "future_developments": "Sales growth of 2% per year.",
    }
    fields.update(extra)
    return fields


def _approval(fx, group, period, totals):
    request = dr.start_request(fx.users["admin"], group, period, date(2027, 3, 31))
    run = CalculationRun.objects.create(group=group, period=period, data_request=request, libraries=[], started_by=fx.users["admin"])
    return PeriodApproval.objects.create(period=period, run=run, totals={"group": totals, "entities": {}}, approved_by=fx.users["admin"])


def _complete(fx, section, dma):
    admin = fx.users["admin"]
    services.set_switch(admin, section, "has_transition_plan", False)
    services.set_switch(admin, section, "uses_scenario_analysis", False)
    for ask_id in ["ESRS26_E1-1_06", "ESRS26_E1-2_02", "ESRS26_E1-2_03", "ESRS26_E1-3_01", "ESRS26_E1-3_02"]:
        services.save_answer(admin, section, ask_id, text="Answer in plain words.")
    for part in ["short", "medium", "long"]:
        services.save_answer(admin, section, "ESRS26_E1-3_03", part, text="We can adapt.")
    services.classify_risk(admin, section, dma[1]["risk"], "transition")
    _policy(fx, section, dma)
    services.set_no_items_reason(admin, section, "actions", "No key actions yet; planned for 2028.")
    target = services.save_item(admin, section, Target, _target_fields(), {})
    services.add_target_value(admin, target, "target", 2030, Decimal("150"), "Board decision")
    from esrs import catalogue as esrs_catalogue
    from esrs import services as esrs_services

    for d in esrs_services.group_asked("E1"):  # E1-8 to E1-11 on the page "Other E1 disclosures"
        for part in esrs_catalogue.ask_of(d)[2]:
            esrs_services.save_group_answer(admin, section.period, d["id"], part, not_applicable=True, reason="Not material for us.")
    return target


# Reference file ----------------------------------------------------------------------------------

def test_reference_comes_from_the_official_file(db):
    ref = reference.load(VERSION)
    assert ref.data["source_url"] == "http://data.europa.eu/eli/reg_del/2026/1563/oj"
    assert len(ref.sha256) == 64 and len(ref.data["source_file"]["sha256"]) == 64
    assert ref.title("E1-1") == "Transition plan for climate change mitigation"
    assert ref.title("E1-6") == "Targets related to climate change"
    counts = {}
    for d in ref.data["datapoints"]:
        counts[d["dr"]] = counts.get(d["dr"], 0) + 1
        assert d["paragraph_key"] in ref.data["paragraphs"]
    assert counts == {"E1-1": 7, "E1-2": 10, "E1-3": 3, "E1-4": 1, "E1-5": 4, "E1-6": 19, "GDR": 1, "GDR-P": 4, "GDR-A": 8, "GDR-T": 11}
    assert ref.paragraph("E1.12")["text"].startswith("The information about the transition plan for climate change mitigation")
    assert "ELI" not in json.dumps(ref.data["paragraphs"])


def test_every_datapoint_the_tool_asks_is_in_the_reference(db):
    ref = reference.load(VERSION)
    for datapoint_id in structure.all_referenced_ids():
        assert ref.datapoint(datapoint_id)["id"] == datapoint_id  # E1 file, else the official catalogue (E2 to E5)


def test_unknown_esrs_version_has_no_reference(db):
    with pytest.raises(reference.NoReference):
        reference.load("Delegated Regulation (EU) 2023/2772")


# Rights ------------------------------------------------------------------------------------------

DRAFT = {
    Action.VIEW_DISCLOSURE: {"admin", "reviewer", "auditor"},
    Action.EDIT_DISCLOSURE: {"admin"},
    Action.APPROVE_DISCLOSURE: {"admin"},
    Action.REOPEN_DISCLOSURE: set(),
}
APPROVED = {
    Action.VIEW_DISCLOSURE: {"admin", "reviewer", "auditor"},
    Action.EDIT_DISCLOSURE: set(),
    Action.APPROVE_DISCLOSURE: set(),
    Action.REOPEN_DISCLOSURE: {"admin"},
}


@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("action", list(DRAFT))
def test_rights_draft(fx, group, period, section, role, action):
    assert bool(decide(fx.users[role], action, group, period)) == (role in DRAFT[action])


@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("action", list(APPROVED))
def test_rights_approved(fx, group, period, section, dma, role, action):
    _complete(fx, section, dma)
    services.approve(fx.users["admin"], section)
    assert bool(decide(fx.users[role], action, group, period)) == (role in APPROVED[action])


def _urls(group, period, section, objs):
    g, p = group.id, period.id
    return {
        "get": [
            reverse("disclosures:overview", args=[g]),
            reverse("disclosures:narrative", args=[g, p, "E1-1"]),
            reverse("disclosures:items", args=[g, p, "policies"]),
            reverse("disclosures:item_edit", args=[g, p, "policies", objs["policy"].id]),
            reverse("disclosures:item_edit", args=[g, p, "targets", objs["target"].id]),
            reverse("disclosures:target", args=[g, p, objs["target"].id]),
        ],
        "post": [
            reverse("disclosures:start", args=[g, p]),
            reverse("disclosures:switch", args=[g, p]),
            reverse("disclosures:phase_in", args=[g, p]),
            reverse("disclosures:narrative", args=[g, p, "E1-1"]),
            reverse("disclosures:item_new", args=[g, p, "policies"]),
            reverse("disclosures:no_items", args=[g, p, "actions"]),
            reverse("disclosures:item_delete", args=[g, p, "policies", objs["policy"].id]),
            reverse("disclosures:target", args=[g, p, objs["target"].id]),
            reverse("disclosures:value_delete", args=[g, p, objs["value"].id]),
            reverse("disclosures:baseline_from_approval", args=[g, p, objs["target"].id]),
            reverse("disclosures:approve", args=[g, p]),
            reverse("disclosures:reopen", args=[g, p]),
        ],
    }


@pytest.fixture
def objs(fx, section, dma):
    policy = _policy(fx, section, dma)
    target = services.save_item(fx.users["admin"], section, Target, _target_fields(), {})
    value = services.add_target_value(fx.users["admin"], target, "target", 2030, Decimal("150"))
    return {"policy": policy, "target": target, "value": value}


@pytest.mark.parametrize("role", ["manager_a", "user_a", "manager_b", "user_b", "other_admin"])
def test_entity_users_and_other_tenants_get_nothing(fx, client_for, group, period, section, objs, role):
    client = client_for(fx.users[role])
    urls = _urls(group, period, section, objs)
    for url in urls["get"]:
        assert client.get(url).status_code == 403, url
    before = (Policy.objects.count(), TargetValue.objects.count(), AuditLogEntry.objects.exclude(action=AuditAction.ACCESS_DENIED).count())
    for url in urls["post"]:
        assert client.post(url, {"reason": "x", "switch": "has_transition_plan", "value": "yes"}).status_code == 403, url
    after = (Policy.objects.count(), TargetValue.objects.count(), AuditLogEntry.objects.exclude(action=AuditAction.ACCESS_DENIED).count())
    assert before == after


@pytest.mark.parametrize("role", ["reviewer", "auditor"])
def test_reviewer_and_auditor_read_but_do_not_change(fx, client_for, group, period, section, objs, role):
    client = client_for(fx.users[role])
    urls = _urls(group, period, section, objs)
    for url in urls["get"]:
        assert client.get(url).status_code == 200, url
    page = client.get(reverse("disclosures:narrative", args=[group.id, period.id, "E1-1"])).content.decode()
    assert t("action.save") not in page
    new_policy = reverse("disclosures:item_new", args=[group.id, period.id, "policies"])
    assert client.get(new_policy).status_code == 403
    for url in urls["post"]:
        assert client.post(url, {"reason": "x"}).status_code == 403, url


# Start -------------------------------------------------------------------------------------------

def test_start_needs_an_approved_dma(fx, group, period):
    with pytest.raises(services.DisclosureError, match="dma_not_approved"):
        services.start_section(fx.users["admin"], group, period)


def test_start_needs_e1_to_be_material(fx, group, period):
    _dma(fx, group, period, material=("S1.1",))
    with pytest.raises(services.DisclosureError, match="not_material"):
        services.start_section(fx.users["admin"], group, period)


def test_start_stores_the_reference_hash_and_is_logged(fx, section):
    assert section.reference_sha256 == reference.load(VERSION).sha256
    entry = AuditLogEntry.objects.filter(object_type="disclosures.DisclosureSection", action=AuditAction.CREATE).get()
    assert entry.new_value["reference_sha256"] == section.reference_sha256


def test_status_lists_only_material_e1_items(fx, period, dma):
    status = services.e1_status(period)
    assert status.material and [s.code for s in status.sub_topics] == ["E1.1", "E1.2"]
    assert dma[1]["other_topic"] not in status.iros and status.risks == [dma[1]["risk"]]


# Narrative datapoints ----------------------------------------------------------------------------

def test_switches_decide_which_datapoints_apply(fx, section):
    admin = fx.users["admin"]
    ask = {a.datapoint_id: a for a in structure.NARRATIVE["E1-1"].asks}
    assert not structure.applies(ask["ESRS26_E1-1_01"], section)
    services.set_switch(admin, section, "has_transition_plan", True)
    section.refresh_from_db()
    assert structure.applies(ask["ESRS26_E1-1_01"], section) and not structure.applies(ask["ESRS26_E1-1_06"], section)
    assert not structure.applies(ask["ESRS26_E1-1_02"], section)
    services.set_switch(admin, section, "has_fossil_capex", True)
    section.refresh_from_db()
    assert structure.applies(ask["ESRS26_E1-1_02"], section)
    entry = AuditLogEntry.objects.filter(object_type="disclosures.DisclosureSection", action=AuditAction.UPDATE).last()
    assert entry.old_value == {"has_fossil_capex": None} and entry.new_value == {"has_fossil_capex": True}


def test_answer_is_logged_with_old_and_new_value(fx, section):
    admin = fx.users["admin"]
    services.save_answer(admin, section, "ESRS26_E1-2_02", text="First text")
    services.save_answer(admin, section, "ESRS26_E1-2_02", text="Second text")
    entries = AuditLogEntry.objects.filter(object_type="disclosures.NarrativeAnswer").order_by("id")
    assert [e.action for e in entries] == [AuditAction.CREATE, AuditAction.UPDATE]
    assert entries[1].old_value["text"] == "First text" and entries[1].new_value["text"] == "Second text"


def test_not_applicable_needs_a_reason(fx, section):
    with pytest.raises(services.DisclosureError, match="reason_required"):
        services.save_answer(fx.users["admin"], section, "ESRS26_E1-2_02", not_applicable=True)
    answer = services.save_answer(fx.users["admin"], section, "ESRS26_E1-2_02", text="ignored", not_applicable=True, reason="We have no plants.")
    assert answer.text == "" and answer.not_applicable


def test_amounts_are_exact_and_per_fossil_fuel(fx, section):
    admin = fx.users["admin"]
    answer = services.save_answer(admin, section, "ESRS26_E1-1_02", "gas", amount=Decimal("12500.10"))
    answer.refresh_from_db()
    assert answer.amount == Decimal("12500.10")
    with pytest.raises(services.DisclosureError, match="invalid"):
        services.save_answer(admin, section, "ESRS26_E1-1_02", "", amount=Decimal("1"))
    with pytest.raises(services.DisclosureError, match="negative"):
        services.save_answer(admin, section, "ESRS26_E1-1_02", "oil", amount=Decimal("-1"))


def test_unknown_datapoint_is_refused(fx, section):
    with pytest.raises(services.DisclosureError):
        services.save_answer(fx.users["admin"], section, "ESRS26_E1-8_01", text="Not asked here")


def test_only_material_e1_risks_can_be_classified(fx, section, dma):
    admin = fx.users["admin"]
    services.classify_risk(admin, section, dma[1]["risk"], "physical")
    with pytest.raises(services.DisclosureError, match="not_an_e1_risk"):
        services.classify_risk(admin, section, dma[1]["other_topic"], "physical")
    with pytest.raises(services.DisclosureError, match="not_an_e1_risk"):
        services.classify_risk(admin, section, dma[1]["impact"], "physical")


# Policies, actions, targets ----------------------------------------------------------------------

def test_policy_links_only_to_e1_items_of_this_dma(fx, section, dma):
    policy = _policy(fx, section, dma)
    assert list(policy.iros.all()) == [dma[1]["impact"]]
    with pytest.raises(services.DisclosureError, match="link_outside_section"):
        services.save_item(fx.users["admin"], section, Policy, {"name": "x", "key_contents": "y", "scope": "z"}, {"iros": [dma[1]["other_topic"]]})
    entry = AuditLogEntry.objects.filter(object_type="disclosures.Policy").get()
    assert entry.new_value["iros"] == [dma[1]["impact"].id]


def test_policy_change_and_delete_are_logged(fx, section, dma):
    policy = _policy(fx, section, dma)
    services.save_item(fx.users["admin"], section, Policy, {"name": "Climate policy 2027"}, {"iros": [dma[1]["impact"]]}, instance=policy)
    services.delete_item(fx.users["admin"], policy)
    entries = list(AuditLogEntry.objects.filter(object_type="disclosures.Policy").order_by("id"))
    assert [e.action for e in entries] == [AuditAction.CREATE, AuditAction.UPDATE, AuditAction.DELETE]
    assert entries[1].old_value["name"] == "Climate policy" and entries[1].new_value["name"] == "Climate policy 2027"
    assert not Policy.objects.exists()


def test_action_rules(fx, section):
    admin = fx.users["admin"]
    with pytest.raises(services.DisclosureError, match="lever_required"):
        services.save_item(admin, section, ClimateAction, _action_fields(decarbonisation_lever=""), {})
    with pytest.raises(services.DisclosureError, match="lever_only_mitigation"):
        services.save_item(admin, section, ClimateAction, _action_fields(kind="adaptation"), {})
    with pytest.raises(services.DisclosureError, match="range_order"):
        services.save_item(admin, section, ClimateAction, _action_fields(future_resources_min_eur=Decimal("10"), future_resources_max_eur=Decimal("5")), {})
    with pytest.raises(services.DisclosureError, match="range_incomplete"):
        services.save_item(admin, section, ClimateAction, _action_fields(future_resources_min_eur=Decimal("10")), {})
    action = services.save_item(admin, section, ClimateAction, _action_fields(), {})
    assert action.expected_reduction_tco2e == Decimal("40.000")


@pytest.mark.parametrize(
    "change, error",
    [
        ({"share_scope2": Decimal("44.99")}, "shares_total"),
        ({"share_scope1": None}, "shares_required"),
        ({"scope2_method": ""}, "scope2_method"),
        ({"covers_scope1": False, "covers_scope2": False}, "scope_required"),
        ({"share_scope3": Decimal("1")}, "share_for_uncovered_scope"),
        ({"diverges_from_inventory": True}, "coverage_required"),
        ({"coverage_scope1": Decimal("90")}, "coverage_only_when_diverging"),
        ({"metric_kind": "intensity", "unit": "tCO2e per million EUR"}, "denominator_required"),
        ({"metric_kind": "intensity", "intensity_denominator": "per million EUR revenue"}, "unit_required"),
        ({"is_ghg_target": False, "unit": "%"}, "scopes_only_for_ghg"),
    ],
)
def test_target_rules(fx, section, change, error):
    with pytest.raises(services.DisclosureError, match=error):
        services.save_item(fx.users["admin"], section, Target, _target_fields(**change), {})


def test_absolute_ghg_target_is_in_tonnes(fx, section):
    target = services.save_item(fx.users["admin"], section, Target, _target_fields(unit="kg"), {})
    assert target.unit == "tCO2e"


def test_target_values(fx, section):
    admin = fx.users["admin"]
    target = services.save_item(admin, section, Target, _target_fields(), {})
    services.add_target_value(admin, target, "baseline", 2027, Decimal("300"), "Approved figures 2027")
    with pytest.raises(services.DisclosureError, match="one_baseline"):
        services.add_target_value(admin, target, "baseline", 2026, Decimal("310"))
    services.add_target_value(admin, target, "target", 2030, Decimal("150"))
    with pytest.raises(services.DisclosureError, match="value_exists"):
        services.add_target_value(admin, target, "target", 2030, Decimal("140"))
    with pytest.raises(services.DisclosureError, match="invalid"):
        services.add_target_value(admin, target, "milestone", 2028, Decimal("200"), "approved_run:1")


# Progress (hand-calculated, tests/fixtures/step08_e1.json) ---------------------------------------

def _fixture_target(fx, section, item):
    shares = {int(k): Decimal(v) for k, v in item["shares"].items()}
    fields = _target_fields(
        name=item["name"], covers_scope1=1 in item["scopes"], covers_scope2=2 in item["scopes"], covers_scope3=3 in item["scopes"],
        scope2_method=item["scope2_method"], share_scope1=shares.get(1), share_scope2=shares.get(2), share_scope3=shares.get(3),
    )
    target = services.save_item(fx.users["admin"], section, Target, fields, {})
    for kind, year, value in item["values"]:
        services.add_target_value(fx.users["admin"], target, kind, year, Decimal(value))
    return target


def test_progress_needs_approved_figures(fx, period, section):
    target = _fixture_target(fx, section, FIXTURE["targets"][0])
    assert services.progress(target, period).status == "no_approved_figures"


@pytest.mark.parametrize("item", FIXTURE["targets"], ids=[i["name"] for i in FIXTURE["targets"]])
def test_progress_matches_the_hand_calculation(fx, group, period, section, item):
    target = _fixture_target(fx, section, item)
    approval = _approval(fx, group, period, FIXTURE["approved_totals"])
    result = services.progress(target, period)
    assert result.status == "ok" and result.run_id == approval.run_id
    assert str(result.current) == item["expected"]["current"]
    assert str(result.reduction_pct) == item["expected"]["reduction_pct"]
    assert str(result.progress_pct) == item["expected"]["progress_pct"]


def test_progress_only_for_absolute_ghg_targets(fx, group, period, section):
    target = services.save_item(fx.users["admin"], section, Target, _target_fields(metric_kind="intensity", unit="tCO2e per million EUR", intensity_denominator="per million EUR revenue"), {})
    _approval(fx, group, period, FIXTURE["approved_totals"])
    assert services.progress(target, period).status == "not_absolute_ghg"


def test_baseline_from_approved_figures(fx, group, period, section):
    admin = fx.users["admin"]
    target = services.save_item(admin, section, Target, _target_fields(), {})
    with pytest.raises(services.DisclosureError, match="no_approved_figures"):
        services.baseline_from_approved_figures(admin, target)
    approval = _approval(fx, group, period, FIXTURE["approved_totals"])
    value = services.baseline_from_approved_figures(admin, target)
    assert value.kind == "baseline" and value.year == period.end_date.year
    assert value.value == Decimal("216.250") and value.from_run_id == approval.run_id


# Completeness, approval, lock and reopen ---------------------------------------------------------

def test_new_section_lists_what_is_missing(fx, section):
    keys = {k for k, _ in services.problems(section)}
    assert {"disclosures.problem.question_open", "disclosures.problem.datapoint_open", "disclosures.problem.risks_unclassified",
            "disclosures.problem.no_policies", "disclosures.problem.no_actions", "disclosures.problem.no_targets"} <= keys
    with pytest.raises(services.DisclosureError, match="incomplete"):
        services.approve(fx.users["admin"], section)


def test_capex_question_only_asked_with_a_transition_plan(fx, section, dma):
    _complete(fx, section, dma)
    assert services.problems(section) == []
    services.set_switch(fx.users["admin"], section, "has_transition_plan", True)
    section.refresh_from_db()
    labels = [label for _, label in services.problems(section)]
    assert "disclosures.switch.has_fossil_capex" in labels and "ESRS26_E1-1_01" in labels


def test_target_needs_value_and_ghg_statements(fx, section, dma):
    target = _complete(fx, section, dma)
    target.values.all().delete()
    Target.objects.filter(pk=target.pk).update(statement_1_5="")
    keys = {k for k, _ in services.problems(section)}
    assert {"disclosures.problem.target_value_missing", "disclosures.problem.ghg_statements_missing"} <= keys


def test_approval_fixes_content_and_locks(fx, section, dma):
    admin = fx.users["admin"]
    target = _complete(fx, section, dma)
    services.approve(admin, section)
    section.refresh_from_db()
    assert section.is_approved and section.approved_by == admin
    record = section.approval_record
    assert record["reference_sha256"] == section.reference_sha256
    assert {a["datapoint_id"] for a in record["answers"]} >= {"ESRS26_E1-1_06", "ESRS26_E1-3_03"}
    assert record["targets"][0]["values"][0]["value"] == "150.0000"
    assert AuditLogEntry.objects.filter(action=AuditAction.APPROVE, object_type="disclosures.DisclosureSection").exists()
    for call in [
        lambda: services.save_answer(admin, section, "ESRS26_E1-2_02", text="Change"),
        lambda: services.set_switch(admin, section, "uses_scenario_analysis", True),
        lambda: services.add_target_value(admin, target, "milestone", 2028, Decimal("200")),
        lambda: services.delete_item(admin, target),
    ]:
        with pytest.raises(AccessDenied):
            call()


def test_only_the_group_admin_reopens_with_a_reason(fx, section, dma):
    admin = fx.users["admin"]
    _complete(fx, section, dma)
    services.approve(admin, section)
    with pytest.raises(AccessDenied):
        services.reopen(fx.users["reviewer"], section, "Typo")
    with pytest.raises(services.DisclosureError, match="reason_required"):
        services.reopen(admin, section, " ")
    services.reopen(admin, section, "Board asked for a change.")
    section.refresh_from_db()
    assert not section.is_approved and section.reopen_reason == "Board asked for a change."
    entry = AuditLogEntry.objects.filter(action=AuditAction.REOPEN, object_type="disclosures.DisclosureSection").get()
    assert entry.reason == "Board asked for a change."
    services.save_answer(admin, section, "ESRS26_E1-2_02", text="Change")


def test_reopened_dma_blocks_editing_and_approval(fx, section, dma):
    _complete(fx, section, dma)
    dma_services.reopen(fx.users["admin"], dma[0], "New workshop")
    assert ("disclosures.problem.dma_not_approved", "") in services.problems(section)
    with pytest.raises(services.DisclosureError, match="dma_not_approved"):
        services.save_answer(fx.users["admin"], section, "ESRS26_E1-2_02", text="Change")
    assert NarrativeAnswer.objects.filter(section=section).exists()


# Screens -----------------------------------------------------------------------------------------

def test_flow_on_screen(fx, client_for, group, period, dma):
    admin = client_for(fx.users["admin"])
    overview = reverse("disclosures:overview", args=[group.id])
    assert t("disclosures.start") in admin.get(overview).content.decode()
    admin.post(reverse("disclosures:start", args=[group.id, period.id]))
    section = services.section_for(period)
    admin.post(reverse("disclosures:switch", args=[group.id, period.id]), {"switch": "has_transition_plan", "value": "yes"})
    section.refresh_from_db()
    assert section.has_transition_plan is True
    url = reverse("disclosures:narrative", args=[group.id, period.id, "E1-1"])
    page = admin.get(url).content.decode()
    assert "ESRS26_E1-1_01" in page and "Description of key features of transition plan" in page and "ESRS26_E1-1_06" not in page
    admin.post(url, {"ESRS26_E1-1_01____value": "Our plan in short.", "ESRS26_E1-1_03____na": "on", "ESRS26_E1-1_03____reason": "Not yet known."})
    assert NarrativeAnswer.objects.get(datapoint_id="ESRS26_E1-1_01").text == "Our plan in short."
    assert NarrativeAnswer.objects.get(datapoint_id="ESRS26_E1-1_03").not_applicable
    e12 = reverse("disclosures:narrative", args=[group.id, period.id, "E1-2"])
    admin.post(e12, {f"risk__{dma[1]['risk'].id}": "physical"})
    assert section.risk_classifications.get().risk_type == "physical"
    new_policy = reverse("disclosures:item_new", args=[group.id, period.id, "policies"])
    response = admin.post(new_policy, {"name": "Energy policy", "key_contents": "Use less energy.", "scope": "All plants.", "iros": [dma[1]["impact"].id]})
    assert response.status_code == 302 and Policy.objects.get().iros.count() == 1
    new_target = reverse("disclosures:item_new", args=[group.id, period.id, "targets"])
    data = {k: ("" if v is None else ("true" if v is True else ("false" if v is False else v))) for k, v in _target_fields().items()}
    for flag in ["is_ghg_target", "covers_scope1", "covers_scope2", "covers_scope3", "diverges_from_inventory"]:
        if data[flag] == "false":
            data.pop(flag)
        else:
            data[flag] = "on"
    response = admin.post(new_target, data)
    target = Target.objects.get()
    assert response.status_code == 302 and target.unit == "tCO2e" and target.required_by_law is False and target.science_based is True
    values = reverse("disclosures:target", args=[group.id, period.id, target.id])
    admin.post(values, {"kind": "target", "year": 2030, "value": "150"})
    assert target.values.get().value == Decimal("150")
    assert t("disclosures.progress.no_approved_figures") in admin.get(values).content.decode()


def test_home_links_to_climate_reporting(fx, client_for, group):
    page = client_for(fx.users["reviewer"]).get(reverse("core:home")).content.decode()
    assert reverse("disclosures:overview", args=[group.id]) in page
    page = client_for(fx.users["user_a"]).get(reverse("core:home")).content.decode()
    assert reverse("disclosures:overview", args=[group.id]) not in page


def test_form_labels_and_part_texts_exist(fx, section, dma):
    from core.texts import load_texts
    from django.conf import settings

    texts = load_texts(settings.TEXTS_LANGUAGE)
    status = services.e1_status(section.period)
    ref = reference.load(VERSION)
    forms = [SwitchForm(), NoItemsForm(), PhaseInForm(), TargetValueForm(), PolicyForm(section=section, status=status), ActionForm(section=section, status=status),
             TargetForm(section=section, status=status)]
    for code, requirement in structure.NARRATIVE.items():
        forms.append(NarrativeForm(section=section, requirement=requirement, ref=ref, answers={}, risks=status.risks, classifications={}))
    for form in forms:
        for field in form.fields.values():
            assert field.label
    for requirement in structure.NARRATIVE.values():
        for ask in requirement.asks:
            for part in ask.parts:
                assert f"disclosures.part.{part}" in texts


def test_phase_in_shows_only_the_chosen_column(fx, client_for, group, period, section):
    admin = fx.users["admin"]
    dp = reference.load(VERSION).datapoint("ESRS26_E1-1_01")
    assert services.phase_in_for(dp, section) == dp["phase_in"]
    services.set_phase_in_category(admin, section, "other_undertakings")
    section.refresh_from_db()
    assert set(services.phase_in_for(dp, section)) <= {"other_undertakings"}
    dp_e16 = reference.load(VERSION).datapoint("ESRS26_E1-6_01")
    assert services.phase_in_for(dp_e16, section) == {k: v for k, v in dp_e16["phase_in"].items() if k == "other_undertakings"}
    with pytest.raises(services.DisclosureError):
        services.set_phase_in_category(admin, section, "wave_two")
    entry = AuditLogEntry.objects.filter(object_type="disclosures.DisclosureSection", action=AuditAction.UPDATE).last()
    assert entry.new_value == {"phase_in_category": "other_undertakings"}
    services.set_switch(admin, section, "has_transition_plan", True)
    page = client_for(admin).get(reverse("disclosures:narrative", args=[group.id, period.id, "E1-1"])).content.decode()
    assert t("disclosures.phase_in_column.wave_one_other") not in page
    with pytest.raises(AccessDenied):
        services.set_phase_in_category(fx.users["reviewer"], section, "")
