"""Step 75: one consistent layout (tasks/step-75-consistent-layout.md). Display only: the answers, rights and checks
do not change."""

import pytest
from django.urls import reverse

from datarequests import grid, services as dr
from tests.test_datarequests import DEADLINE, approved_dma

S1_ALL = ("S1.1", "S1.2", "S1.3", "S1.4", "S1.5", "S1.6")


@pytest.fixture
def request_(fx):
    period = fx.periods[("northwind", "fy2026")]
    approved_dma(fx, period, ("E1.1",) + S1_ALL)
    return dr.start_request(fx.users["admin"], fx.groups["northwind"], period, DEADLINE)


def _url(fx, topic="S1", key="A"):
    return reverse("datarequests:topic", args=[fx.entities[key].id, topic])


def _matrix(request, fx, key):
    section = grid.build(request, fx.entities["A"], "S1")[0]
    return next(i for tab in section.tabs for g in tab.groups for i in g.items
                if getattr(i, "is_matrix", False) and i.question.key == key)


# 75b: a separate Unit column ------------------------------------------------------------------------------------

def test_unit_has_its_own_column_and_is_not_inside_the_value_cell(fx, client_for, request_):
    page = client_for(fx.users["user_a"]).get(_url(fx)).content.decode()
    head = page.split('class="col-head-row">')[1].split("</tr>")[0]  # S1 starts with a matrix (see the test below)
    assert head.index(">Value<") < head.index(">Unit<") < head.index(">Data quality<")
    assert "unit-suffix" not in page
    assert '<td class="unit-cell">people</td>' in page


# 75c: no mixed-unit totals in a matrix ------------------------------------------------------------------------

def test_a_matrix_with_different_units_has_no_total(fx, client_for, request_):
    rq = request_.requested_questions.get(question__key="S1_20")
    for kind, value in {"male.gross_pay": "1000", "female.gross_pay": "900", "male.paid_hours": "10", "female.paid_hours": "9"}.items():
        dr.save_answer(fx.users["user_a"], fx.entities["A"], rq, kind=kind, value=value)
    m = _matrix(request_, fx, "S1_20")
    assert m.mixed_units
    assert m.column_totals == [] and m.total is None  # never 1000 + 10 (euro plus hours)
    assert [line.total for line in m.lines] == ["1900", "19"]  # a line has one unit: 1000+900 and 10+9
    page = client_for(fx.users["user_a"]).get(_url(fx)).content.decode()
    block = page.split('data-matrix="' + m.key + '"')[1].split("</table>")[0]
    assert 'class="total"' not in block
    assert ">Measure<" in block and ">Unit<" in block


def test_a_matrix_with_one_unit_keeps_its_total_and_names_its_rows(fx, client_for, request_):
    m = _matrix(request_, fx, "S1_1")
    assert not m.mixed_units
    page = client_for(fx.users["user_a"]).get(_url(fx)).content.decode()
    block = page.split('data-matrix="' + m.key + '"')[1].split("</table>")[0]
    assert ">Contract<" in block and 'class="total"' in block
    assert "<th></th>" not in block  # step 75: no empty column header


# 75d: help as a side panel with two headings ------------------------------------------------------------------

def test_help_panel_has_two_headings_and_the_own_fields(fx, client_for, request_):
    page = client_for(fx.users["user_a"]).get(_url(fx)).content.decode()
    panel = page.split('class="help-panel"')[1].split("</td></tr>")[0]
    assert "What are we asking?" in panel and "Example:" in panel
    assert "Why do we ask this?" not in panel and "Where can you find it?" not in panel
    assert 'name="r-' in panel and 'name="s-' in panel and "data-help-close" in panel


def test_detail_screen_keeps_the_four_headings(fx, client_for, request_):
    rq = request_.requested_questions.get(question__key="S1_3")
    page = client_for(fx.users["user_a"]).get(reverse("datarequests:question", args=[fx.entities["A"].id, rq.id])).content.decode()
    for heading in ("What are we asking?", "Why do we ask this?", "Where can you find it?", "Example"):
        assert heading in page


