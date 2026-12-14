"""Step 52: the DMA comes first, a path per topic, compact DMA and disclosure screens (tasks/step-52-dma-first-and-topic-path.md)."""

import re

import pytest
from django.urls import reverse

from core import flow
from core.context_processors import _group_bar
from core.texts import t
from disclosures import services as disclosure_services
from materiality import services as dma_services
from tests.test_disclosures import _dma


@pytest.fixture
def group(fx):
    return fx.groups["northwind"]


@pytest.fixture
def period(fx):
    return fx.periods[("northwind", "fy2026")]


def _statuses(steps):
    return {s.key: s.status for s in steps}


def test_before_the_dma_every_step_after_material_is_blocked(fx, group, period):
    steps = flow.topic_flow(group, period, "E1")
    assert [s.key for s in steps] == list(flow.STEPS)
    assert _statuses(steps)["material"] == flow.OPEN
    assert all(s.status == flow.BLOCKED for s in steps[1:])
    assert flow.next_step(steps).key == "material"


def test_after_the_dma_a_material_topic_opens_and_a_topic_that_is_not_material_is_not_needed(fx, group, period):
    _dma(fx, group, period)  # E1.1 and E1.2 material
    e1 = _statuses(flow.topic_flow(group, period, "E1"))
    assert e1["material"] == flow.DONE and e1["phase_in"] == flow.OPEN and e1["entity_data"] == flow.OPEN
    e2 = _statuses(flow.topic_flow(group, period, "E2"))
    assert set(e2.values()) == {flow.NOT_NEEDED}
    general = _statuses(flow.topic_flow(group, period, "ESRS2"))
    assert general["material"] == flow.DONE  # ESRS 2 is always reported


def test_menu_and_step_bar_show_what_waits_for_the_dma(fx, client_for, group, period):
    page = client_for(fx.users["admin"]).get(reverse("core:home")).content.decode()
    locked = re.findall(r'<a href="([^"]+)" class="[^"]*\blocked\b', page)
    assert reverse("datarequests:overview", args=[group.id]) in locked
    assert reverse("esrs:overview", args=[group.id]) in locked
    assert reverse("materiality:overview", args=[group.id]) not in locked
    bar = {s["key"]: s["locked"] for s in _group_bar(group, "/")}
    assert bar["phase_in"] and bar["request"] and not bar["dma"]
    _dma(fx, group, period)
    page = client_for(fx.users["admin"]).get(reverse("core:home")).content.decode()
    assert not re.findall(r'class="[^"]*\blocked\b', page)
    assert not any(s["locked"] for s in _group_bar(group, "/"))


def test_phase_in_page_explains_the_block_and_hides_the_choice_until_the_dma_is_approved(fx, client_for, group, period):
    admin = client_for(fx.users["admin"])
    url = reverse("esrs:overview", args=[group.id])
    page = admin.get(url).content.decode()
    assert t("blocked.reason.dma") in page and 'name="category"' not in page
    assert admin.post(reverse("esrs:phase_in_column", args=[group.id]), {"category": "other_undertakings"}).status_code == 302
    from esrs.services import group_column

    assert group_column(period) == ""  # refused on the server, not only hidden
    _dma(fx, group, period)
    page = admin.get(url).content.decode()
    assert t("blocked.reason.dma") not in page and 'name="category"' in page
    assert t("flow.matrix_title") in page and t("flow.detail.not_material") in page


def test_data_request_explains_the_block_before_the_dma(fx, client_for, group):
    page = client_for(fx.users["admin"]).get(reverse("datarequests:overview", args=[group.id])).content.decode()
    assert t("blocked.reason.dma") in page and t("blocked.go_dma") in page


def test_topic_page_shows_its_path(fx, client_for, group, period):
    _dma(fx, group, period)
    disclosure_services.start_section(fx.users["admin"], group, period)
    page = client_for(fx.users["admin"]).get(reverse("disclosures:overview", args=[group.id, "E1"])).content.decode()
    assert t("flow.title", topic="ESRS E1 Climate change") in page
    assert t("flow.next") in page and t("flow.detail.in_progress") in page


def test_disclosure_with_only_hidden_datapoints_points_to_the_first_questions(fx, client_for, group, period):
    _dma(fx, group, period)
    disclosure_services.start_section(fx.users["admin"], group, period)
    url = reverse("disclosures:narrative", args=[group.id, "E1", period.id, "E1-1"])
    page = client_for(fx.users["admin"]).get(url).content.decode()
    assert t("blocked.reason.first_questions") in page and "#questions" in page
    assert 'name="_after"' not in page  # nothing to save


@pytest.mark.parametrize("name", ["disclosures:narrative", "materiality:item_detail"])
def test_save_buttons_point_to_a_form_id_and_never_to_the_form_itself(fx, client_for, group, period, name):
    if name == "disclosures:narrative":
        _dma(fx, group, period)
        disclosure_services.start_section(fx.users["admin"], group, period)
        url = reverse(name, args=[group.id, "E1", period.id, "E1-3"])
    else:
        dma = dma_services.start_assessment(fx.users["admin"], group, period)
        url = reverse(name, args=[group.id, dma.items.first().id])
    page = client_for(fx.users["admin"]).get(url).content.decode()
    forms = re.findall(r'<button type="submit"( form="[^"]*")? name="_after"', page)
    assert len(forms) == 4
    assert all(f in ("", ' form="narrative-form"', ' form="item-form"') for f in forms)


def test_dma_item_shows_both_scores_side_by_side_with_their_meaning(fx, client_for, group, period):
    dma = dma_services.start_assessment(fx.users["admin"], group, period)
    page = client_for(fx.users["admin"]).get(reverse("materiality:item_detail", args=[group.id, dma.items.first().id])).content.decode()
    assert 'class="score-pair"' in page and page.count('class="segmented"') == 2
    assert t("dma.item.choose_score") in page and t("dma.scale.impact.4") in page
    assert t("dma.iro.add_title") in page


def test_entity_user_cannot_open_the_phase_in_page_or_the_path(fx, client_for, group):
    user = client_for(fx.users["user_a"])
    assert user.get(reverse("esrs:overview", args=[group.id])).status_code == 403
    assert user.get(reverse("disclosures:overview", args=[group.id, "E1"])).status_code == 403
