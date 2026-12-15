"""Own workforce, ESRS S1-5 to S1-7 (step 27, tasks/step-27-own-workforce.md). Expected values are calculated by hand
in the fixture. Counts per entity only, never data of a person (SPEC 8)."""

import json
from decimal import Decimal
from pathlib import Path

import pytest
from django.urls import reverse

from calculations import workforce
from datarequests import grid
from datarequests import services as dr
from datarequests.models import QuestionCatalogue
from disclosures import services, structure
from esrs.catalogue import load, where_in_tool
from facts import dimensions as dim
from facts import mapping
from facts import services as facts
from tests.test_datarequests import DEADLINE, approved_dma

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "step27_workforce.json").read_text(encoding="utf-8"))
EXPECTED = FIXTURE["expected"]
KEYS = ["S1_1", "S1_2", "S1_3", "S1_4", "S1_5", "S1_6", "S1_7"]
ALL_S1 = ("S1.1", "S1.2", "S1.3", "S1.4", "S1.5", "S1.6")
METRICS = ["employees", "permanent", "temporary", "non_guaranteed", "turnover", "bargaining", "representatives"]


@pytest.fixture
def period(fx):
    return fx.periods[("northwind", "fy2026")]


@pytest.fixture
def group(fx):
    return fx.groups["northwind"]


@pytest.fixture
def request_(fx, group, period):
    approved_dma(fx, period, ("E1.1", "S1.2"))
    return dr.start_request(fx.users["admin"], group, period, DEADLINE)


@pytest.fixture
def users(fx):
    return {"A": fx.users["user_a"], "B": fx.users["user_b"]}


def _save(fx, request, users, rows):
    for a in rows:
        rq = request.requested_questions.get(question__key=a["q"])
        dr.save_answer(users[a["entity"]], fx.entities[a["entity"]], rq, kind=a.get("kind", ""), value=a["value"])


@pytest.fixture
def answers(fx, request_, users):
    _save(fx, request_, users, FIXTURE["answers"])
    return request_


def _switch_on_non_employees(fx, group, period):
    section = services.start_section(fx.users["admin"], group, period, "S1")
    return services.set_switch(fx.users["admin"], section, structure.NON_EMPLOYEES, True)


def _summary(t_):
    return {"employees": t_.employees, "permanent": t_.headcount(contract="permanent"), "temporary": t_.headcount(contract="temporary"),
            "non_guaranteed": t_.non_guaranteed, "turnover": t_.turnover, "bargaining": t_.bargaining,
            "representatives": t_.representatives}


def _expected(key):
    return {m: Decimal(EXPECTED[key][m]) for m in METRICS}


# Catalogue -----------------------------------------------------------------------------------------------------------

def test_catalogue_v7_adds_the_workforce_questions(db):
    v6, v7 = (QuestionCatalogue.objects.get(version=v) for v in ("v6", "v7"))
    assert list(v7.questions.values_list("key", flat=True)) == list(v6.questions.values_list("key", flat=True)) + KEYS
    q1 = v7.questions.get(key="S1_1")
    assert (q1.level, q1.unit, q1.esrs_references, q1.evidence_required) == ("entity", "persons", ["S1-5"], False)
    assert q1.sub_topic_codes == list(ALL_S1)
    assert q1.kind_keys == [f"{g}.{c}" for g in workforce.GENDERS for c in workforce.CONTRACTS]
    assert {k["unit"] for k in q1.kinds} == {"persons"}
    for key in ("S1_6", "S1_7"):
        assert v7.questions.get(key=key).sub_topic_codes == ["S1.2"]
    assert v7.questions.get(key="S1_5").esrs_references == ["S1-6"]


def test_s1_questions_only_when_own_workforce_is_material(fx, period, group):
    approved_dma(fx, period, ("E1.1",))
    request = dr.start_request(fx.users["admin"], group, period, DEADLINE)
    assert not request.requested_questions.filter(question__key__in=KEYS, is_required=True).exists()


def test_collective_bargaining_only_when_social_dialogue_is_material(fx, period, group):
    approved_dma(fx, period, ("S1.3",))
    request = dr.start_request(fx.users["admin"], group, period, DEADLINE)
    required = set(request.requested_questions.filter(is_required=True).values_list("question__key", flat=True))
    assert {"S1_1", "S1_2", "S1_3", "S1_4", "S1_5"} <= required and not {"S1_6", "S1_7"} & required