# 75a: headers are centred -----------------------------------------------------------------------------------------

def test_column_headers_are_centred_in_the_stylesheet():
    from pathlib import Path

    css = (Path(__file__).resolve().parents[1] / "src/core/static/core/app.css").read_text()
    step75 = css.split("/* Step 75")[1]
    assert "thead th" in step75.split("{")[0] and "text-align: center" in step75.split("}")[0]


# Isolation stays ------------------------------------------------------------------------------------------------

def test_entity_b_cannot_open_the_grid_of_entity_a(fx, client_for, request_):
    assert client_for(fx.users["user_b"]).get(_url(fx)).status_code in (403, 404)


# 75e: policies, actions and targets -------------------------------------------------------------------------------

from tests.test_disclosures import dma, group, period, section  # noqa: E402,F401  (fixtures)


@pytest.mark.parametrize("kind", ["policies", "actions", "targets"])
def test_list_page_has_add_as_last_row_and_save_and_close(fx, client_for, group, period, section, kind):  # noqa: F811
    url = reverse("disclosures:items", args=[group.id, period.id, kind])
    page = client_for(fx.users["admin"]).get(url).content.decode()
    commands = page.split('class="commandbar"')[1].split("</div>")[0]
    assert f"/{kind}/new/" not in commands
    add_row = page.split('class="add-row"')[1].split("</tr>")[0]
    assert 'form="item-add" name="name"' in add_row
    form = page.split('id="item-add"')[1].split(">")[0]
    assert 'method="get"' in page.split('id="item-add"')[0][-40:] and f"/{kind}/new/" in form
    no_items = page.split('id="no-items"')[1]
    assert 'value="stay"' in no_items and 'value="close"' in no_items  # Save and Save and close


def test_no_items_save_and_close_goes_back_to_the_topic(fx, client_for, group, period, section):  # noqa: F811
    url = reverse("disclosures:no_items", args=[group.id, period.id, "actions"])
    client = client_for(fx.users["admin"])
    stay = client.post(url, {"reason": "No actions yet; planned for 2028.", "_after": "stay"})
    assert stay.status_code == 302 and "/actions/" in stay["Location"]
    close = client.post(url, {"reason": "No actions yet; planned for 2028.", "_after": "close"})
    assert close.status_code == 302 and "/actions/" not in close["Location"]


def test_action_form_is_split_in_titled_blocks_with_code_tags(fx, client_for, group, period, section):  # noqa: F811
    page = client_for(fx.users["admin"]).get(reverse("disclosures:item_new", args=[group.id, period.id, "actions"])).content.decode()
    for title in ("About the action", "Climate effect", "Money and resources", "Links"):
        assert title in page
    assert '<span class="dp-tag">ESRS26_GDR-A_01</span>' in page
    assert "[ESRS26_GDR-A_01]" not in page


def test_entity_user_cannot_open_the_list(fx, client_for, group, period, section):  # noqa: F811
    url = reverse("disclosures:items", args=[group.id, period.id, "policies"])
    assert client_for(fx.users["user_a"]).get(url).status_code in (403, 404)


# 75f: scope 3 of the group: one Save for all categories -----------------------------------------------------------

def _scope3_post(client, group, data, after="stay"):
    return client.post(reverse("scope3:group_save", args=[group.id]), {**data, "_after": after})


