"""Consolidation logic per account like OneStream (step 48, SPEC 5.1): the account catalogue, the dimension
constraints, the Top member per UD, the five consolidation columns, ratios calculated again at each node and the Flow of
the permanent employees. Expected values are the hand calculations of the step 27 fixture (own workforce)."""

from decimal import Decimal

import pytest
from django.urls import reverse

from esrs import catalogue
from facts import account_catalogue as ac
from facts import dimensions as dim
from facts import hierarchy, mapping, services
from facts.consolidation import node_ratios
from facts.services import Fact
from tests.test_workforce import answers, group, period, request_, users  # noqa: F401 (shared scenario)


def test_account_types_follow_the_official_data_type(db):
    assert ac.config("ESRS26_S1-5_03").account_type == ac.STOCK
    assert ac.config("ESRS26_S1-5_06").account_type == ac.RATIO  # percent
    assert ac.config("ESRS26_S1-12_02").account_type == ac.RATIO  # an average (fixed exception)
    assert ac.config("ESRS26_E1-8_01").account_type == ac.FLOW
    text = ac.config("ESRS26_S1-5_07")
    assert text.account_type == ac.TEXT and not text.is_consolidated
    assert ac.config("ESRS26_G1-5_01").fx_rate == ac.AVERAGE
    assert ac.config("ESRS26_E1-11_01").fx_rate == ac.CLOSING  # carrying amount of assets: a balance
    assert ac.config("ESRS26_E1-8_01").fx_rate is None
    assert not any(ac.config(d["id"]).is_intercompany for d in catalogue.load().datapoints)


def test_every_account_has_existing_branches(db):
    for d in catalogue.load().datapoints:
        for ud, branch in ac.config(d["id"]).dimensions.items():
            members = ac.branch_members(ud, branch)
            assert members == ac.OPEN or members <= dim.MEMBERS[ud] | set(mapping.HAZARD_CLASSES), (d["id"], ud, branch)


def test_every_dimension_of_a_question_is_allowed_on_its_account(db):
    for key, uds in mapping.QUESTION_KIND_DIMENSIONS.items():
        datapoints = {mapping.QUESTION_DATAPOINT.get(key)} | {d for (k, _), d in mapping.QUESTION_KIND_DATAPOINT.items() if k == key}
        if key == "E2_1":
            datapoints |= set(mapping.POLLUTANT_MEDIUM_DATAPOINT.values())
        for datapoint in datapoints - {None}:
            for ud in uds:
                assert ud in ac.config(datapoint).dimensions, (key, datapoint, ud)


def test_facts_respect_the_constraints(fx, group, period, answers):  # noqa: F811
    assert ac.violations(services.facts(fx.users["admin"], group, period)) == []
    wrong = Fact(entity="A", parent="Group", period="FY2026", datapoint="ESRS26_S1-5_03", unit="persons",
                 origin="measured", line="ANS-1", amount=Decimal("1"), ud={"ud4": "scope1", "ud1": "male"})
    assert ac.violations([wrong]) == [("ANS-1", "ud4", "scope1")]


def _flow(rows, account="ESRS26_S1-5_03"):
    header = next(r for r in rows if r.key.endswith(f"/{account}|persons|flow"))
    return {r.key.rsplit("-", 1)[-1]: r.amount for r in rows if r.parent == header.key}


def test_flow_of_permanent_employees(fx, group, period, answers):  # noqa: F811
    facts = services.facts(fx.users["admin"], group, period)
    # by hand: opening 58 + 44 = 102, leavers 4 + 6 = 10, closing 62 + 46 = 108, other movements 108 - 102 + 10 = 16
    flow = _flow(hierarchy.build(facts, "S1"))
    assert flow == {"opening": 102, "other_movements": 16, "leavers": -10, "closing": 108}
    assert flow["opening"] + flow["other_movements"] + flow["leavers"] == flow["closing"]
    a = _flow(hierarchy.build([f for f in facts if f.entity == fx.entities["A"].name], "S1"))
    assert a == {"opening": 58, "other_movements": 8, "leavers": -4, "closing": 62}  # 62 - 58 + 4


def test_no_flow_when_an_entity_gave_no_leavers(fx, group, period, answers):  # noqa: F811
    facts = [f for f in services.facts(fx.users["admin"], group, period)
             if not (f.method == "S1_4" and f.entity == fx.entities["B"].name)]
    assert not any(r.key.endswith("|flow") for r in hierarchy.build(facts, "S1"))


