"""One status model and 'empty is never 0' (SPEC 5.7, tasks/step-19-status-empty-not-zero.md)."""

import pytest
from django.urls import reverse

from core.status import Lifecycle, badge_class, entity_lifecycle
from submissions.services import submit_entity
from tests.test_calculations import answered, period, request_, run  # noqa: F401 (shared scenario)
from tests.test_datarequests import answer_everything, media, request_a, site_a  # noqa: F401
from tests.test_datarequests import period as dr_period  # noqa: F401


def test_lifecycle_goes_from_draft_to_validated_to_submitted(fx, request_a, site_a, media):  # noqa: F811
    entity = fx.entities["A"]
    assert entity_lifecycle(entity, request_a.period) == Lifecycle.DRAFT
    answer_everything(fx, request_a, entity, fx.users["user_a"], site_a)
    assert entity_lifecycle(entity, request_a.period) == Lifecycle.VALIDATED
    submit_entity(fx.users["manager_a"], entity, "E1")
    assert entity_lifecycle(entity, request_a.period) == Lifecycle.SUBMITTED


def test_entity_page_shows_the_lifecycle_badge(fx, client_for, request_a, site_a):  # noqa: F811
    page = client_for(fx.users["user_a"]).get(reverse("submissions:entity_detail", args=[fx.entities["A"].id])).content.decode()
    assert '<span class="badge ">Draft</span>' in page and "an empty field does not" in page


@pytest.mark.parametrize("status, kind, expected", [
    ("validated", "", "ok"), ("submitted", "", "locked"), ("draft", "", ""), ("open", "period", "ok"),
    ("closed", "period", "locked"), ("open", "comment", "warn"), ("closed", "comment", "ok"), ("unknown", "", ""),
])
def test_one_badge_mapping(status, kind, expected):
    assert badge_class(status, kind) == expected


def test_total_without_delivered_lines_is_a_dash_not_0(fx, client_for, run):  # noqa: F811
    """Entity B has gas without a factor: its scope 1 is not delivered, so it is not shown as 0."""
    page = client_for(fx.users["user_b"]).get(reverse("calculations:entity", args=[fx.entities["B"].id])).content.decode()
    assert "<td>–</td>" in page and "it is not 0" in page


def test_explicit_0_is_a_delivered_total(fx, run):  # noqa: F811
    """An ok line of 0 kg counts as a delivered line; an open line does not."""
    from decimal import Decimal

    from calculations import services

    rows = list(run.emissions.filter(entity=fx.entities["A"], status="ok", scope=1))
    assert rows
    zero = rows[0]
    zero.kg_co2e = Decimal("0")
    s = services.summary([zero])
    assert s["tonnes"]["scope1"] == 0 and s["lines"]["scope1"] == 1 and s["missing"] == 0
    zero.status = "missing_factor"
    s = services.summary([zero])
    assert s["lines"]["scope1"] == 0 and s["missing"] == 1
