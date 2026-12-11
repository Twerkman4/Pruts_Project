"""Own workforce part 2, ESRS S1-8, S1-9 and S1-11 to S1-16 (step 27b, tasks/step-27b-own-workforce-part-2.md).
Expected values are calculated by hand in the fixture. Counts, hours and amounts per entity only, never data of a person
(SPEC 8)."""

import json
from decimal import Decimal
from pathlib import Path

import pytest
from django.urls import reverse

from calculations import working_conditions as wc
from calculations import workforce
from datarequests import grid
from datarequests import services as dr
from datarequests.kinds import keys_of
from datarequests.models import AnswerLabel, QuestionCatalogue
from disclosures import services, structure
from esrs.catalogue import load, where_in_tool
from facts import dimensions as dim
from facts import mapping
from facts import services as facts
from tests.test_datarequests import DEADLINE, approved_dma

BASE = json.loads((Path(__file__).parent / "fixtures" / "step27_workforce.json").read_text(encoding="utf-8"))
FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "step27b_conditions.json").read_text(encoding="utf-8"))
EXPECTED = FIXTURE["expected"]
KEYS = [f"S1_{n}" for n in range(8, 24)]
ALL_S1 = ("S1.1", "S1.2", "S1.3", "S1.4", "S1.5", "S1.6")
ENTITY_METRICS = ["disability", "reviews", "family_leave", "training", "hs_coverage", "accident_rate", "pay_gap"]


@pytest.fixture
def period(fx):
    return fx.periods[("northwind", "fy2026")]


@pytest.fixture
def group(fx):
    return fx.groups["northwind"]


@pytest.fixture
def request_(fx, group, period):
    approved_dma(fx, period, ("E1.1",) + ALL_S1)
    return dr.start_request(fx.users["admin"], group, period, DEADLINE)


@pytest.fixture
def users(fx):
    return {"A": fx.users["user_a"], "B": fx.users["user_b"]}


@pytest.fixture
def section(fx, group, period, request_):
    return services.start_section(fx.users["admin"], group, period, "S1")


def _switch(fx, section, switch, value):
    return services.set_switch(fx.users["admin"], section, switch, value)


def _save(fx, request, users, rows):
    for a in rows:
        rq = request.requested_questions.get(question__key=a["q"])
        dr.save_answer(users[a["entity"]], fx.entities[a["entity"]], rq, kind=a.get("kind", ""), value=a["value"])


@pytest.fixture
def answers(fx, section, request_, users):
    """Switches non-employees on and says not all employees are paid an adequate wage; then all answers of both steps."""
    _switch(fx, section, structure.NON_EMPLOYEES, True)
    _switch(fx, section, structure.ADEQUATE_WAGE, False)
    _save(fx, request_, users, BASE["answers"] + [{**a, "q": "S1_5"} for a in BASE["non_employees"]])
    _save(fx, request_, users, FIXTURE["answers"] + FIXTURE["below_wage"])
    return request_


def _rows(fx, request, period, keys=("A", "B")):
    entities = [fx.entities[k] for k in keys]
    return wc.entities(request, entities, workforce.entities(request, entities), period)


def _values(t_):
    return {"disability": t_.disability(), "reviews": t_.reviews(), "family_leave": t_.family_leave(),
            "below_wage": t_.below_wage(), "training": t_.training(), "hs_coverage": t_.hs_coverage(),
            "fatal_accidents": t_.fatal_accidents(), "accidents": t_.accidents(), "accident_rate": t_.accident_rate(),
            "pay_gap": t_.pay_gap(), "fines": t_.fines()}


def _group_inputs(fx, section):
    for gender, value in FIXTURE["top_management"].items():
        services.save_answer(fx.users["admin"], section, "ESRS26_S1-8_01", gender, amount=Decimal(value))
    for part, value in FIXTURE["ratio"].items():
        services.save_answer(fx.users["admin"], section, "ESRS26_S1-15_02", part, amount=Decimal(value))


