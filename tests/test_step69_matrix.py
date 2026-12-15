"""Step 69: a question with two axes (gender x contract, hazardousness x treatment) is shown as a matrix with totals of
the saved values and one data quality per block (source and explanation per group since step 71). The cells are the same answers as before."""

from decimal import Decimal

import pytest
from django.urls import reverse

from datarequests import grid, services as dr
from datarequests.kinds import is_matrix_question
from datarequests.models import Answer, Question
from tests.test_datarequests import DEADLINE, approved_dma


@pytest.fixture
def request_(fx):
    period = fx.periods[("northwind", "fy2026")]
    approved_dma(fx, period, ("E1.1", "S1.2"))
    return dr.start_request(fx.users["admin"], fx.groups["northwind"], period, DEADLINE)


def _url(fx, key="A"):
    return reverse("datarequests:topic", args=[fx.entities[key].id, "S1"])


def _matrix(request, fx):
    section = grid.build(request, fx.entities["A"], "S1")[0]
    return next(i for tab in section.tabs for g in tab.groups for i in g.items if getattr(i, "is_matrix", False))


def _save_all(fx, request, values):
    rq = request.requested_questions.get(question__key="S1_1")
    for kind, value in values.items():
        dr.save_answer(fx.users["user_a"], fx.entities["A"], rq, kind=kind, value=value)


def test_only_questions_with_two_axes_are_a_matrix(db):
    assert is_matrix_question(Question.objects.filter(key="S1_1").latest("id"))
    assert is_matrix_question(Question.objects.filter(key="E5_1").latest("id"))
    assert not is_matrix_question(Question.objects.filter(key="E1_4").latest("id"))


def test_matrix_has_genders_as_columns_and_contracts_as_rows(fx, request_):
    m = _matrix(request_, fx)
    assert m.columns == ["male", "female", "other", "not_reported"]
    assert [line.part for line in m.lines] == ["permanent", "temporary"]
    assert [line.data_id for line in m.lines] == ["S1-5_03", "S1-5_04"]


def test_totals_add_the_saved_values_with_exact_decimals(fx, request_):
    values = {"male.permanent": "40", "female.permanent": "22", "other.permanent": "0", "not_reported.permanent": "0",
              "male.temporary": "5", "female.temporary": "3", "other.temporary": "0", "not_reported.temporary": "0"}
    _save_all(fx, request_, values)
    m = _matrix(request_, fx)
    assert [line.total for line in m.lines] == ["62", "8"]  # hand calculation: 40+22+0+0, 5+3+0+0
    assert m.column_totals == ["45", "25", "0", "0"] and m.total == "70"
    assert sum(Decimal(v) for v in values.values()) == Decimal("70")


def test_a_total_with_an_empty_cell_shows_a_dash(fx, request_):
    _save_all(fx, request_, {"male.permanent": "40"})
    m = _matrix(request_, fx)
    assert m.lines[0].total is None and m.total is None and m.column_totals[0] is None


def test_block_details_apply_to_every_cell(fx, client_for, request_):
    m = _matrix(request_, fx)
    key = m.first.group_key  # step 71: source and explanation sit under the group
    data = {"action": "save", f"bl-{m.key}": "estimated", f"gs-{key}": "HR system, 31 Dec 2026",
            f"gr-{key}": "Headcount from payroll"}
    for row in m.rows:
        data[f"v-{row.key}"] = "1"
    response = client_for(fx.users["user_a"]).post(_url(fx), data)
    assert response.status_code == 302
    answers = Answer.objects.filter(entity=fx.entities["A"], requested_question__question__key="S1_1")
    assert answers.count() == 8
    assert {(a.label, a.source, a.reason) for a in answers} == {("estimated", "HR system, 31 Dec 2026", "Headcount from payroll")}


def test_one_source_covers_the_evidence_of_the_block(fx):
    period = fx.periods[("northwind", "fy2026")]
    approved_dma(fx, period, ("E1.1", "E5.3"))
    request = dr.start_request(fx.users["admin"], fx.groups["northwind"], period, DEADLINE)
    rq = request.requested_questions.get(question__key="E5_1")
    assert rq.question.evidence_required
    for kind in ["hazardous.recycling", "non_hazardous.landfill"]:
        dr.save_answer(fx.users["user_a"], fx.entities["A"], rq, kind=kind, value="2")
    status = next(s for s in dr.entity_status(request, fx.entities["A"]) if s.question.key == "E5_1")
    assert status.evidence_missing == 2
    dr.save_answer(fx.users["user_a"], fx.entities["A"], rq, kind="hazardous.recycling", value="2", source="Contractor report 2026")
    status = next(s for s in dr.entity_status(request, fx.entities["A"]) if s.question.key == "E5_1")
    assert status.evidence_missing == 0


def test_page_shows_the_matrix_with_paste_targets(fx, client_for, request_):
    page = client_for(fx.users["user_a"]).get(_url(fx)).content.decode()
    assert 'data-matrix="' in page and page.count("data-mrow") == 2 and 'name="bl-' in page


def test_other_entity_cannot_post_into_the_matrix(fx, client_for, request_):
    m = _matrix(request_, fx)
    response = client_for(fx.users["user_b"]).post(_url(fx), {"action": "save", f"v-{m.rows[0].key}": "5"})
    assert response.status_code in (403, 404)
    assert not Answer.objects.filter(entity=fx.entities["A"], requested_question__question__key="S1_1").exists()
