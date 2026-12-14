"""The administration area (SPEC 8, step 40): who may open it, its own menu, the group settings and the read-only
overviews."""

import pytest
from django.urls import reverse

from access.policy import Action, decide
from audit.models import AuditLogEntry
from core.texts import t
from review.models import PeriodApproval
from tenancy.models import ReportingGroup
from tests.test_calculations import period, request_  # noqa: F401  (pytest fixtures)

ROLES = ["admin", "reviewer", "auditor", "manager_a", "user_a", "manager_b", "user_b", "other_admin"]
ADMIN_PAGES = ["group_settings", "dimensions", "roles", "catalogue", "datapoints", "lists"]


def _url(name, group, *args):
    return reverse(f"administration:{name}", args=[group.id, *args])


def _approve_a_period(fx, data_request):
    """Writes an approval row directly: the full review flow is tested in test_review."""
    from calculations.models import CalculationRun

    admin, period = fx.users["admin"], data_request.period
    run = CalculationRun.objects.create(group=period.group, period=period, data_request=data_request, libraries=[], started_by=admin)
    return PeriodApproval.objects.create(period=period, run=run, totals={}, approved_by=admin)


@pytest.mark.parametrize("role", ROLES)
def test_only_the_group_admin_opens_the_pages(fx, client_for, role):
    group = fx.groups["northwind"]
    client = client_for(fx.users[role])
    for name in ADMIN_PAGES:
        status = client.get(_url(name, group)).status_code
        assert (status == 200) == (role == "admin"), (name, status)
    home = client.get(_url("home", group)).status_code
    assert (home == 200) == (role in {"admin", "auditor"}), home


def test_catalogue_version_page_is_admin_only(fx, client_for):
    from datarequests.models import QuestionCatalogue

    group, version = fx.groups["northwind"], QuestionCatalogue.objects.order_by("-id").first().version
    url = _url("catalogue_version", group, version)
    page = client_for(fx.users["admin"]).get(url)
    assert page.status_code == 200 and "E1_1" in page.content.decode()
    assert client_for(fx.users["reviewer"]).get(url).status_code == 403
    assert client_for(fx.users["manager_a"]).get(url).status_code == 403


def test_the_auditor_sees_only_the_audit_log(fx, client_for):
    group = fx.groups["northwind"]
    page = client_for(fx.users["auditor"]).get(_url("home", group)).content.decode()
    assert reverse("audit:audit_log", args=[group.id]) in page
    assert reverse("tenancy:user_list", args=[group.id]) not in page
    assert _url("group_settings", group) not in page


def test_area_has_its_own_menu_in_four_blocks(fx, client_for):
    group = fx.groups["northwind"]
    client = client_for(fx.users["admin"])
    for url in [_url("home", group), reverse("tenancy:user_list", args=[group.id]), reverse("audit:audit_log", args=[group.id])]:
        page = client.get(url).content.decode()
        nav = page[page.index('class="sidenav"'):page.index("</nav>")]
        order = [nav.index(x) for x in ("Dimensions", "Security", "Application settings", "Metadata")]
        assert order == sorted(order), url
        assert "Climate change" not in nav, url  # the reporting menu is not shown in the area
        assert "Back to reporting" in page


def test_reporting_menu_has_one_link_to_the_area(fx, client_for):
    group = fx.groups["northwind"]
    page = client_for(fx.users["admin"]).get(reverse("esrs:overview", args=[group.id])).content.decode()
    nav = page[page.index('class="sidenav"'):page.index("</nav>")]
    assert _url("home", group) in nav
    assert reverse("tenancy:user_list", args=[group.id]) not in nav
    page = client_for(fx.users["reviewer"]).get(reverse("esrs:overview", args=[group.id])).content.decode()
    assert _url("home", group) not in page


def test_admin_changes_group_settings_and_it_is_logged(fx, client_for):
    group = fx.groups["northwind"]
    old_currency = group.reporting_currency
    r = client_for(fx.users["admin"]).post(_url("group_settings", group), {
        "name": group.name, "country": "DE", "reporting_currency": "USD", "consolidation_approach": "operational_control"})
    assert r.status_code == 302
    group.refresh_from_db()
    assert (group.country, group.reporting_currency, group.consolidation_approach) == ("DE", "USD", "operational_control")
    entry = AuditLogEntry.objects.filter(object_type="tenancy.ReportingGroup", object_id=str(group.id)).latest("id")
    assert entry.old_value["reporting_currency"] == old_currency and entry.new_value["reporting_currency"] == "USD"
    assert entry.actor == fx.users["admin"]


def test_invalid_codes_are_refused(fx, client_for):
    group = fx.groups["northwind"]
    page = client_for(fx.users["admin"]).post(_url("group_settings", group), {
        "name": group.name, "country": "XX", "reporting_currency": "ABC", "consolidation_approach": "equity_share"}).content.decode()
    assert t("form.error.country") in page and t("form.error.currency") in page  # drop-down lists since step 51
    assert ReportingGroup.objects.get(pk=group.pk).consolidation_approach == group.consolidation_approach


@pytest.mark.parametrize("role", ["reviewer", "auditor", "manager_a", "user_a", "other_admin"])
def test_others_cannot_change_group_settings(fx, client_for, role):
    group = fx.groups["northwind"]
    r = client_for(fx.users[role]).post(_url("group_settings", group), {
        "name": "Changed", "country": "DE", "reporting_currency": "USD", "consolidation_approach": "equity_share"})
    assert r.status_code in (403, 404)
    assert ReportingGroup.objects.get(pk=group.pk).name == group.name


def test_group_settings_are_fixed_after_an_approved_period(fx, client_for, request_):  # noqa: F811
    group = fx.groups["northwind"]
    assert decide(fx.users["admin"], Action.MANAGE_GROUP_SETTINGS, group)
    _approve_a_period(fx, request_)
    decision = decide(fx.users["admin"], Action.MANAGE_GROUP_SETTINGS, group)
    assert not decision and decision.reason == "access.group_settings_locked"
    client = client_for(fx.users["admin"])
    page = client.get(_url("group_settings", group)).content.decode()
    assert "cannot change after a period is approved" in page and "disabled" in page
    r = client.post(_url("group_settings", group), {
        "name": group.name, "country": "DE", "reporting_currency": "USD", "consolidation_approach": "equity_share"})
    assert r.status_code == 403
    assert ReportingGroup.objects.get(pk=group.pk).reporting_currency == group.reporting_currency


def test_overviews_show_the_reference_data(fx, client_for):
    group = fx.groups["northwind"]
    client = client_for(fx.users["admin"])
    page = client.get(_url("dimensions", group)).content.decode()
    assert "UD8" in page and "scope2_market" in page and "Actual" in page
    page = client.get(_url("roles", group)).content.decode()
    assert "Group admin" in page and "Fill in only the assigned questions" in page
    page = client.get(_url("datapoints", group) + "?topic=E1").content.decode()
    assert "ESRS26_E1-6_02" in page
    assert client.get(_url("datapoints", group) + "?topic=NOPE").status_code == 404
    page = client.get(_url("lists", group)).content.decode()
    assert reverse("scope3:overview", args=[group.id]) in page and "Supplier categories" in page
    # read only: the overviews accept no changes
    for name in ["dimensions", "roles", "catalogue", "datapoints", "lists"]:
        assert "<form method=\"post\"" not in client.get(_url(name, group)).content.decode().split('class="content"')[-1]