# Catalogue -----------------------------------------------------------------------------------------------------------

def test_catalogue_v8_adds_the_questions(db):
    v7, v8 = (QuestionCatalogue.objects.get(version=v) for v in ("v7", "v8"))
    assert list(v8.questions.values_list("key", flat=True)) == list(v7.questions.values_list("key", flat=True)) + KEYS
    assert all(q.level == "entity" and not q.evidence_required for q in v8.questions.filter(key__in=KEYS))
    assert v8.questions.get(key="S1_8").sub_topic_codes == ["S1.1"]
    assert v8.questions.get(key="S1_9").sub_topic_codes == ["S1.5"]
    assert v8.questions.get(key="S1_15").sub_topic_codes == ["S1.3"]
    assert v8.questions.get(key="S1_23").sub_topic_codes == ["S1.5", "S1.6"]
    q13 = v8.questions.get(key="S1_13")
    assert q13.kind_keys == ["employee", "non_employee", "other_worker"] and q13.unit == "cases"
    q20 = v8.questions.get(key="S1_20")
    assert {k["key"]: k["unit"] for k in q20.kinds} == {"male.gross_pay": "local_currency", "female.gross_pay": "local_currency",
                                                       "male.paid_hours": "hours", "female.paid_hours": "hours"}


def test_every_datapoint_is_in_the_catalogue(db):
    catalogue = load()
    for datapoint in list(wc.DATAPOINTS.values()) + [mapping.question_datapoint(k) for k in KEYS]:
        assert catalogue.datapoint(datapoint) is not None
    assert where_in_tool("ESRS26_S1-13_05") == "calc" and where_in_tool("ESRS26_S1-15_01") == "calc"
    for datapoint in ("ESRS26_S1-8_01", "ESRS26_S1-9_01", "ESRS26_S1-9_02", "ESRS26_S1-10_04", "ESRS26_S1-15_02"):
        assert where_in_tool(datapoint) == "disclosures"


def test_questions_follow_the_sub_topics(fx, group, period):
    approved_dma(fx, period, ("S1.3",))
    request = dr.start_request(fx.users["admin"], group, period, DEADLINE)
    required = set(request.requested_questions.filter(is_required=True).values_list("question__key", flat=True))
    assert {f"S1_{n}" for n in range(12, 19)} <= required
    assert not {"S1_8", "S1_9", "S1_10", "S1_11", "S1_19", "S1_20", "S1_21", "S1_22", "S1_23"} & required


# Start questions of the group ----------------------------------------------------------------------------------------

def test_below_wage_only_after_the_group_says_not_all_are_paid_adequately(fx, section, request_, users):
    rq = request_.requested_questions.get(question__key="S1_8")
    with pytest.raises(dr.DataRequestError, match="answer.error.not_for_entity"):
        dr.save_answer(users["A"], fx.entities["A"], rq, value="3")
    _switch(fx, section, structure.ADEQUATE_WAGE, True)
    assert "S1_8" not in [s.question.key for s in dr.entity_status(request_, fx.entities["A"])]
    _switch(fx, section, structure.ADEQUATE_WAGE, False)
    assert "S1_8" in [s.question.key for s in dr.entity_status(request_, fx.entities["A"])]
    dr.save_answer(users["A"], fx.entities["A"], rq, value="3")


def test_non_employee_kinds_only_after_the_group_says_yes(fx, section, request_, users):
    rq = request_.requested_questions.get(question__key="S1_15")
    assert keys_of(rq.question, request_) == ["employee"]
    with pytest.raises(dr.DataRequestError, match="answer.error.kind_required"):
        dr.save_answer(users["A"], fx.entities["A"], rq, kind="non_employee", value="1")
    assert keys_of(request_.requested_questions.get(question__key="S1_13").question, request_) == ["employee", "other_worker"]
    _switch(fx, section, structure.NON_EMPLOYEES, True)
    assert keys_of(rq.question, request_) == ["employee", "non_employee"]
    dr.save_answer(users["A"], fx.entities["A"], rq, kind="non_employee", value="1")