def test_one_save_stores_every_changed_category_and_logs_each(fx, client_for, request_):
    from audit.models import AuditLogEntry
    from scope3.models import Scope3Category

    group = fx.groups["northwind"]
    logs = AuditLogEntry.objects.filter(object_type__icontains="scope3category")
    before = logs.count()
    response = _scope3_post(client_for(fx.users["admin"]), group, {
        "c13-status": "not_relevant", "c13-reason": "The group leases out no assets.",
        "c14-status": "not_relevant", "c14-reason": "The group has no franchises.",
    })
    assert response.status_code == 302 and response["Location"].endswith(reverse("scope3:overview", args=[group.id]))
    saved = {c.number: c for c in Scope3Category.objects.filter(period__group=group)}
    assert saved[13].status == "not_relevant" and saved[14].reason == "The group has no franchises."
    assert logs.count() == before + 2  # one log line per changed category, as before


def test_one_wrong_category_saves_nothing(fx, client_for, request_):
    from scope3.models import Scope3Category

    group = fx.groups["northwind"]
    _scope3_post(client_for(fx.users["admin"]), group, {
        "c13-status": "not_relevant", "c13-reason": "The group leases out no assets.",
        "c14-status": "not_relevant", "c14-reason": "",  # a reason is required
    })
    assert not Scope3Category.objects.filter(period__group=group, number__in=[13, 14], status="not_relevant").exists()


def test_save_and_close_leaves_the_page(fx, client_for, request_):
    group = fx.groups["northwind"]
    response = _scope3_post(client_for(fx.users["admin"]), group, {}, after="close")
    assert response.status_code == 302 and "/scope3/" not in response["Location"]


@pytest.mark.parametrize("role", ["reviewer", "manager_a", "user_a", "auditor"])
def test_only_the_group_admin_saves_scope3_categories(fx, client_for, request_, role):
    response = _scope3_post(client_for(fx.users[role]), fx.groups["northwind"], {"c13-status": "not_relevant", "c13-reason": "x"})
    assert response.status_code in (403, 404)


def test_scope3_group_page_has_no_save_per_row(fx, client_for, request_):
    page = client_for(fx.users["admin"]).get(reverse("scope3:overview", args=[fx.groups["northwind"].id])).content.decode()
    assert "/category/" not in page  # no form per category any more
    assert page.count('value="stay"') == 2  # Save in the command bar and under the form


# 75h: the questions of a topic (E1-4 and others) have one Save and Save and close -------------------------------

def _switch_url(group, period):
    return reverse("disclosures:switch", args=[group.id, period.id])


def test_topic_questions_are_saved_with_one_save(fx, client_for, group, period, section):  # noqa: F811
    from disclosures import structure
    names = structure.switches_for("E1")
    data = {f"value-{n}": "yes" for n in names}
    response = client_for(fx.users["admin"]).post(_switch_url(group, period), {**data, "_after": "close"})
    assert response.status_code == 302
    assert response.url == reverse("administration:home", args=[group.id])
    section.refresh_from_db()
    assert all(getattr(section, n) is True for n in names)


def test_a_wrong_topic_answer_saves_nothing(fx, client_for, group, period, section):  # noqa: F811
    from disclosures import structure
    names = list(structure.switches_for("E1"))
    assert len(names) >= 2
    first, second = names[:2]
    client_for(fx.users["admin"]).post(_switch_url(group, period), {f"value-{first}": "yes", f"value-{second}": "maybe"})
    section.refresh_from_db()
    assert getattr(section, first) is None


def test_overview_has_one_save_for_the_questions(fx, client_for, group, period, section):  # noqa: F811
    html = client_for(fx.users["admin"]).get(reverse("disclosures:overview", args=[group.id]) + f"?period={period.id}").content.decode()
    assert 'form="switch-form" name="_after" value="close"' in html
    assert 'name="switch"' not in html


@pytest.mark.parametrize("role", ["reviewer", "manager_a", "user_a"])
def test_only_the_group_admin_saves_topic_questions(fx, client_for, group, period, section, role):  # noqa: F811
    from disclosures import structure
    first = structure.switches_for("E1")[0]
    response = client_for(fx.users[role]).post(_switch_url(group, period), {f"value-{first}": "yes"})
    assert response.status_code in (403, 404)
    section.refresh_from_db()
    assert getattr(section, first) is None


