"""Step 66: at most two periods of a group open at the same time (SPEC 5.11). Rights and locks stay per period."""

from datetime import date

import pytest
from django.urls import reverse

from access.policy import AccessDenied
from audit.models import AuditAction, AuditLogEntry
from datarequests import services as dr
from datarequests.models import Answer
from tenancy import services as tenancy
from tenancy.models import ReportingPeriod
from tests.test_datarequests import DEADLINE, approved_dma


def _period(fx, name, year, status="draft"):
    return ReportingPeriod.objects.create(group=fx.groups["northwind"], name=name, start_date=date(year, 1, 1),
                                          end_date=date(year, 12, 31), status=status,
                                          esrs_version="Delegated Regulation (EU) 2026/1563")


@pytest.fixture
def fy2026(fx):
    return fx.periods[("northwind", "fy2026")]


@pytest.fixture
def fy2025(fx):
    return _period(fx, "FY2025", 2025)


def test_a_second_period_can_be_opened(fx, fy2026, fy2025):
    tenancy.set_period_status(fx.users["admin"], fy2025, "open")
    fy2025.refresh_from_db()
    assert fy2025.status == "open" and fy2026.status == "open"


def test_a_third_open_period_is_refused(fx, fy2026, fy2025):
    tenancy.set_period_status(fx.users["admin"], fy2025, "open")
    fy2024 = _period(fx, "FY2024", 2024)
    with pytest.raises(tenancy.PeriodRuleError) as exc:
        tenancy.set_period_status(fx.users["admin"], fy2024, "open")
    assert str(exc.value) == "period.error.max_open"
    fy2024.refresh_from_db()
    assert fy2024.status == "draft"


def test_third_open_over_http_shows_the_message(fx, client_for, fy2026, fy2025):
    client, group = client_for(fx.users["admin"]), fx.groups["northwind"]
    client.post(reverse("tenancy:period_status", args=[group.id, fy2025.id]), {"status": "open"})
    fy2024 = _period(fx, "FY2024", 2024)
    page = client.post(reverse("tenancy:period_status", args=[group.id, fy2024.id]), {"status": "open"}, follow=True)
    assert "Two periods are already open" in page.content.decode()
    fy2024.refresh_from_db()
    assert fy2024.status == "draft"


def test_only_the_group_admin_opens_a_period(fx, fy2025):
    for key in ["reviewer", "manager_a", "user_a"]:
        with pytest.raises(AccessDenied):
            tenancy.set_period_status(fx.users[key], fy2025, "open")


def test_opening_is_in_the_audit_trail(fx, fy2025):
    tenancy.set_period_status(fx.users["admin"], fy2025, "open")
    entry = AuditLogEntry.objects.filter(object_type="tenancy.ReportingPeriod", object_id=str(fy2025.id),
                                         action=AuditAction.UPDATE).latest("id")
    assert entry.old_value["status"] == "draft" and entry.new_value["status"] == "open"


def test_top_bar_marks_two_open_periods(fx, client_for, fy2025):
    client = client_for(fx.users["user_a"])
    page = client.get(reverse("core:home"), follow=True).content.decode()
    assert "two-open" not in page
    tenancy.set_period_status(fx.users["admin"], fy2025, "open")
    page = client.get(reverse("core:home"), follow=True).content.decode()
    assert 'class="two-open"' in page and "Two periods are open" in page


@pytest.fixture
def two_requests(fx, fy2026, fy2025):
    tenancy.set_period_status(fx.users["admin"], fy2025, "open")
    out = {}
    for period in (fy2026, fy2025):
        approved_dma(fx, period, ("E1.1", "E1.3"))
        out[period.name] = dr.start_request(fx.users["admin"], fx.groups["northwind"], period, DEADLINE)
    return out


def _rq(request):
    return request.requested_questions.filter(question__level="entity", question__answer_type="number").first()


def test_entity_enters_data_in_both_open_periods(fx, two_requests):
    entity, user = fx.entities["A"], fx.users["user_a"]
    for request in two_requests.values():
        rq = _rq(request)
        kind = rq.question.kind_keys[0] if rq.question.kind_keys else ""
        dr.save_answer(user, entity, rq, kind=kind, value="10")
    assert Answer.objects.filter(entity=entity).values("requested_question__request__period").distinct().count() == 2


def test_other_entity_stays_out_in_the_older_period(fx, two_requests):
    rq = _rq(two_requests["FY2025"])
    kind = rq.question.kind_keys[0] if rq.question.kind_keys else ""
    with pytest.raises(AccessDenied):
        dr.save_answer(fx.users["user_b"], fx.entities["A"], rq, kind=kind, value="10")


def test_closing_one_period_locks_only_that_period(fx, two_requests, fy2025):
    tenancy.set_period_status(fx.users["admin"], fy2025, "closed")
    entity, user = fx.entities["A"], fx.users["user_a"]
    old, new = _rq(two_requests["FY2025"]), _rq(two_requests["FY2026"])
    kind = old.question.kind_keys[0] if old.question.kind_keys else ""
    with pytest.raises(AccessDenied):
        dr.save_answer(user, entity, old, kind=kind, value="10")
    dr.save_answer(user, entity, new, kind=kind, value="10")
