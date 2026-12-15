"""Step 63 (SPEC 8): spotlight tour on the real screens, the sites page as a form and a table with an ISO country
list, and an entity input header without double buttons."""

import json
import re

import pytest
from django.urls import reverse

from accounts import tour
from core.texts import t
from datarequests import services
from datarequests.models import Site
from tests.conftest import logged_in_client
from tests.test_datarequests import approved_dma, DEADLINE


@pytest.fixture
def period(fx):
    return fx.periods[("northwind", "fy2026")]


@pytest.fixture
def request_started(fx, period):
    approved_dma(fx, period, ("E1.1",))
    return services.start_request(fx.users["admin"], fx.groups["northwind"], period, DEADLINE)


def _tour_data(page):
    found = re.search(r'<script id="tour-data" type="application/json">(.*?)</script>', page, re.S)
    return json.loads(found.group(1)) if found else None


# Spotlight tour ---------------------------------------------------------------------------------------------------


def test_the_tour_starts_on_the_own_entity_page(fx, request_started):
    client = logged_in_client(fx.users["user_a"])
    entity = fx.entities["A"]
    response = client.get(reverse("accounts:tour"))
    assert response.status_code == 302
    assert response.url == reverse("submissions:entity_detail", args=[entity.id]) + "?tour=1"
    page = client.get(response.url).content.decode()
    data = _tour_data(page)
    assert data["current"] == 1 and len(data["steps"]) == tour.card_count() == 5
    assert [s["key"] for s in data["steps"]] == ["progress", "themes", "field", "evidence", "save"]
    assert 'data-tour="progress"' in page and 'data-tour="themes"' in page
    assert t("tour.step.progress.title") in page and "core/tour.js" in page


def test_every_step_points_at_an_own_page_and_its_element(fx, request_started):
    client = logged_in_client(fx.users["user_a"])
    client.get(reverse("accounts:tour"))
    steps = client.session[tour.SESSION_KEY]
    other = fx.entities["B"]
    for step in steps:
        assert f"/{other.id}/" not in step["url"]
        page = client.get(step["url"], {"tour": step["number"]})
        assert page.status_code == 200
    grid = client.get(steps[2]["url"], {"tour": 3}).content.decode()
    assert 'data-tour="evidence"' in grid and 'data-tour="save"' in grid


def test_the_last_step_matches_the_role(fx, request_started):
    manager = logged_in_client(fx.users["manager_a"])
    manager.get(reverse("accounts:tour"))
    assert manager.session[tour.SESSION_KEY][-1]["title"] == t("tour.step.save_manager.title")
    user = logged_in_client(fx.users["user_a"])
    user.get(reverse("accounts:tour"))
    assert user.session[tour.SESSION_KEY][-1]["title"] == t("tour.step.save_user.title")


def test_no_tour_on_a_page_without_the_tour_parameter(fx, request_started):
    client = logged_in_client(fx.users["user_a"])
    client.get(reverse("accounts:tour"))
    page = client.get(reverse("submissions:entity_detail", args=[fx.entities["A"].id])).content.decode()
    assert _tour_data(page) is None and "core/tour.js" not in page


def test_skip_ends_the_tour_and_is_logged_once(fx, request_started):
    user = fx.users["user_a"]
    client = logged_in_client(user)
    client.get(reverse("accounts:tour"))
    client.post(reverse("accounts:tour_done"), {"outcome": "skipped"})
    assert tour.SESSION_KEY not in client.session
    user.refresh_from_db()
    assert user.tour_done_at is not None
    page = client.get(reverse("submissions:entity_detail", args=[fx.entities["A"].id]), {"tour": 1}).content.decode()
    assert _tour_data(page) is None


def test_restart_from_the_help_menu(fx, request_started):
    user = fx.users["user_a"]
    client = logged_in_client(user)
    client.post(reverse("accounts:tour_done"), {"outcome": "finished"})
    home = client.get(reverse("core:home")).content.decode()
    assert f'href="{reverse("accounts:tour")}" data-tour-restart>{t("nav.tour")}' in home
    assert client.get(reverse("accounts:tour")).status_code == 302