def test_phase_in_column_has_save_and_close(fx, client_for, group, period, dma):  # noqa: F811
    html = client_for(fx.users["admin"]).get(reverse("esrs:overview", args=[group.id])).content.decode()
    assert 'name="_after" value="close"' in html


def test_add_row_opens_the_form_with_the_name(fx, client_for, group, period, section):  # noqa: F811
    url = reverse("disclosures:item_new", args=[group.id, period.id, "policies"]) + "?name=Energy+policy"
    page = client_for(fx.users["admin"]).get(url).content.decode()
    assert 'value="Energy policy"' in page


def test_grid_header_sits_right_above_the_rows_after_a_matrix(fx, client_for, request_):
    page = client_for(fx.users["user_a"]).get(_url(fx)).content.decode()
    table = page.split('class="input-grid')[1]
    assert "<thead>" not in table.split("<tbody")[0]  # S1 starts with a matrix
    head = table.index('class="col-head-row"')
    assert table.index('class="matrix-row') < head < table.index("data-row ")


def test_matrix_header_has_the_same_colour_as_every_other_header_and_the_unit_is_centred():
    from pathlib import Path
    css = (Path(__file__).parents[1] / "src" / "core" / "static" / "core" / "app.css").read_text(encoding="utf-8")
    assert "matrix-block thead th { background" not in css  # a lighter matrix header hid its own grid lines
    assert "td.unit-cell, table.input-grid td.unit-cell" in css and "text-align: center" in css.split("td.unit-cell, table.input-grid td.unit-cell")[1].split("}")[0]
    assert "matrix-block td.unit-cell { text-align: left; }" not in css


def test_matrix_data_quality_is_a_cell_of_the_matrix(fx, client_for, request_):
    page = client_for(fx.users["user_a"]).get(_url(fx)).content.decode()
    row = page.split('class="block-quality"')[1].split("</tr>")[0]
    assert 'name="bl-' in row and 'class="in"' in row
    assert 'class="block-details"' not in page


def test_group_source_evidence_and_explanation_are_one_row_of_the_sheet(fx, client_for, request_):
    dr.save_answer(fx.users["user_a"], fx.entities["A"], request_.requested_questions.get(question__key="S1_6"),
                   value="5", label="measured")  # the block with source and evidence shows once a group has an answer
    page = client_for(fx.users["user_a"]).get(_url(fx)).content.decode()
    first = page.split('class="group-foot first"')[1].split("</tr>")[0]
    assert 'name="gs-' in first and "Source and evidence" in first and "Applies to the whole group" not in first
    # S1 has no MWh columns, so the explanation sits in a second row of the same block
    last = page.split('class="group-foot last"')[1].split("</tr>")[0]
    assert 'name="gr-' in last


def test_a_group_can_hold_two_files_and_shows_them_in_a_list(fx, client_for, request_):
    from django.core.files.uploadedfile import SimpleUploadedFile

    from attachments import services as attachments
    from datarequests.models import Answer

    answer = Answer.objects.filter(entity=fx.entities["A"], requested_question__question__key="S1_1").first()
    if answer is None:  # a first answer, so the group has a row to hang files on
        rq = request_.requested_questions.get(question__key="S1_6")
        answer = dr.save_answer(fx.users["user_a"], fx.entities["A"], rq, value="5", label="measured")
    period = answer.requested_question.request.period
    for name in ("certificate.pdf", "invoice.pdf"):
        attachments.store_attachment(fx.users["user_a"], fx.entities["A"], SimpleUploadedFile(name, b"%PDF fictional"),
                                     period=period, linked=answer)
    page = client_for(fx.users["user_a"]).get(_url(fx)).content.decode()
    assert "2 files" in page and "certificate.pdf" in page and "invoice.pdf" in page and "Upload another file" in page
