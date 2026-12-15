"""Step 68: the input grid in the style of the Excel formats: Data ID and Check per row, an instruction line under a
group, yellow input cells, Data quality empty until there is an answer, the explanation in the help row, and a source
reference that counts as evidence."""

from django.urls import reverse

from datarequests import grid, services
from datarequests.models import Answer
from tests.test_calculations import answered, period, request_  # noqa: F401 (shared scenario fixtures)
from tests.test_grid import _url


def _page(fx, client_for, user="user_a"):
    return client_for(fx.users[user]).get(_url(fx)).content.decode()


def _rows(answered, fx):  # noqa: F811
    return [r for s in grid.build(answered, fx.entities["A"], "E1") for r in s.rows]


def test_every_row_shows_its_datapoint_id(fx, answered):  # noqa: F811
    rows = _rows(answered, fx)
    gas = next(r for r in rows if r.question.key == "E1_3")
    assert gas.data_id == "E1-7_07"
    lpg = next(r for r in rows if r.question.key == "E1_4" and r.kind == "lpg")
    assert lpg.data_id == "E1-7_06"


def test_check_column_shows_done_or_open(fx, answered):  # noqa: F811
    rows = _rows(answered, fx)
    assert {r.check for r in rows} == {"open", "done"}  # step 71: evidence is checked once per group
    from tests.conftest import logged_in_client
    page = _page(fx, logged_in_client)
    assert ">Open<" in page and ">Done<" in page and ">Evidence missing<" not in page


def test_group_has_an_instruction_line(fx, client_for, answered):  # noqa: F811
    page = _page(fx, client_for)
    assert "Report the total fuel used for production and buildings" in page and 'class="intro-row"' in page


def test_input_cells_are_yellow_only_while_editable(fx, client_for, answered):  # noqa: F811
    assert 'class="value-cell in"' in _page(fx, client_for)
    assert 'class="value-cell in"' not in _page(fx, client_for, user="reviewer")


def test_data_quality_is_empty_until_there_is_an_answer(fx, client_for, answered):  # noqa: F811
    page = _page(fx, client_for)
    assert '<option value="" selected></option>' in page


def test_a_value_without_data_quality_is_saved_as_measured(fx, client_for, answered):  # noqa: F811
    row = next(r for r in _rows(answered, fx) if r.answer is None and r.has_value)
    client = client_for(fx.users["user_a"])
    response = client.post(_url(fx), {f"v-{row.key}": "5", f"l-{row.key}": "", "action": "save"})
    assert response.status_code == 302
    saved = Answer.objects.get(entity=fx.entities["A"], requested_question=row.requested_question, site=row.site, kind=row.kind)
    assert saved.label == "measured"


def test_explanation_sits_in_the_help_row_and_still_saves(fx, client_for, answered):  # noqa: F811
    row = next(r for r in _rows(answered, fx) if r.answer is not None and r.has_value)
    page = _page(fx, client_for)
    help_row = page.split(f'id="help-{row.key}"')[1].split("</tr>")[0]
    assert f'name="r-{row.key}"' in help_row
    client_for(fx.users["user_a"]).post(_url(fx), {f"r-{row.key}": "Meter read on 31 Dec", "action": "save"})
    row.answer.refresh_from_db()
    assert row.answer.reason == "Meter read on 31 Dec"


def test_source_reference_counts_as_evidence_for_completeness(fx, answered):  # noqa: F811
    before = sum(s.evidence_missing for s in services.entity_status(answered, fx.entities["A"]))
    row = next(r for r in _rows(answered, fx) if r.evidence_missing)
    services.save_answer(fx.users["user_a"], fx.entities["A"], row.requested_question, site=row.site, kind=row.kind,
                         value=row.value, label=row.label, source="Supplier portal export")
    after = sum(s.evidence_missing for s in services.entity_status(answered, fx.entities["A"]))
    assert after < before  # step 71: the source covers the whole group, not only this row


def test_kinds_are_indented_under_a_question_heading_with_a_bold_total(fx, client_for, answered):  # noqa: F811
    page = _page(fx, client_for)
    assert 'class="question-head"' in page and 'class="part' in page and 'class="subtotal-row total"' in page


def test_other_entity_cannot_open_the_grid(fx, client_for, answered):  # noqa: F811
    response = client_for(fx.users["user_b"]).get(reverse("datarequests:topic", args=[fx.entities["A"].id, "E1"]))
    assert response.status_code in (403, 404)