def test_without_a_data_request_the_steps_show_as_cards(fx):
    page = logged_in_client(fx.users["user_a"]).get(reverse("accounts:tour")).content.decode()
    assert t("tour.step.progress.title") in page and t("tour.card_of", number=1, count=5) in page


def test_the_tour_cannot_open_another_entity(fx, request_started):
    client = logged_in_client(fx.users["user_b"])
    client.get(reverse("accounts:tour"))
    for step in client.session[tour.SESSION_KEY]:
        assert f"/{fx.entities['A'].id}/" not in step["url"]
    assert client.get(reverse("submissions:entity_detail", args=[fx.entities["A"].id]), {"tour": 1}).status_code in (403, 404)


# Sites ------------------------------------------------------------------------------------------------------------


def _sites_url(fx, data_request):
    rq = data_request.requested_questions.get(question__key="P1")
    return reverse("datarequests:question", args=[fx.entities["A"].id, rq.id])


def test_sites_page_has_a_form_a_table_and_an_iso_country_list(fx, request_started):
    page = logged_in_client(fx.users["user_a"]).get(_sites_url(fx, request_started)).content.decode()
    assert 'class="sites-layout"' in page and t("site.page_help") in page
    assert re.search(r'<select name="country"[^>]*data-searchable', page)
    assert '<option value="NL">Netherlands (NL)</option>' in page
    assert t("form.site.country.help") in page


def test_a_site_saves_the_iso_code_and_shows_name_and_code(fx, request_started):
    client = logged_in_client(fx.users["user_a"])
    entity = fx.entities["A"]
    client.post(reverse("datarequests:site_add", args=[entity.id]), {"name": "Factory Test", "site_type": "production", "country": "DE"})
    site = Site.objects.get(entity=entity, name="Factory Test")
    assert site.country == "DE"
    page = client.get(_sites_url(fx, request_started)).content.decode()
    assert 'Germany <span class="code-chip">DE</span>' in page


def test_an_unknown_country_code_is_refused(fx, request_started):
    client = logged_in_client(fx.users["user_a"])
    entity = fx.entities["A"]
    client.post(reverse("datarequests:site_add", args=[entity.id]), {"name": "Nowhere", "site_type": "office", "country": "XX"})
    assert not Site.objects.filter(entity=entity, name="Nowhere").exists()
    with pytest.raises(services.DataRequestError, match="site.error.country"):
        services.add_site(fx.users["user_a"], entity, "Nowhere", "office", "XX")


def test_another_entity_cannot_add_a_site(fx, request_started):
    client = logged_in_client(fx.users["user_b"])
    response = client.post(reverse("datarequests:site_add", args=[fx.entities["A"].id]),
                           {"name": "Intruder", "site_type": "office", "country": "NL"})
    assert response.status_code in (403, 404)
    assert not Site.objects.filter(name="Intruder").exists()


# Header without double buttons ----------------------------------------------------------------------------------


def _commandbar(page):
    return page.split('<div class="commandbar">', 1)[1].split("</div>", 1)[0] if '<div class="commandbar">' in page else ""


def test_grid_header_has_one_set_of_save_buttons_and_no_double_links(fx, request_started):
    client = logged_in_client(fx.users["user_a"])
    entity = fx.entities["A"]
    page = client.get(reverse("datarequests:topic", args=[entity.id, "E1"])).content.decode()
    bar = _commandbar(page)
    assert t("action.save") in bar
    assert reverse("scope3:entity", args=[entity.id]) not in bar  # in the menu
    assert reverse("datarequests:topic", args=[entity.id, "ESRS2"]) not in bar  # in the step bar
    assert t("nav.back") not in bar  # in the breadcrumbs
    assert page.count('value="save"') == 1


def test_entity_page_has_no_double_theme_buttons(fx, request_started):
    page = logged_in_client(fx.users["user_a"]).get(reverse("submissions:entity_detail", args=[fx.entities["A"].id])).content.decode()
    assert reverse("datarequests:topic", args=[fx.entities["A"].id, "E1"]) not in _commandbar(page)
