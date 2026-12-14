"""One period context in the top bar for all modules (SPEC 8, tasks/step-18-context.md)."""

from datetime import date

import pytest
from django.urls import reverse

from access import policy
from tenancy.models import PeriodStatus, ReportingPeriod


@pytest.fixture
def old_period(fx):
    group = fx.groups["northwind"]
    return ReportingPeriod.objects.create(group=group, name="FY2025", start_date=date(2025, 1, 1), end_date=date(2025, 12, 31),
                                          status=PeriodStatus.CLOSED, esrs_version="Delegated Regulation (EU) 2026/1563")


def _choose(client, group, period, next_url="/"):
    return client.post(reverse("core:select_period"), {"group": group.id, "period": period.id, "next": next_url})


def test_default_is_the_newest_open_period(fx, old_period):
    assert policy.current_period(fx.groups["northwind"]) == fx.periods[("northwind", "fy2026")]


def test_chosen_period_holds_in_every_module(fx, client_for, old_period):
    group = fx.groups["northwind"]
    client = client_for(fx.users["admin"])
    assert _choose(client, group, old_period).status_code == 302
    for url in [reverse("calculations:overview", args=[group.id]), reverse("materiality:overview", args=[group.id]),
                reverse("disclosures:overview", args=[group.id]), reverse("esrs:overview", args=[group.id])]:
        page = client.get(url).content.decode()
        assert '<option value="%d" selected>FY2025' % old_period.id in page, url


def test_closed_period_is_read_only(fx, client_for, old_period):
    group = fx.groups["northwind"]
    client = client_for(fx.users["admin"])
    _choose(client, group, old_period)
    assert client.post(reverse("calculations:start", args=[group.id])).status_code in (302, 403)
    from calculations.models import CalculationRun

    assert not CalculationRun.objects.filter(period=old_period).exists()


def test_entity_user_can_choose_a_period_of_its_own_group(fx, client_for, old_period):
    client = client_for(fx.users["user_a"])
    assert _choose(client, fx.groups["northwind"], old_period).status_code == 302
    page = client.get(reverse("submissions:entity_detail", args=[fx.entities["A"].id])).content.decode()
    assert '<option value="%d" selected>FY2025' % old_period.id in page


def test_no_choice_in_a_group_without_a_role(fx, client_for):
    other = fx.groups["othergroup"]
    period = other.periods.first()
    assert _choose(client_for(fx.users["user_a"]), other, period).status_code == 403


def test_period_of_another_group_is_refused(fx, client_for):
    other_period = fx.groups["othergroup"].periods.first()
    assert _choose(client_for(fx.users["admin"]), fx.groups["northwind"], other_period).status_code == 404


def test_draft_period_cannot_be_chosen(fx, client_for):
    group = fx.groups["northwind"]
    draft = ReportingPeriod.objects.create(group=group, name="FY2027", start_date=date(2027, 1, 1), end_date=date(2027, 12, 31),
                                           status=PeriodStatus.DRAFT, esrs_version="x")
    assert _choose(client_for(fx.users["admin"]), group, draft).status_code == 404


def test_choice_needs_post_and_a_safe_next(fx, client_for, old_period):
    client = client_for(fx.users["admin"])
    assert client.get(reverse("core:select_period")).status_code == 405
    assert _choose(client, fx.groups["northwind"], old_period, "https://evil.example/").url == reverse("core:home")


def test_top_bar_shows_scenario_actual(fx, client_for):
    page = client_for(fx.users["admin"]).get(reverse("calculations:overview", args=[fx.groups["northwind"].id])).content.decode()
    assert 'title="Scenario">Actual</span>' in page  # a chip in the context block since step 51
