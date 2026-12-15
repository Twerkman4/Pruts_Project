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