def test_grid_shows_the_kinds_that_apply(fx, section, request_):
    _, s1 = grid.build(request_, fx.entities["A"], "S1")
    keys = [(r.question.key, r.kind) for r in s1.rows]
    assert ("S1_12", "employee") in keys and ("S1_12", "non_employee") not in keys and ("S1_8", "") not in keys
    assert [k for q, k in keys if q == "S1_20"] == ["male.gross_pay", "female.gross_pay", "male.paid_hours", "female.paid_hours"]


def test_cases_and_days_are_whole_numbers(fx, request_, users):
    for key in ("S1_14", "S1_18", "S1_21"):
        with pytest.raises(dr.DataRequestError, match="answer.error.whole_number"):
            dr.save_answer(users["A"], fx.entities["A"], request_.requested_questions.get(question__key=key), value="1.5")
    dr.save_answer(users["A"], fx.entities["A"], request_.requested_questions.get(question__key="S1_11"), value="12.5")  # hours


def test_legal_restriction_is_not_applicable_with_a_reason(fx, request_, users):
    rq = request_.requested_questions.get(question__key="S1_9")
    with pytest.raises(dr.DataRequestError, match="answer.error.reason_required"):
        dr.save_answer(users["A"], fx.entities["A"], rq, label=AnswerLabel.NOT_APPLICABLE)
    dr.save_answer(users["A"], fx.entities["A"], rq, label=AnswerLabel.NOT_APPLICABLE, reason="Legal restriction")
    status = next(s for s in dr.entity_status(request_, fx.entities["A"]) if s.question.key == "S1_9")
    assert status.complete


# Calculation ---------------------------------------------------------------------------------------------------------

def test_metrics_match_the_hand_calculation(fx, period, answers):
    rows = _rows(fx, period=period, request=answers)
    total = wc.totals(rows)
    expected = EXPECTED["group"]
    assert _values(total) == {k: Decimal(expected[k]) for k in _values(total)}
    assert total.accident_rate("employee") == Decimal(expected["accident_rate_employee"])
    assert total.accident_rate("non_employee") == Decimal(expected["accident_rate_non_employee"])
    for name in ("fatal_ill_health", "ill_health", "days_lost", "discrimination", "human_rights"):
        assert total.total(name) == Decimal(expected[name])
    for key in ("A", "B"):
        values = _values(wc.totals([r for r in rows if r.entity.id == fx.entities[key].id]))
        assert values == {k: Decimal(v) for k, v in EXPECTED[key].items()}
    assert total.errors == [] and total.incomplete == []
    assert [[c["country"], c["below_wage"]] for c in total.countries()] == [["DE", Decimal("0.0")], ["NL", Decimal("4.3")]]


def test_group_adds_before_dividing(fx, period, answers):
    total = wc.totals(_rows(fx, answers, period))
    assert total.training() == Decimal("12.4")  # 1490 / 120; the plain average of 12.0 and 13.0 would be 12.5
    assert total.pay_gap() == Decimal("4.7")  # weighted by hours; the plain average of 8.3 and 0.0 would be 4.2


def test_without_non_employees(fx, section, request_, users, period):
    _switch(fx, section, structure.ADEQUATE_WAGE, False)
    _save(fx, request_, users, BASE["answers"])
    _save(fx, request_, users, [a for a in FIXTURE["answers"] if a.get("kind") != "non_employee"])
    total = wc.totals(_rows(fx, request_, period))
    expected = EXPECTED["group_off"]
    assert (total.hs_coverage(), total.accidents(), total.accident_rate(), total.fatal_accidents()) == tuple(
        Decimal(expected[k]) for k in ("hs_coverage", "accidents", "accident_rate", "fatal_accidents"))
    assert total.incomplete == []


