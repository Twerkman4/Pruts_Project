"""Data quality overview (SPEC 5.4, tasks/step-37-data-quality.md)."""

from decimal import Decimal

import pytest
from django.urls import reverse

from datarequests.models import Answer
from review import quality
from tests.test_calculations import answered, period, request_  # noqa: F401 (shared scenario fixtures)
from tests.test_scope3 import amounts, group, run, short_list  # noqa: F401


def _url(fx):
    return reverse("review:quality", args=[fx.groups["northwind"].id])


def test_share_is_rounded_half_up():
    assert quality.share(1, 3) == Decimal("33.3")
    assert quality.share(2, 3) == Decimal("66.7")
    assert quality.share(1, 8) == Decimal("12.5")
    assert quality.share(0, 0) is None


def test_counts_match_the_answers(fx, answered):
    rows = quality.answers_by_entity(answered, [fx.entities["A"]])
    answers = Answer.objects.filter(entity=fx.entities["A"])
    counts = rows[0]["all"]
    assert counts["total"] == answers.count()
    for label in quality.LABELS:
        n = answers.filter(label=label).count()
        assert counts[label]["count"] == n
        assert counts[label]["share"] == (Decimal(n) * 100 / answers.count()).quantize(Decimal("0.1"), rounding="ROUND_HALF_UP")
    assert sum(c["total"] for _, c in rows[0]["themes"]) == answers.count()


def test_spend_based_share_matches_the_run(fx, run):
    result = quality.spend_based_share(run, fx.entities["A"])
    scope3 = [r for r in run.emissions.filter(entity=fx.entities["A"], scope=3) if r.kg_co2e is not None]
    spend = sum(r.kg_co2e for r in scope3 if r.spend_line_id)
    assert result["spend_kg"] == spend and result["total_kg"] == sum(r.kg_co2e for r in scope3)
    assert Decimal(0) < result["share"] < Decimal(100)  # the scenario has spend lines and category 3


@pytest.mark.parametrize("role", ["admin", "reviewer", "auditor"])
def test_group_roles_see_the_page(fx, client_for, answered, role):
    page = client_for(fx.users[role]).get(_url(fx)).content.decode()
    assert "Data quality" in page and fx.entities["A"].name in page and fx.entities["B"].name in page


@pytest.mark.parametrize("role", ["user_a", "manager_a", "other_admin"])
def test_entity_users_do_not_see_the_page(fx, client_for, answered, role):
    assert client_for(fx.users[role]).get(_url(fx)).status_code in (403, 404)