def test_s1_has_its_own_grid_without_non_employees(fx, request_):
    assert grid.topics_for(request_, fx.entities["A"]) == [grid.PROFILE_TOPIC, "E1", "S1"]
    (section,) = grid.build(request_, fx.entities["A"], "S1")
    keys = [r.question.key for r in section.rows]
    assert keys.count("S1_1") == 8 and "S1_5" not in keys
    assert {"S1_2", "S1_3", "S1_4", "S1_6", "S1_7"} <= set(keys)


def test_non_employees_only_after_the_group_says_yes(fx, group, period, request_, users):
    rq = request_.requested_questions.get(question__key="S1_5")
    with pytest.raises(dr.DataRequestError, match="answer.error.not_for_entity"):
        dr.save_answer(users["A"], fx.entities["A"], rq, value="8")
    section = services.start_section(fx.users["admin"], group, period, "S1")
    services.set_switch(fx.users["admin"], section, structure.NON_EMPLOYEES, False)
    assert "S1_5" not in [s.question.key for s in dr.entity_status(request_, fx.entities["A"])]
    services.set_switch(fx.users["admin"], section, structure.NON_EMPLOYEES, True)
    assert "S1_5" in [s.question.key for s in dr.entity_status(request_, fx.entities["A"])]
    dr.save_answer(users["A"], fx.entities["A"], rq, value="8")


def test_non_employee_question_page_is_hidden_until_switched_on(fx, client_for, request_):
    rq = request_.requested_questions.get(question__key="S1_5")
    client = client_for(fx.users["user_a"])
    assert client.get(reverse("datarequests:question", args=[fx.entities["A"].id, rq.id])).status_code == 404


def test_counts_of_people_are_whole_numbers(fx, request_, users):
    rq = request_.requested_questions.get(question__key="S1_2")
    with pytest.raises(dr.DataRequestError, match="answer.error.whole_number"):
        dr.save_answer(users["A"], fx.entities["A"], rq, value="2.5")
    dr.save_answer(users["A"], fx.entities["A"], rq, value="0")  # 0 is a delivered answer


def test_every_workforce_datapoint_is_in_the_catalogue(db):
    catalogue = load()
    for datapoint in workforce.DATAPOINTS.values():
        assert catalogue.datapoint(datapoint) is not None
    assert mapping.question_datapoint("S1_1", "female.permanent") == "ESRS26_S1-5_03"
    assert mapping.question_datapoint("S1_1", "male.temporary") == "ESRS26_S1-5_04"
    assert mapping.question_datapoint("S1_5") == "ESRS26_S1-6_01"
    assert where_in_tool("ESRS26_S1-5_06") == "calc" and where_in_tool("ESRS26_S1-2_05") == "disclosures"


# Calculation ---------------------------------------------------------------------------------------------------------

def test_workforce_totals_match_the_hand_calculation(fx, answers):
    rows = workforce.entities(answers, [fx.entities["A"], fx.entities["B"]])
    total = workforce.totals(rows)
    assert _summary(total) == _expected("group")
    assert {g: total.headcount(g) for g in workforce.GENDERS} == {g: Decimal(v) for g, v in EXPECTED["group"]["genders"].items()}
    for key in ("A", "B"):
        assert _summary(workforce.totals([r for r in rows if r.entity.id == fx.entities[key].id])) == _expected(key)
    assert total.incomplete == [] and total.errors == []


def test_group_turnover_adds_counts_before_dividing(fx, answers):
    total = workforce.totals(workforce.entities(answers, [fx.entities["A"], fx.entities["B"]]))
    assert total.turnover == Decimal("9.5")  # (4 + 6) / (60 + 45); the plain average of 6.7 and 13.3 would be 10.0


def test_countries_with_50_or_more_employees(fx, answers):
    total = workforce.totals(workforce.entities(answers, [fx.entities["A"], fx.entities["B"]]))
    assert [[c["country"], c["employees"]] for c in total.significant_countries()] == [[k, Decimal(v)] for k, v in EXPECTED["countries"]]
    assert total.countries()[0]["bargaining"] == Decimal(EXPECTED["A"]["bargaining"])
    # One person fewer in B gives 49 employees in DE: below 50, so DE is no longer shown under S1-5 (b).
    rq = answers.requested_questions.get(question__key="S1_1")
    dr.save_answer(fx.users["user_b"], fx.entities["B"], rq, kind="not_reported.permanent", value="0")
    total = workforce.totals(workforce.entities(answers, [fx.entities["A"], fx.entities["B"]]))
    assert [c["country"] for c in total.significant_countries()] == ["NL"]