def test_answers_of_a_switched_off_kind_are_not_used(fx, section, period, answers):
    _switch(fx, section, structure.NON_EMPLOYEES, False)
    total = wc.totals(_rows(fx, answers, period))
    assert total.accidents() == Decimal(EXPECTED["group_off"]["accidents"])
    _switch(fx, section, structure.ADEQUATE_WAGE, True)
    assert wc.totals(_rows(fx, answers, period)).below_wage() is None


def test_local_currency_is_converted_to_eur(fx, period, answers, users):
    entity = fx.entities["B"]
    entity.local_currency = "GBP"
    entity.save()
    dr.save_answer(users["B"], entity, answers.requested_questions.get(question__key="S1_23"), value="300")
    total = wc.totals(_rows(fx, answers, period))
    assert total.pay_gap() == Decimal(EXPECTED["group_gbp"]["pay_gap"])
    assert total.fines() == Decimal(EXPECTED["group_gbp"]["fines"])


def test_currency_without_rate_is_listed(fx, period, answers):
    entity = fx.entities["B"]
    entity.local_currency = "XXX"
    entity.save()
    total = wc.totals(_rows(fx, answers, period))
    assert total.errors == [(entity, "conditions.error.rate_missing")]
    assert total.pay_gap() == Decimal(EXPECTED["A"]["pay_gap"]) and total.fines() == Decimal(EXPECTED["A"]["fines"])


def test_to_eur(db):
    rates = {"EUR": Decimal("0.85878"), "GBP": Decimal("0.74283")}
    assert wc.to_eur(Decimal("100"), "EUR", {}) == Decimal("100")
    assert wc.to_eur(Decimal("300"), "GBP", rates).quantize(Decimal("0.01")) == Decimal("346.83")
    assert wc.to_eur(Decimal("1"), "XXX", rates) is None


def test_impossible_counts_give_no_share(fx, period, answers, users):
    dr.save_answer(users["B"], fx.entities["B"], answers.requested_questions.get(question__key="S1_9"), value="51")  # 50 employees
    total = wc.totals(_rows(fx, answers, period))
    assert total.errors == [(fx.entities["B"], "conditions.error.disability")]
    assert total.disability() == Decimal(EXPECTED["A"]["disability"])


def test_partial_answers_are_incomplete(fx, section, request_, users, period):
    _save(fx, request_, users, BASE["answers"])
    _save(fx, request_, users, [a for a in FIXTURE["answers"] if a.get("kind") != "non_employee"
                                and not (a["entity"] == "B" and a.get("kind") == "female.paid_hours")])
    total = wc.totals(_rows(fx, request_, period))
    assert total.incomplete == [fx.entities["B"]]
    assert total.pay_gap() == Decimal(EXPECTED["A"]["pay_gap"])


def test_empty_is_not_delivered(fx, request_, period):
    assert _rows(fx, request_, period) == []
    empty = wc.totals([])
    assert empty.disability() is None and empty.accident_rate() is None and empty.pay_gap() is None and empty.fines() is None


def test_top_management_and_remuneration_ratio(fx, section, period):
    _group_inputs(fx, section)
    counts, highest, median = wc.group_inputs(period)
    assert wc.top_management(counts) == {g: Decimal(v) for g, v in EXPECTED["top_management"].items()}
    assert wc.remuneration_ratio(highest, median) == Decimal(EXPECTED["ratio"])
    assert wc.remuneration_ratio(Decimal("1"), None) is None
    assert wc.top_management({"male": Decimal("2")}) == {g: None for g in workforce.GENDERS}


# Group disclosures ---------------------------------------------------------------------------------------------------

