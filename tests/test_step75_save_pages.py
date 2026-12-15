"""Step 75h: one Save per page instead of a Save per table row (tasks/step-75-consistent-layout.md)."""

import pytest
from django.urls import reverse

from disclosures.models import WaterStressSite
from tests.test_water import group, period, request_, section, sites  # noqa: F401  (fixtures)


def _water_url(group, period):  # noqa: F811
    return reverse("disclosures:water_stress", args=[group.id, "E3", period.id])


def test_one_save_marks_every_site(fx, client_for, group, period, section, sites):  # noqa: F811
    data = {"_after": "stay"}
    for site in sites.values():
        data[f"in_area-{site.id}"] = "yes"
        data[f"basis-{site.id}"] = "WRI Aqueduct 4.0, High."
    response = client_for(fx.users["admin"]).post(_water_url(group, period), data)
    assert response.status_code == 302 and response.url.startswith(_water_url(group, period))
    assert WaterStressSite.objects.filter(section=section, in_area=True).count() == len(sites)


def test_one_wrong_site_saves_nothing(fx, client_for, group, period, section, sites):  # noqa: F811
    first, second = list(sites.values())[:2]
    data = {f"in_area-{first.id}": "yes", f"basis-{first.id}": "WRI Aqueduct 4.0, High.",
            f"in_area-{second.id}": "yes", f"basis-{second.id}": " "}
    client_for(fx.users["admin"]).post(_water_url(group, period), data)
    assert not WaterStressSite.objects.filter(section=section).exists()


def test_save_and_close_goes_back_to_the_topic(fx, client_for, group, period, section, sites):  # noqa: F811
    site = next(iter(sites.values()))
    response = client_for(fx.users["admin"]).post(_water_url(group, period), {
        "_after": "close", f"in_area-{site.id}": "no", f"basis-{site.id}": "Local water authority."})
    assert response.status_code == 302
    assert response.url.startswith(reverse("disclosures:overview", args=[group.id, "E3"]))


@pytest.mark.parametrize("role", ["user_a", "reviewer"])
def test_only_the_group_admin_saves_water_stress(fx, client_for, group, period, section, sites, role):  # noqa: F811
    site = next(iter(sites.values()))
    response = client_for(fx.users[role]).post(_water_url(group, period), {
        f"in_area-{site.id}": "yes", f"basis-{site.id}": "x"})
    assert response.status_code in (302, 403, 404)
    assert not WaterStressSite.objects.filter(section=section).exists()


def test_water_stress_page_has_one_save_and_no_save_per_row(fx, client_for, group, period, section, sites):  # noqa: F811
    html = client_for(fx.users["admin"]).get(_water_url(group, period)).content.decode()
    assert 'name="_after" value="close"' in html
    assert 'name="site"' not in html


# Reporting periods: one Save for the status of every period ------------------------------------------------------

from tests.test_step66_two_open_periods import _period  # noqa: E402


def _periods_url(fx):
    return reverse("tenancy:period_status_all", args=[fx.groups["northwind"].id])


def test_one_save_changes_the_status_of_every_changed_period(fx, client_for):
    fy2026, fy2025 = fx.periods[("northwind", "fy2026")], _period(fx, "FY2025", 2025)
    response = client_for(fx.users["admin"]).post(_periods_url(fx), {
        "_after": "close", f"status-{fy2026.id}": "closed", f"status-{fy2025.id}": "open"})
    assert response.status_code == 302
    assert response.url == reverse("administration:home", args=[fx.groups["northwind"].id])
    fy2026.refresh_from_db(), fy2025.refresh_from_db()
    assert (fy2026.status, fy2025.status) == ("closed", "open")


def test_a_third_open_period_in_one_save_changes_nothing(fx, client_for):
    fy2025, fy2024 = _period(fx, "FY2025", 2025), _period(fx, "FY2024", 2024)
    page = client_for(fx.users["admin"]).post(_periods_url(fx), {
        f"status-{fy2025.id}": "open", f"status-{fy2024.id}": "open"}, follow=True)
    assert "Two periods are already open" in page.content.decode()
    fy2025.refresh_from_db(), fy2024.refresh_from_db()
    assert (fy2025.status, fy2024.status) == ("draft", "draft")


@pytest.mark.parametrize("role", ["reviewer", "manager_a", "user_a"])
def test_only_the_group_admin_saves_period_status(fx, client_for, role):
    fy2026 = fx.periods[("northwind", "fy2026")]
    response = client_for(fx.users[role]).post(_periods_url(fx), {f"status-{fy2026.id}": "closed"})
    assert response.status_code == 403
    fy2026.refresh_from_db()
    assert fy2026.status == "open"


def test_another_groups_admin_cannot_save_period_status(fx, client_for):
    fy2026 = fx.periods[("northwind", "fy2026")]
    response = client_for(fx.users["other_admin"]).post(_periods_url(fx), {f"status-{fy2026.id}": "closed"})
    assert response.status_code in (403, 404)
    fy2026.refresh_from_db()
    assert fy2026.status == "open"


def test_period_page_has_one_save_and_no_save_per_row(fx, client_for):
    html = client_for(fx.users["admin"]).get(reverse("tenancy:period_list", args=[fx.groups["northwind"].id])).content.decode()
    assert 'form="period-status-form" name="_after" value="close"' in html
    assert 'name="status"' not in html


# Edit pages with one form: Save and Save and close ---------------------------------------------------------------

@pytest.mark.parametrize("template", ["datarequests/question.html", "materiality/overview.html", "materiality/item_detail.html",
                                      "disclosures/overview.html", "esrs/overview.html", "tenancy/period_list.html",
                                      "disclosures/water_stress.html", "scope3/overview.html"])
def test_edit_pages_offer_save_and_close(template):
    from pathlib import Path
    text = (Path(__file__).parents[1] / "src" / "templates" / template).read_text(encoding="utf-8")
    assert "patterns/save_buttons.html" in text


# 75i: every version of the question catalogue opens, also the first ones with questions that were renamed later ------

def test_every_catalogue_version_opens(fx, client_for):
    from datarequests.models import QuestionCatalogue

    group = fx.groups["northwind"]
    for item in QuestionCatalogue.objects.all():
        url = reverse("administration:catalogue_version", args=[group.id, item.version])
        assert client_for(fx.users["admin"]).get(url).status_code == 200, item.version