def test_at_most_ten_countries_are_significant(db):
    class E:
        def __init__(self, n):
            self.country, self.name, self.id = f"C{n:02d}", f"E{n}", n

    rows = [workforce.EntityWorkforce(entity=E(n), cells={c: Decimal("0") for c in workforce.CELLS}) for n in range(12)]
    for n, r in enumerate(rows):
        r.cells[("male", "permanent")] = Decimal(100 + n)
    significant = workforce.totals(rows).significant_countries()
    assert len(significant) == 10 and significant[0]["country"] == "C11" and "C00" not in [c["country"] for c in significant]


def test_impossible_counts_give_no_percentage(fx, answers):
    rq = answers.requested_questions.get(question__key="S1_6")
    dr.save_answer(fx.users["user_b"], fx.entities["B"], rq, value="51")  # B has 50 employees
    total = workforce.totals(workforce.entities(answers, [fx.entities["A"], fx.entities["B"]]))
    assert total.errors == [(fx.entities["B"], "workforce.error.bargaining")]
    assert total.bargaining == Decimal("78.6")  # only A: 55 / 70


def test_missing_counts_leave_the_entity_out_of_the_ratio(fx, request_, users):
    _save(fx, request_, users, [a for a in FIXTURE["answers"] if not (a["entity"] == "B" and a["q"] == "S1_4")])
    total = workforce.totals(workforce.entities(request_, [fx.entities["A"], fx.entities["B"]]))
    assert total.turnover == Decimal(EXPECTED["A"]["turnover"])
    assert total.incomplete == [fx.entities["B"]]


def test_empty_is_not_delivered(fx, request_):
    assert workforce.entities(request_, [fx.entities["A"]]) == []
    assert workforce.totals([]).employees is None and workforce.totals([]).turnover is None


def test_non_employees_are_added_up(fx, group, period, answers, users):
    _switch_on_non_employees(fx, group, period)
    _save(fx, answers, users, [{**a, "q": "S1_5"} for a in FIXTURE["non_employees"]])
    total = workforce.totals(workforce.entities(answers, [fx.entities["A"], fx.entities["B"]]))
    assert total.non_employees == Decimal(EXPECTED["group"]["non_employees"])


# Group disclosures ---------------------------------------------------------------------------------------------------

def test_s1_group_disclosures(fx, group, period, request_):
    section = services.start_section(fx.users["admin"], group, period, "S1")
    assert list(structure.narrative_for("S1")) == ["S1-1", "S1-2", "S1-3", "S1-5", "S1-7", "S1-8", "S1-9", "S1-10", "S1-15"]
    assert structure.ITEM_REQUIREMENTS["S1"] == {"policies": "S1-1", "actions": "S1-3", "targets": "S1-4"}
    problems = services.problems(section)
    assert ("disclosures.problem.question_open", "disclosures.switch.non_employees_material") in problems
    open_ids = {label for key, label in problems if key == "disclosures.problem.datapoint_open"}
    assert "ESRS26_S1-1_02 (child_labour)" in open_ids and "ESRS26_S1-7_06" in open_ids
    assert "ESRS26_S1-2_02" not in open_ids and "ESRS26_S1-5_07" not in open_ids  # only "if" the case: optional
    services.save_answer(fx.users["admin"], section, "ESRS26_S1-1_02", "child_labour", text="yes")
    open_ids = {label for key, label in services.problems(section) if key == "disclosures.problem.datapoint_open"}
    assert "ESRS26_S1-1_02 (child_labour)" not in open_ids


def test_only_the_group_admin_switches_non_employees_on(fx, group, period, request_):
    from access.policy import AccessDenied

    section = services.start_section(fx.users["admin"], group, period, "S1")
    for user in ("reviewer", "user_a"):
        with pytest.raises(AccessDenied):
            services.set_switch(fx.users[user], section, structure.NON_EMPLOYEES, True)


def test_s1_disclosures_not_before_s1_is_material(fx, group, period):
    approved_dma(fx, period, ("E1.1",))
    with pytest.raises(services.DisclosureError):
        services.start_section(fx.users["admin"], group, period, "S1")


# Facts ---------------------------------------------------------------------------------------------------------------

