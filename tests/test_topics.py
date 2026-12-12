"""Group disclosures per topic and combined kinds (step 22, tasks/step-22-topics-groundwork.md).

Policies, actions, targets and approval work for E2 to E5 as for E1 (SPEC 5.5). Climate fields stay E1 only. Each
topic has its own section, lock and approval. A question can have kinds as a combination of axes.
"""

from decimal import Decimal

import pytest
from django.urls import reverse

from access.policy import AccessDenied, Action, decide
from audit.models import AuditAction, AuditLogEntry
from datarequests import kinds
from datarequests.forms import AnswerForm
from disclosures import services, structure
from disclosures.models import Action as GroupAction
from disclosures.models import Policy, Target
from esrs.catalogue import load
from materiality import services as dma_services


@pytest.fixture
def period(fx):
    return fx.periods[("northwind", "fy2026")]


@pytest.fixture
def group(fx):
    return fx.groups["northwind"]


@pytest.fixture
def dma(fx, group, period):
    """E1 and E3 material, E2, E4 and E5 not."""
    admin = fx.users["admin"]
    dma = dma_services.start_assessment(admin, group, period)
    for item in dma.items.select_related("sub_topic"):
        dma_services.assess_item(admin, item, 4 if item.code in ("E1.1", "E3.1") else 1, 1, "Workshop, 12 Nov 2026.")
    dma_services.approve(admin, dma)
    return dma


@pytest.fixture
def water(fx, group, period, dma):
    return services.start_section(fx.users["admin"], group, period, "E3")


@pytest.fixture
def nature(fx, group, period):
    """E4 with an approved DMA without IROs: the general GDR behaviour plus the E4 start questions and texts (step 31)."""
    admin = fx.users["admin"]
    dma = dma_services.start_assessment(admin, group, period)
    for item in dma.items.select_related("sub_topic"):
        dma_services.assess_item(admin, item, 4 if item.code in ("E1.1", "E4.1") else 1, 1, "Workshop, 12 Nov 2026.")
    dma_services.approve(admin, dma)
    return services.start_section(admin, group, period, "E4")


def _policy(fx, section):
    fields = {"name": "Water policy", "key_contents": "Use less water.", "scope": "All sites.", "third_party_standards": ""}
    sub_topics = services.topic_status(section.period, section.topic_code).sub_topics
    return services.save_item(fx.users["admin"], section, Policy, fields, {"sub_topics": sub_topics, "iros": []})


def _action(fx, section, **extra):
    fields = {"name": "Rainwater tanks", "description": "Collect rainwater for cooling.", "timeframe": "2027", "scope": "Plant A1.",
              "expected_outcomes": "Less tap water.", "resources_type": "", "preconditions": "", "resources_amount_eur": None,
              "resources_line_item": "", "future_resources_min_eur": None, "future_resources_max_eur": None}
    fields.update(extra)
    return services.save_item(fx.users["admin"], section, GroupAction, fields, {})


def _target(fx, section, **extra):
    fields = {"name": "Less withdrawal", "relation_to_policies": "Water policy.", "metric_kind": "absolute", "unit": "m3",
              "intensity_denominator": "", "scope_description": "All sites.", "milestones_description": "", "methodology": "Meter readings.",
              "required_by_law": False, "scenarios": "", "science_based": False, "is_ghg_target": False}
    fields.update(extra)
    return services.save_item(fx.users["admin"], section, Target, fields, {})


# Structure -----------------------------------------------------------------------------------------------------------

def test_item_requirements_come_from_the_catalogue():
    assert structure.ITEM_REQUIREMENTS["E1"] == {"policies": "E1-4", "actions": "E1-5", "targets": "E1-6"}
    assert structure.ITEM_REQUIREMENTS["E4"] == {"policies": "E4-2", "actions": "E4-3", "targets": "E4-4"}
    catalogue = load()
    for topic in structure.TOPICS:
        for kind, keys in structure.ITEM_PARAGRAPHS[topic].items():
            assert all(catalogue.paragraph(k)["text"] for k in keys)
            assert keys[0] == catalogue.datapoint(f"ESRS26_{topic}.{structure.GDR[kind]}")["paragraph_key"]
    with pytest.raises(KeyError):
        structure.ITEM_REQUIREMENTS["ESRS2"]