def test_group_asks_of_part_2(fx, section):
    problems = services.problems(section)
    assert ("disclosures.problem.question_open", "disclosures.switch.all_paid_adequate_wage") in problems
    open_ids = {label for key, label in problems if key == "disclosures.problem.datapoint_open"}
    assert {"ESRS26_S1-8_01 (female)", "ESRS26_S1-9_02", "ESRS26_S1-10_01 (NL)", "ESRS26_S1-10_04 (DE)",
            "ESRS26_S1-15_02 (median)"} <= open_ids
    _group_inputs(fx, section)
    open_ids = {label for key, label in services.problems(section) if key == "disclosures.problem.datapoint_open"}
    assert not any(i.startswith(("ESRS26_S1-8_01", "ESRS26_S1-15_02")) for i in open_ids)


def test_group_asks_follow_the_sub_topics(fx, group, period):
    approved_dma(fx, period, ("S1.2",))
    section = services.start_section(fx.users["admin"], group, period, "S1")
    problems = services.problems(section)
    labels = {label for _, label in problems}
    assert "disclosures.switch.all_paid_adequate_wage" not in labels
    assert not any(str(label).startswith(("ESRS26_S1-8", "ESRS26_S1-9", "ESRS26_S1-10", "ESRS26_S1-15")) for label in labels)


def test_count_is_a_whole_number(fx, section):
    with pytest.raises(services.DisclosureError, match="disclosures.error.whole_number"):
        services.save_answer(fx.users["admin"], section, "ESRS26_S1-8_01", "male", amount=Decimal("2.5"))
    with pytest.raises(services.DisclosureError, match="disclosures.error.negative"):
        services.save_answer(fx.users["admin"], section, "ESRS26_S1-8_01", "male", amount=Decimal("-1"))


def test_social_protection_parts_are_the_entity_countries(fx, section):
    services.save_answer(fx.users["admin"], section, "ESRS26_S1-10_01", "NL", text="no")
    with pytest.raises(services.DisclosureError, match="disclosures.error.invalid"):
        services.save_answer(fx.users["admin"], section, "ESRS26_S1-10_01", "FR", text="no")


def test_s1_10_page_has_one_question_per_country(fx, client_for, group, period, section):
    url = reverse("disclosures:narrative", args=[group.id, "S1", period.id, "S1-10"])
    page = client_for(fx.users["admin"]).get(url).content.decode()
    assert "Country NL" in page and "Country DE" in page
    response = client_for(fx.users["admin"]).post(url, {"ESRS26_S1-10_01__NL__value": "yes"})
    assert response.status_code == 302


def test_s1_8_page_saves_whole_counts(fx, client_for, group, period, section):
    url = reverse("disclosures:narrative", args=[group.id, "S1", period.id, "S1-8"])
    client = client_for(fx.users["admin"])
    assert client.get(url).status_code == 200
    assert client.post(url, {"ESRS26_S1-8_01__male__value": "5"}).status_code == 302
    assert section.answers.get(datapoint_id="ESRS26_S1-8_01", part="male").amount == Decimal("5")


def test_only_the_group_admin_sets_the_adequate_wage_question(fx, section):
    from access.policy import AccessDenied

    for user in ("reviewer", "user_a"):
        with pytest.raises(AccessDenied):
            services.set_switch(fx.users[user], section, structure.ADEQUATE_WAGE, False)


# Facts ---------------------------------------------------------------------------------------------------------------

def test_facts_carry_worker_type_and_gender(fx, group, period, answers):
    rows = facts.facts(fx.users["admin"], group, period)
    worker = [f for f in rows if f.datapoint in ("ESRS26_S1-13_01", "ESRS26_S1-13_02", "ESRS26_S1-13_04") and f.method.startswith("S1_")]
    assert worker and all(f.ud["ud2"] in dim.MEMBERS["ud2"] for f in worker)
    pay = [f for f in rows if f.method.startswith("S1_20")]
    assert len(pay) == 8 and all(f.ud["ud1"] in ("male", "female") for f in pay)
    assert {f.unit for f in pay} == {"EUR", "hours"}