def test_answer_facts_carry_gender_and_contract(fx, group, period, answers):
    rows = [f for f in facts.facts(fx.users["admin"], group, period) if f.datapoint in ("ESRS26_S1-5_03", "ESRS26_S1-5_04")]
    assert len(rows) == 16 and all(f.ud["ud1"] in workforce.GENDERS and f.ud["ud2"] in workforce.CONTRACTS for f in rows)
    assert all(f.ud["ud1"] in dim.MEMBERS["ud1"] and f.ud["ud2"] in dim.MEMBERS["ud2"] and f.unit == "persons" for f in rows)
    assert sum(f.amount for f in rows) == Decimal(EXPECTED["group"]["employees"])


def test_calculated_facts_per_entity(fx, group, period, answers):
    rows = {(f.entity, f.datapoint, f.ud.get("ud1", "")): f.amount
            for f in facts.facts(fx.users["admin"], group, period) if f.method.startswith("workforce_")}
    a, b = fx.entities["A"].name, fx.entities["B"].name
    assert rows[(a, "ESRS26_S1-5_01", "")] == Decimal("70") and rows[(a, "ESRS26_S1-5_01", "male")] == Decimal("45")
    assert rows[(a, "ESRS26_S1-5_06", "")] == Decimal(EXPECTED["A"]["turnover"])
    assert rows[(b, "ESRS26_S1-7_01", "")] == Decimal(EXPECTED["B"]["bargaining"])
    assert rows[(b, "ESRS26_S1-7_05", "")] == Decimal(EXPECTED["B"]["representatives"])


def test_entity_facts_have_only_their_own_workforce(fx, group, period, answers):
    rows = facts.facts(fx.users["user_b"], group, period, entity=fx.entities["B"])
    assert rows and {f.entity for f in rows} == {fx.entities["B"].name}


# Screens and access --------------------------------------------------------------------------------------------------

def test_workforce_pages(fx, client_for, group, answers):
    admin = client_for(fx.users["admin"])
    page = admin.get(reverse("calculations:workforce_group", args=[group.id])).content.decode()
    assert "Own workforce metrics" in page and "120" in page and "9,5 %" in page and "87,5 %" in page
    assert fx.entities["B"].name in page and "EEA" in page
    entity_page = admin.get(reverse("calculations:workforce_entity", args=[fx.entities["A"].id])).content.decode()
    assert "70" in entity_page and "6,7 %" in entity_page and "78,6 %" in entity_page


def test_menu_links_to_workforce_when_s1_is_material(fx, client_for, group, answers):
    home = client_for(fx.users["admin"]).get(reverse("core:home")).content.decode()
    assert reverse("calculations:workforce_group", args=[group.id]) in home
    assert reverse("disclosures:overview", args=[group.id, "S1"]) in home


def test_entity_users_see_only_their_own_workforce(fx, client_for, group, answers):
    client = client_for(fx.users["user_a"])
    assert client.get(reverse("calculations:workforce_entity", args=[fx.entities["A"].id])).status_code == 200
    assert client.get(reverse("calculations:workforce_entity", args=[fx.entities["B"].id])).status_code == 403
    assert client.get(reverse("calculations:workforce_group", args=[group.id])).status_code == 403


def test_other_tenant_cannot_see_workforce(fx, client_for, group, answers):
    client = client_for(fx.users["other_admin"])
    assert client.get(reverse("calculations:workforce_group", args=[group.id])).status_code in (403, 404)
    assert client.get(reverse("calculations:workforce_entity", args=[fx.entities["A"].id])).status_code in (403, 404)


def test_s1_overview_page_for_the_group(fx, client_for, group, period, request_):
    services.start_section(fx.users["admin"], group, period, "S1")
    page = client_for(fx.users["admin"]).get(reverse("disclosures:overview", args=[group.id, "S1"])).content.decode()
    assert "non-employees" in page.lower() and "S1-7" in page
    assert client_for(fx.users["user_a"]).get(reverse("disclosures:overview", args=[group.id, "S1"])).status_code in (403, 404)


def test_answers_are_logged(fx, answers):
    from audit.models import AuditAction, AuditLogEntry

    created = AuditLogEntry.objects.filter(action=AuditAction.CREATE, object_type="datarequests.Answer")
    assert created.count() >= len(FIXTURE["answers"])


def test_s1_1_page_asks_three_yes_no_parts(fx, client_for, group, period, request_):
    services.start_section(fx.users["admin"], group, period, "S1")
    url = reverse("disclosures:narrative", args=[group.id, "S1", period.id, "S1-1"])
    page = client_for(fx.users["admin"]).get(url).content.decode()
    assert "Trafficking in human beings" in page and "Forced or compulsory labour" in page and "Child labour" in page
