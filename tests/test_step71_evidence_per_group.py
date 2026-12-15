"""Step 71: source, evidence and explanation are asked once, at the bottom of each group of the input grid. The group
source and explanation go to every answered row of the group, unless a row has its own. One file or one source covers
the evidence of the whole group, in the grid and in the completeness check. Data quality stays per row."""

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from datarequests import grid, services
from datarequests.models import Answer
from tests.test_calculations import answered, period, request_  # noqa: F401 (shared scenario fixtures)
from tests.test_grid import _url


def _groups(answered, fx):  # noqa: F811
    section = grid.build(answered, fx.entities["A"], "E1")[0]
    return [g for tab in section.tabs for g in tab.groups]


def _group_missing_evidence(answered, fx):  # noqa: F811
    return next(g for g in _groups(answered, fx) if g.evidence_open)


def _missing(answered, fx, group):  # noqa: F811
    """Evidence still missing in the completeness check for the questions of this group at its location."""
    keys = {r.question.key for r in group.rows}
    site_id = group.tab_id or None
    total = 0
    for status in services.entity_status(answered, fx.entities["A"]):
        if status.question.key in keys:
            total += sum(s.evidence_missing for s in status.slots if (s.site.id if s.site else None) == site_id)
    return total


def test_rows_have_no_source_or_evidence_column(fx, client_for, answered):  # noqa: F811
    page = client_for(fx.users["user_a"]).get(_url(fx)).content.decode()
    head = page.split("<thead>")[1].split("</thead>")[0]
    assert ">Source<" not in head and ">Evidence<" not in head
    assert 'class="group-foot first"' in page and 'name="gs-' in page and 'name="gr-' in page


def test_a_row_keeps_an_own_source_in_its_help_row(fx, client_for, answered):  # noqa: F811
    row = next(r for g in _groups(answered, fx) for r in g.rows if r.answer is not None and r.has_value)
    page = client_for(fx.users["user_a"]).get(_url(fx)).content.decode()
    help_row = page.split(f'id="help-{row.key}"')[1].split("</tr>")[0]
    main_row = page.split(f'id="row-{row.key}"')[1].split("</tr>")[0]
    assert f'name="s-{row.key}"' in help_row and f'name="s-{row.key}"' not in main_row


def test_group_source_and_explanation_go_to_every_answered_row(fx, client_for, answered):  # noqa: F811
    group = _group_missing_evidence(answered, fx)
    response = client_for(fx.users["user_a"]).post(_url(fx), {
        "action": "save", f"gs-{group.key}": "Supplier portal export 2026", f"gr-{group.key}": "Annual statements"})
    assert response.status_code == 302
    own = {r.answer.id: r.answer.reason for r in group.answered if r.answer.reason}  # a row's own text stays
    for answer in Answer.objects.filter(id__in=[r.answer.id for r in group.answered]):
        assert answer.source == "Supplier portal export 2026"
        assert answer.reason == own.get(answer.id, "Annual statements")
    assert len(own) < len(group.answered)


def test_a_row_with_its_own_source_keeps_it(fx, client_for, answered):  # noqa: F811
    group = next(g for g in _groups(answered, fx) if len(g.answered) >= 2)
    own, other = group.answered[0], group.answered[1]
    response = client_for(fx.users["user_a"]).post(_url(fx), {
        "action": "save", f"s-{own.key}": "Meter photo 31 Dec", f"gs-{group.key}": "Supplier portal export"})
    assert response.status_code == 302
    assert Answer.objects.get(id=own.answer.id).source == "Meter photo 31 Dec"
    assert Answer.objects.get(id=other.answer.id).source == "Supplier portal export"


def test_one_source_covers_the_whole_group_in_the_completeness_check(fx, answered):  # noqa: F811
    group = _group_missing_evidence(answered, fx)
    assert _missing(answered, fx, group) >= 1
    row = group.upload_row
    services.save_answer(fx.users["user_a"], fx.entities["A"], row.requested_question, site=row.site, kind=row.kind,
                         value=row.value or None, text=row.text, label=row.label, reason=row.reason, source="Annual statement")
    assert _missing(answered, fx, group) == 0
    again = next(g for g in _groups(answered, fx) if g.key == group.key)
    assert not again.evidence_open


def test_one_file_covers_the_whole_group(fx, client_for, answered):  # noqa: F811
    group = _group_missing_evidence(answered, fx)
    page = client_for(fx.users["user_a"]).get(_url(fx)).content.decode()
    details = page.split(f'id="group-{group.key}"')[1].split('class="group-foot last"')[0]
    assert f'form="ev-{group.upload_row.key}"' in details
    response = client_for(fx.users["user_a"]).post(reverse("datarequests:evidence_add", args=[group.upload_row.answer.id]),
                                                   {"file": SimpleUploadedFile("statement.pdf", b"%PDF fictional")})
    assert response.status_code == 302
    assert _missing(answered, fx, group) == 0


def test_missing_evidence_is_one_open_item_on_the_group(fx, answered):  # noqa: F811
    group = _group_missing_evidence(answered, fx)
    open_rows = sum(1 for r in group.rows if r.is_open)
    assert group.open_count == open_rows + 1
    assert all(r.check in ("open", "done", "error") for r in group.rows)


def test_other_entity_cannot_set_a_group_source(fx, client_for, answered):  # noqa: F811
    group = _group_missing_evidence(answered, fx)
    url = reverse("datarequests:topic", args=[fx.entities["A"].id, "E1"])
    response = client_for(fx.users["user_b"]).post(url, {"action": "save", f"gs-{group.key}": "Not mine"})
    assert response.status_code in (403, 404)
    assert not Answer.objects.filter(entity=fx.entities["A"], source="Not mine").exists()


def test_group_shows_only_a_value_that_all_answers_share(fx, answered):  # noqa: F811
    group = next(g for g in _groups(answered, fx) if len(g.answered) >= 2)
    first, second = group.answered[0].answer, group.answered[1].answer
    for answer in group.answered:
        answer.answer.reason = ""
    first.reason = "Only this row"
    assert grid._shared([r.answer.reason for r in group.answered]) == ""
    second.reason = first.reason = ""
    assert grid._shared([r.answer.reason for r in group.answered]) == ""
    for answer in group.answered:
        answer.answer.reason = "Same for all"
    assert group.reason == "Same for all"
