"""Account and dimension trees like OneStream (step 47, SPEC 5.1). Parents are the sums of their children; every UD
has a tree with totals; only summable facts add up. Hand sums from the step 24 (waste) and step 27 (workforce)
fixtures."""

import json
from decimal import Decimal
from pathlib import Path

import pytest
from django.urls import reverse

from facts import hierarchy
from facts.services import Fact
from tests.test_workforce import answers, group, period, request_, users  # noqa: F401 (shared scenario)

FIXTURES = Path(__file__).parent / "fixtures"
WASTE = json.loads((FIXTURES / "step24_waste.json").read_text(encoding="utf-8"))


def _waste_facts(entity="A"):
    out = []
    for n, a in enumerate(x for x in WASTE["answers"] if x["q"] == "E5_1" and x["entity"] == entity):
        hazard, treatment = a["kind"].split(".")
        out.append(Fact(entity=entity, parent="Group", period="FY2026", datapoint="ESRS26_E5-5_06", unit="tonnes",
                        origin="measured", line=f"ANS-{n}", amount=Decimal(a["value"]),
                        ud={"ud2": hazard, "ud7": treatment, "ud5": "consolidated_group"}))
    return out


def _amounts(rows):
    return {r.key.split("-", 1)[-1] if r.kind == "member" else r.key: r.amount for r in rows}


def test_waste_treatment_groups_match_the_hand_sums(db):
    rows = hierarchy.build(_waste_facts(), "E5")
    members = {r.key.rsplit("-", 1)[-1]: r.amount for r in rows if r.kind == "member"}
    # entity A, by hand: diverted = 0 + 2.5 + 1 + 1.5 + 40 + 6; directed = 3.5 + 0 + 0 + 10 + 25 + 0; unknown = 0 + 3
    assert members["diverted"] == Decimal("51") and members["directed"] == Decimal("38.5") and members["unknown"] == 3
    assert members["total_treatment"] == Decimal("92.5")
    assert members["total_hazardousness"] == Decimal("92.5") and members["hazardous"] == Decimal("7")
    account = next(r for r in rows if r.kind == "account")
    assert account.amount == Decimal("92.5") and account.label == "Total weight of waste generated"
    assert rows[0].kind == "requirement" and rows[0].label.startswith("E5-5")


def test_parent_rows_come_before_their_children(db):
    rows = hierarchy.build(_waste_facts(), "E5")
    seen = {""}
    for r in rows:
        assert r.parent in seen
        seen.add(r.key)


def test_shares_are_not_added_up(db):
    facts = [Fact(entity=e, parent="Group", period="FY2026", datapoint="ESRS26_S1-5_06", unit="percent", origin="calculated",
                  line=f"WFC-{e}-turnover-all", amount=Decimal(v), ud={"ud5": "consolidated_group"}) for e, v in (("A", "6.7"), ("B", "13.3"))]
    rows = hierarchy.build(facts, "S1")
    assert next(r for r in rows if r.kind == "account").amount is None  # two shares: no sum
    rows = hierarchy.build(facts[:1], "S1")
    assert next(r for r in rows if r.kind == "account").amount == Decimal("6.7")  # one entity: its own value


def test_employees_roll_up_by_contract_and_gender(fx, group, period, answers):  # noqa: F811
    from facts import services

    rows = hierarchy.build(services.facts(fx.users["admin"], group, period), "S1")
    total = next(r for r in rows if r.key.endswith("/ESRS26_S1-5_01|persons"))
    # by hand (step 27 fixture): permanent 62 + 46 = 108, temporary 8 + 4 = 12, together 120
    children = {r.label: r.amount for r in rows if r.parent == total.key and r.kind == "account"}
    assert children == {"Total number of permanent employees (head count / full-time equivalent)": Decimal("108"),
                        "Total number of temporary (head count / full-time equivalent)": Decimal("12")}
    assert total.amount == Decimal("120")
    permanent = next(r for r in rows if r.parent == total.key and "permanent" in r.label)
    genders = {r.key.rsplit("-", 1)[-1]: r.amount for r in rows if r.key.startswith(permanent.key + "|ud1")}
    assert genders["male"] == Decimal("70") and genders["total_gender"] == Decimal("108")  # 40 + 30 male


def test_page_rights_and_nodes(fx, client_for, group, period, answers):  # noqa: F811
    url = reverse("facts:accounts", args=[group.id])
    page = client_for(fx.users["admin"]).get(f"{url}?theme=S1")
    assert page.status_code == 200 and "Total gender" in page.content.decode()
    one = client_for(fx.users["admin"]).get(f"{url}?theme=S1&scope=e{fx.entities['B'].id}")
    total = next(r["r"] for r in one.context["rows"] if r["r"].key.endswith("/ESRS26_S1-5_01|persons"))
    assert total.amount == Decimal("50")  # entity B only: 46 + 4
    for user in ("reviewer", "auditor"):
        assert client_for(fx.users[user]).get(url).status_code == 200
    for user in ("user_a", "other_admin"):
        assert client_for(fx.users[user]).get(url).status_code in (403, 404)
