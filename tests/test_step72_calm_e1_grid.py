"""Step 72: look and feel of the E1 energy and emissions grid. Only the layout changes: a text that goes with a number
has its own line, None of these sits in the question heading, numbers use the user's notation with two decimals in the
calculated columns, and totals and group fields keep every column line. Saving and calculating do not change."""

from datarequests import grid
from datarequests.models import Answer
from tests.test_calculations import answered, period, request_  # noqa: F401 (shared scenario fixtures)
from tests.test_grid import _url


def _page(fx, client_for):
    return client_for(fx.users["user_a"]).get(_url(fx)).content.decode()


def _rows(answered, fx):  # noqa: F811
    return [r for s in grid.build(answered, fx.entities["A"], "E1") for r in s.rows]


def test_text_of_a_number_row_has_its_own_line(fx, client_for, answered):  # noqa: F811
    row = next(r for r in _rows(answered, fx) if r.has_value and r.has_text)
    page = _page(fx, client_for)
    main = page.split(f'id="row-{row.key}"')[1].split("</tr>")[0]
    line = page.split(f'id="row-{row.key}"')[1].split('class="help-row"')[0].split("</tr>", 1)[1]
    assert f'name="v-{row.key}"' in main and f'name="x-{row.key}"' not in main
    assert 'class="detail-line' in line and f'name="x-{row.key}"' in line


def test_text_on_its_own_line_still_saves(fx, client_for, answered):  # noqa: F811
    row = next(r for r in _rows(answered, fx) if r.has_value and r.has_text and r.answer is not None)
    response = client_for(fx.users["user_a"]).post(_url(fx), {"action": "save", f"x-{row.key}": "Other Supplier"})
    assert response.status_code == 302
    assert Answer.objects.get(id=row.answer.id).text == "Other Supplier"


def test_none_of_these_sits_in_the_question_heading(fx, client_for, answered):  # noqa: F811
    head = _page(fx, client_for).split('<tr class="question-head">')[1].split("</tr>")[0]
    assert '<td class="head-action"><button' in head and "colspan" not in head


def test_calculated_columns_use_two_decimals_and_label_each_line(fx, client_for, answered):  # noqa: F811
    page = _page(fx, client_for)
    assert '<td class="num calc">412,35</td>' in page  # 412,350 kWh / 1,000 = 412.35 MWh, notation 1.234,56
    assert '<span class="pv-label">Location</span><span class="pv-value">82,47</span>' in page  # 412,350 x 0.2 / 1,000
    assert '<span class="pv-label">Market</span>' in page


def test_totals_and_group_fields_keep_every_column(fx, client_for, answered):  # noqa: F811
    page = _page(fx, client_for)
    subtotal = page.split('class="subtotal-row total"')[1].split("</tr>")[0]
    assert "colspan" not in subtotal and 'class="subtotal-value"' in subtotal
    assert page.count('class="group-foot first"') >= 1  # step 75: one row of the sheet (a second row only without MWh columns)


def test_other_entity_still_cannot_open_the_grid(fx, client_for, answered):  # noqa: F811
    response = client_for(fx.users["user_b"]).get(_url(fx))
    assert response.status_code in (403, 404)
