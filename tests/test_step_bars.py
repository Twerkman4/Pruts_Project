"""Step bars in ESRS order (SPEC 5.3 and 8, tasks/step-39-step-bars.md)."""

from django.urls import reverse

from core.context_processors import _entity_steps, _group_bar
from datarequests import grid
from scope3.models import Scope3Submission
from scope3.models import SubmissionStatus as Scope3Status
from submissions.models import EntitySubmission, SubmissionStatus
from submissions.services import themes
from tests.test_calculations import answered, period, request_  # noqa: F401 (shared scenario fixtures)


def _submit(entity, period, theme):  # noqa: F811
    EntitySubmission.objects.create(entity=entity, theme=theme, period=period, status=SubmissionStatus.SUBMITTED)


def test_topic_order_is_the_esrs_order():
    topics = ["S1", "G1", "E3", "ESRS2", "E1", "E10", "S4", "E2"]
    assert sorted(topics, key=grid.topic_order) == ["ESRS2", "E1", "E2", "E3", "S1", "S4", "G1", "E10"]


def test_group_bar_has_five_steps_with_phase_in_after_the_dma(fx, request_):  # noqa: F811
    group = fx.groups["northwind"]
    steps = _group_bar(group, reverse("esrs:overview", args=[group.id]))
    assert [s["key"] for s in steps] == ["dma", "phase_in", "request", "results", "review"]
    assert [s["number"] for s in steps] == [1, 2, 3, 4, 5]
    assert steps[0]["done"]  # the DMA of the scenario is approved
    assert steps[1]["current"] and not steps[3]["current"]
    active = group.entities.filter(is_active=True).count()
    assert steps[2]["status"] == f"0 of {active} entities submitted" and not steps[2]["done"]


def test_group_bar_results_step_is_current_on_calculations_and_scope3(fx, request_):  # noqa: F811
    group = fx.groups["northwind"]
    for url in (reverse("calculations:overview", args=[group.id]), reverse("scope3:overview", args=[group.id]),
                reverse("disclosures:overview", args=[group.id, "E1"])):
        assert [s["key"] for s in _group_bar(group, url) if s["current"]] == ["results"]


def test_group_bar_counts_fully_submitted_entities(fx, request_):  # noqa: F811
    group, period = fx.groups["northwind"], request_.period
    active = list(group.entities.filter(is_active=True))
    for entity in active:
        for theme in themes(entity, period):
            _submit(entity, period, theme)
    step = _group_bar(group, "/")[2]
    assert step["status"] == f"{len(active)} of {len(active)} entities submitted" and step["done"]


def test_entity_bar_lists_profile_themes_in_order_and_review(fx, answered):  # noqa: F811
    entity = fx.entities["A"]
    steps = _entity_steps(entity, reverse("datarequests:topic", args=[entity.id, "E1"]))
    keys = [s["key"] for s in steps]
    assert keys[0] == "ESRS2" and keys[-1] == "reviewed" and "E1" in keys
    assert keys[1:-1] == sorted(keys[1:-1], key=grid.topic_order)
    assert [s["key"] for s in steps if s["current"]] == ["E1"]
    assert all(s["status"] for s in steps[:-1])


def test_entity_bar_e1_is_current_on_scope3_and_waits_for_scope3(fx, answered):  # noqa: F811
    entity, period = fx.entities["A"], answered.period
    e1 = next(s for s in _entity_steps(entity, reverse("scope3:entity", args=[entity.id])) if s["key"] == "E1")
    assert e1["current"] and not e1["done"]
    _submit(entity, period, "E1")
    e1 = next(s for s in _entity_steps(entity, "/") if s["key"] == "E1")
    assert e1["status"] == "Scope 3 amounts open" and not e1["done"]
    Scope3Submission.objects.update_or_create(entity=entity, period=period, defaults={"status": Scope3Status.SUBMITTED})
    e1 = next(s for s in _entity_steps(entity, "/") if s["key"] == "E1")
    assert e1["status"] == "Submitted" and e1["done"]


def test_entity_bar_is_empty_without_a_data_request(fx):
    assert _entity_steps(fx.entities["A"], "/") == []


def test_entity_page_has_no_step_bar_but_a_stage_plan_in_the_sidebar(fx, answered, client_for):  # noqa: F811
    entity = fx.entities["A"]
    page = client_for(fx.users["user_a"]).get(reverse("submissions:entity_detail", args=[entity.id])).content.decode()
    assert 'class="steps"' not in page  # step 65: the sidebar is the only navigation of an entity
    nav = page.split('class="sidenav"')[1].split("</nav>")[0]
    for label in ["Overview", "Profile and sites", "Energy and direct emissions", "Scope 3 amounts", "Emissions", "Review"]:
        assert label in nav, label


def test_group_bar_shows_inside_a_topic_only(fx, request_, client_for):  # noqa: F811
    group = fx.groups["northwind"]
    client = client_for(fx.users["admin"])
    assert 'class="steps"' not in client.get(reverse("datarequests:overview", args=[group.id])).content.decode()  # step 54
    page = client.get(reverse("disclosures:overview", args=[group.id, "E1"])).content.decode()
    assert "Disclosures and figures" in page and "Phase-in" in page and "entities submitted" in page