def test_calculated_facts(fx, section, group, period, answers):
    _group_inputs(fx, section)
    rows = {(f.entity, f.datapoint, f.ud.get("ud1", ""), f.ud.get("ud2", "")): f.amount
            for f in facts.facts(fx.users["admin"], group, period) if f.method.startswith("conditions_")}
    a, b = fx.entities["A"].name, fx.entities["B"].name
    assert rows[(a, "ESRS26_S1-11_01", "", "")] == Decimal(EXPECTED["A"]["disability"])
    assert rows[(b, "ESRS26_S1-13_05", "", "")] == Decimal(EXPECTED["B"]["accident_rate"])
    assert rows[(a, "ESRS26_S1-15_01", "", "")] == Decimal(EXPECTED["A"]["pay_gap"])
    assert rows[(a, "ESRS26_S1-16_03", "", "")] == Decimal(EXPECTED["A"]["fines"])
    assert rows[(group.name, "ESRS26_S1-8_02", "male", "")] == Decimal(EXPECTED["top_management"]["male"])
    assert rows[(group.name, "ESRS26_S1-15_02", "", "")] == Decimal(EXPECTED["ratio"])


def test_remuneration_amounts_are_not_exported(fx, section, group, period, answers):
    _group_inputs(fx, section)
    rows = facts.facts(fx.users["admin"], group, period)
    ratio = [f for f in rows if f.datapoint == "ESRS26_S1-15_02"]
    assert [f.amount for f in ratio] == [Decimal(EXPECTED["ratio"])]
    counts = [f for f in rows if f.datapoint == "ESRS26_S1-8_01"]
    assert {f.ud["ud1"] for f in counts} == set(workforce.GENDERS) and {f.unit for f in counts} == {"persons"}


def test_switched_off_answers_are_not_exported(fx, section, group, period, answers):
    _switch(fx, section, structure.NON_EMPLOYEES, False)
    rows = facts.facts(fx.users["admin"], group, period)
    assert not any(f.ud.get("ud2") == "non_employee" for f in rows)


def test_entity_facts_have_only_their_own_data(fx, group, period, answers):
    rows = facts.facts(fx.users["user_b"], group, period, entity=fx.entities["B"])
    assert rows and {f.entity for f in rows} == {fx.entities["B"].name}


# Screens and access --------------------------------------------------------------------------------------------------

def test_pages_show_the_metrics(fx, client_for, section, group, answers):
    _group_inputs(fx, section)
    admin = client_for(fx.users["admin"])
    page = admin.get(reverse("calculations:workforce_group", args=[group.id])).content.decode()
    assert "Gender pay gap" in page and "4,7" in page and "19,2" in page and "62,5 %" in page and "7,9" in page
    entity_page = admin.get(reverse("calculations:workforce_entity", args=[fx.entities["A"].id])).content.decode()
    assert "8,3" in entity_page and "24,8" in entity_page and "Top management" not in entity_page


def test_entity_users_see_only_their_own_metrics(fx, client_for, group, answers):
    client = client_for(fx.users["user_a"])
    assert client.get(reverse("calculations:workforce_entity", args=[fx.entities["A"].id])).status_code == 200
    assert client.get(reverse("calculations:workforce_entity", args=[fx.entities["B"].id])).status_code == 403
    assert client.get(reverse("calculations:workforce_group", args=[group.id])).status_code == 403


def test_entity_users_cannot_see_the_remuneration_amounts(fx, client_for, group, period, section):
    url = reverse("disclosures:narrative", args=[group.id, "S1", period.id, "S1-15"])
    assert client_for(fx.users["user_a"]).get(url).status_code == 403
    assert client_for(fx.users["admin"]).get(url).status_code == 200


def test_answers_are_logged(fx, answers):
    from audit.models import AuditAction, AuditLogEntry

    entries = AuditLogEntry.objects.filter(action=AuditAction.CREATE, object_type="datarequests.Answer")
    assert entries.count() >= len(BASE["answers"]) + len(FIXTURE["answers"])