def test_gdr_datapoints_of_e2_to_e5_are_covered_by_the_item_screens():
    from esrs.catalogue import where_in_tool

    for topic in ("E2", "E3", "E4", "E5"):
        for x in "PAT":
            assert where_in_tool(f"ESRS26_{topic}.GDR-{x}") == "disclosures"


# Sections ------------------------------------------------------------------------------------------------------------

def test_a_material_topic_gets_its_own_section(fx, group, period, water):
    assert water.topic_code == "E3" and services.section_for(period, "E3") == water
    assert services.section_for(period, "E1") is None
    entry = AuditLogEntry.objects.filter(action=AuditAction.CREATE, object_type="disclosures.DisclosureSection").last()
    assert entry.new_value["topic"] == "E3"


@pytest.mark.parametrize("topic, key", [("E2", "disclosures.error.not_material"), ("ESRS2", "disclosures.error.invalid")])
def test_no_section_for_a_topic_that_is_not_material_or_not_e1_to_e5(fx, group, period, dma, topic, key):
    with pytest.raises(services.DisclosureError, match=key):
        services.start_section(fx.users["admin"], group, period, topic)


def test_only_the_group_admin_starts_a_topic(fx, group, period, dma):
    for role in ["reviewer", "auditor", "manager_a", "user_a"]:
        with pytest.raises(AccessDenied):
            services.start_section(fx.users[role], group, period, "E3")


# Policies, actions, targets ------------------------------------------------------------------------------------------

def test_policies_actions_and_targets_work_for_water(fx, water):
    policy = _policy(fx, water)
    action = _action(fx, water)
    target = _target(fx, water)
    assert [policy.section, action.section, target.section] == [water] * 3
    assert action.kind == "" and target.is_ghg_target is False


@pytest.mark.parametrize("extra", [{"kind": "mitigation"}, {"decarbonisation_lever": "Electrification"},
                                   {"expected_reduction_tco2e": Decimal("1")}])
def test_climate_fields_of_actions_are_e1_only(fx, water, extra):
    with pytest.raises(services.DisclosureError, match="climate_fields_only_e1"):
        _action(fx, water, **extra)


def test_a_ghg_target_is_e1_only(fx, water):
    with pytest.raises(services.DisclosureError, match="climate_fields_only_e1"):
        _target(fx, water, is_ghg_target=True)


def test_forms_of_other_topics_have_no_climate_fields(fx, water):
    status = services.topic_status(water.period, "E3")
    action_form = __import__("disclosures.forms", fromlist=["ActionForm"]).ActionForm(section=water, status=status)
    target_form = __import__("disclosures.forms", fromlist=["TargetForm"]).TargetForm(section=water, status=status)
    assert not {"kind", "decarbonisation_lever", "expected_reduction_tco2e"} & set(action_form.fields)
    assert not {"is_ghg_target", "covers_scope1", "statement_1_5"} & set(target_form.fields)


# Approval and lock per topic -----------------------------------------------------------------------------------------

def _answer_e4(admin, section):
    from disclosures import structure

    for switch in (structure.BIODIVERSITY_PLAN, structure.BIODIVERSITY_OFFSETS):
        services.set_switch(admin, section, switch, False)
    for dp in ("ESRS26_E4-2_01", "ESRS26_E4-2_02"):
        services.save_answer(admin, section, dp, "", text="Fictional policy text for the test.")


def test_problems_of_a_topic_are_the_general_ones_once_its_own_questions_are_answered(fx, nature):
    _answer_e4(fx.users["admin"], nature)
    keys = [k for k, _ in services.problems(nature)]
    assert keys == ["disclosures.problem.no_policies", "disclosures.problem.no_actions", "disclosures.problem.no_targets"]