def test_ratios_are_calculated_again_at_the_node(fx, group, period, answers):  # noqa: F811
    facts = services.facts(fx.users["admin"], group, period)
    rows = hierarchy.build(facts, "S1", ratios=node_ratios(period, list(group.entities.all())))
    turnover = next(r for r in rows if r.key.endswith("/ESRS26_S1-5_06|percent"))
    assert turnover.amount == Decimal("9.5")  # (4 + 6) / (60 + 45) x 100, not the average of 6.7 and 13.3
    assert turnover.value.ratio and turnover.value.local is None  # two entities: no single local value
    bargaining = next(r for r in rows if r.key.endswith("/ESRS26_S1-7_01|percent"))
    assert bargaining.amount == Decimal("87.5")  # 105 / 120
    inputs = {r.label: r.amount for r in rows if r.parent == turnover.key and r.kind == "input"}
    assert inputs == {"Input: Permanent employees at the start of the period": Decimal("102"),
                      "Input: Permanent employees who left": Decimal("10")}  # per kind, never 112
    b = fx.entities["B"]
    one = hierarchy.build([f for f in facts if f.entity == b.name], "S1", ratios=node_ratios(period, [b]))
    assert next(r for r in one if r.key.endswith("/ESRS26_S1-5_06|percent")).amount == Decimal("13.3")


def test_top_member_per_ud_adds_up_the_allowed_branch(fx, group, period, answers):  # noqa: F811
    rows = hierarchy.build(services.facts(fx.users["admin"], group, period), "S1")
    permanent = next(r for r in rows if r.key.endswith("/ESRS26_S1-5_03|persons"))
    top = next(r for r in rows if r.key == f"{permanent.key}|ud1")
    assert top.label == "Top UD1 Gender / Energy carrier" and top.amount == Decimal("108")
    assert not any(r.key.startswith(f"{permanent.key}|ud4") for r in rows)  # UD4 is not allowed on S1


def _columns(page, suffix):
    cells = next(r["columns"] for r in page.context["rows"] if r["r"].key.endswith(suffix))
    return [c.replace(",", ".") for c in cells]  # the user's notation may use a decimal comma


def test_page_shows_the_consolidation_columns(fx, client_for, group, period, answers):  # noqa: F811
    url = reverse("facts:accounts", args=[group.id])
    page = client_for(fx.users["admin"]).get(f"{url}?theme=S1")
    html = page.content.decode()
    for text in ("Local", "Translated (EUR)", "Share", "Elimination", "Consolidated", "Opening balance"):
        assert text in html
    assert _columns(page, "/ESRS26_S1-5_03|persons") == ["108", "108", "108", "0", "108"]
    assert _columns(page, "/ESRS26_S1-5_06|percent") == ["–", "", "", "", "9.5"]
    one = client_for(fx.users["admin"]).get(f"{url}?theme=S1&scope=e{fx.entities['B'].id}")
    assert _columns(one, "/ESRS26_S1-5_06|percent") == ["13.3", "", "", "", "13.3"]  # entity B only
    assert _columns(one, "/ESRS26_S1-5_03|persons")[0] == "46"


@pytest.mark.parametrize("user", ["user_a", "user_b", "other_admin"])
def test_entity_users_and_other_groups_get_403(fx, client_for, group, period, answers, user):  # noqa: F811
    assert client_for(fx.users[user]).get(reverse("facts:accounts", args=[group.id])).status_code in (403, 404)


# Step 49: the consolidation columns in the Excel export of the group (SPEC 5.7) -----------------------------------

def _sheet(fx, client_for, group, query=""):
    from io import BytesIO

    from openpyxl import load_workbook

    response = client_for(fx.users["admin"]).get(reverse("facts:group_export_xlsx", args=[group.id]) + query)
    assert response.status_code == 200
    return load_workbook(BytesIO(response.content))["Accounts and dimensions"]


def _excel_row(sheet, node, account):
    for row in sheet.iter_rows(min_row=3, values_only=True):
        if row[0].strip() == node and row[2].strip() == account:
            return list(row[3:])
    raise AssertionError((node, account))


def test_excel_has_the_consolidation_columns_per_node(fx, client_for, group, period, answers):  # noqa: F811
    sheet = _sheet(fx, client_for, group)
    assert [c.value for c in sheet[2]] == ["Entity", "Topic", "Account", "Unit", "Local", "Local unit",
                                          "Translated (EUR)", "Share", "Elimination", "Consolidated"]
    permanent = catalogue.load().datapoint("ESRS26_S1-5_03")["name"]
    turnover = catalogue.load().datapoint("ESRS26_S1-5_06")["name"]
    # the same hand values as the page: 62 + 46 = 108 permanent employees, turnover (4 + 6) / (60 + 45) = 9.5%
    assert _excel_row(sheet, group.cons_name, permanent) == ["persons", 108, "persons", 108, 108, 0, 108]
    assert _excel_row(sheet, group.cons_name, turnover) == ["percent", None, None, None, None, None, Decimal("9.5")]
    b = fx.entities["B"].name
    assert _excel_row(sheet, b, permanent)[:2] == ["persons", 46]
    assert Decimal(str(_excel_row(sheet, b, turnover)[-1])) == Decimal("13.3")  # Excel stores a float
    assert _excel_row(sheet, group.cons_name, "Opening balance") == ["persons", 102, "persons", 102, 102, 0, 102]


def test_excel_theme_filter_keeps_only_that_topic(fx, client_for, group, period, answers):  # noqa: F811
    sheet = _sheet(fx, client_for, group, "?theme=S1")
    assert {r[1] for r in sheet.iter_rows(min_row=3, values_only=True)} == {"Own workforce (S1)"}