def test_approving_a_topic_locks_that_topic_and_not_climate(fx, group, period, nature):
    admin = fx.users["admin"]
    climate = services.start_section(admin, group, period, "E1")
    for kind in ("policies", "actions", "targets"):
        services.set_no_items_reason(admin, nature, kind, "Not yet adopted; planned for 2028.")
    _answer_e4(admin, nature)
    services.approve(admin, nature)
    nature.refresh_from_db()
    assert nature.is_approved and nature.approval_record["topic"] == "E4" and "other_e1_answers" not in nature.approval_record
    assert not decide(admin, Action.EDIT_DISCLOSURE, group, period, topic="E4").allowed
    assert decide(admin, Action.EDIT_DISCLOSURE, group, period, topic="E1").allowed
    with pytest.raises(AccessDenied):
        _policy(fx, nature)
    _policy(fx, climate)  # E1 stays open
    services.reopen(admin, nature, "New biodiversity policy adopted.")
    nature.refresh_from_db()
    assert not nature.is_approved


# Screens -------------------------------------------------------------------------------------------------------------

def test_water_pages_show_the_official_text(fx, client_for, group, period, water):
    client = client_for(fx.users["admin"])
    overview = client.get(reverse("disclosures:overview", args=[group.id, "E3"]) + f"?period={period.id}").content.decode()
    assert "Water disclosures (E3-1 to E3-3)" in overview and "E3-1" in overview
    items = client.get(reverse("disclosures:items", args=[group.id, "E3", period.id, "policies"])).content.decode()
    assert load().paragraph("E3.10")["text"][:60] in items
    new = client.get(reverse("disclosures:item_new", args=[group.id, "E3", period.id, "actions"])).content.decode()
    assert 'name="decarbonisation_lever"' not in new


def test_entity_users_do_not_see_topic_disclosures(fx, client_for, group, period, water):
    for role in ["manager_a", "user_a"]:
        client = client_for(fx.users[role])
        assert client.get(reverse("disclosures:overview", args=[group.id, "E3"])).status_code == 403
        assert client.get(reverse("disclosures:items", args=[group.id, "E3", period.id, "policies"])).status_code == 403


def test_unknown_topic_is_not_found(fx, client_for, group, period, water):
    client = client_for(fx.users["admin"])
    assert client.get(reverse("disclosures:overview", args=[group.id, "ESRS2"])).status_code == 404
    assert client.get(reverse("disclosures:items", args=[group.id, "ESRS2", period.id, "policies"])).status_code == 404


def test_menu_shows_disclosures_of_material_topics_only(fx, client_for, group, period, dma):
    page = client_for(fx.users["admin"]).get(reverse("core:home")).content.decode()
    menu = page[page.index('class="sidenav"'):page.index("</nav>", page.index('class="sidenav"'))]
    assert "Disclosures E3-1 to E3-3" in menu
    assert "Disclosures E2-1 to E2-5" not in menu and "Disclosures E5-1 to E5-5" not in menu
    assert menu.index("ESRS E3 Water") < menu.index("Disclosures E3-1 to E3-3") < menu.index("ESRS E4")


# Combined kinds ------------------------------------------------------------------------------------------------------

def test_axes_give_every_combination_as_a_kind():
    question = {"unit": "t", "axes": [["hazardous", "non_hazardous"], ["recycling", "landfill", "unknown"]]}
    expanded = kinds.expand(question)
    assert [k["key"] for k in expanded] == ["hazardous.recycling", "hazardous.landfill", "hazardous.unknown",
                                            "non_hazardous.recycling", "non_hazardous.landfill", "non_hazardous.unknown"]
    assert all(k["unit"] == "t" for k in expanded) and expanded[0]["parts"] == ["hazardous", "recycling"]
    assert kinds.expand({"kinds": [{"key": "lpg", "unit": "litre"}]}) == [{"key": "lpg", "unit": "litre"}]


def test_a_combined_kind_shows_the_text_of_each_part():
    assert kinds.label("diesel") == "Diesel"
    assert kinds.label("diesel.lpg") == "Diesel · LPG"


def test_the_longest_combined_kind_fits_an_answer():
    from datarequests.models import Answer

    assert Answer._meta.get_field("kind").max_length >= len("non_hazardous.preparation_for_reuse")


def test_answer_form_lists_combined_kinds(db):
    from datarequests.models import Question

    question = Question(key="E5_1", level="entity", answer_type="number", unit="t",
                        kinds=kinds.expand({"unit": "kg", "axes": [["diesel", "petrol"], ["lpg"]]}))
    choices = dict(AnswerForm(question=question).fields["kind"].choices)
    assert "diesel.lpg" in choices and "Diesel · LPG" in choices["diesel.lpg"]
