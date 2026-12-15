"""Responsible name per question and the question list in Excel (SPEC 5.3, tasks/step-35-responsible-and-question-list.md)."""

from io import BytesIO

import pytest
from django.urls import reverse
from openpyxl import load_workbook

from audit.models import AuditAction, AuditLogEntry
from core.texts import t
from datarequests import grid
from datarequests.models import QuestionResponsible
from submissions.models import EntitySubmission, SubmissionStatus
from tests.test_calculations import answered, period, request_  # noqa: F401 (shared scenario fixtures)


def _rq(request, key):
    return request.requested_questions.get(question__key=key)


def _save_url(fx, key="A"):
    return reverse("datarequests:responsibles_save", args=[fx.entities[key].id])


def _list_url(fx, key="A"):
    return reverse("datarequests:question_list", args=[fx.entities[key].id])


def test_names_are_saved_changed_removed_and_logged(fx, client_for, answered):
    client = client_for(fx.users["user_a"])
    rq = _rq(answered, "E1_1")
    assert client.post(_save_url(fx), {f"resp-{rq.id}": "Anna (facility)"}).status_code == 302
    assert QuestionResponsible.objects.get(entity=fx.entities["A"], requested_question=rq).name == "Anna (facility)"
    client.post(_save_url(fx), {f"resp-{rq.id}": "Ben"})
    client.post(_save_url(fx), {f"resp-{rq.id}": ""})
    assert not QuestionResponsible.objects.exists()
    log = AuditLogEntry.objects.filter(object_type="datarequests.QuestionResponsible").order_by("id")
    assert [e.action for e in log] == [AuditAction.CREATE, AuditAction.UPDATE, AuditAction.DELETE]
    assert log[1].old_value["name"] == "Anna (facility)" and log[1].new_value["name"] == "Ben"


def test_start_page_shows_the_name_field(fx, client_for, answered):
    rq = _rq(answered, "E1_1")
    QuestionResponsible.objects.create(entity=fx.entities["A"], requested_question=rq, name="Anna", updated_by=fx.users["user_a"])
    page = client_for(fx.users["user_a"]).get(reverse("submissions:entity_detail", args=[fx.entities["A"].id])).content.decode()
    assert f'name="resp-{rq.id}" value="Anna"' in page and "Save names" in page
    group_page = client_for(fx.users["reviewer"]).get(reverse("submissions:entity_detail", args=[fx.entities["A"].id])).content.decode()
    assert f'name="resp-{rq.id}"' not in group_page and "Anna" in group_page


@pytest.mark.parametrize("role", ["user_b", "manager_b", "other_admin"])
def test_other_entities_cannot_read_or_change_names(fx, client_for, answered, role):
    rq = _rq(answered, "E1_1")
    client = client_for(fx.users[role])
    assert client.post(_save_url(fx), {f"resp-{rq.id}": "X"}).status_code in (403, 404)
    assert client.get(_list_url(fx)).status_code in (403, 404)
    assert not QuestionResponsible.objects.exists()


@pytest.mark.parametrize("role", ["reviewer", "auditor"])  # step 53: the group admin may fill in for the entity
def test_group_roles_cannot_change_names(fx, client_for, answered, role):
    rq = _rq(answered, "E1_1")
    assert client_for(fx.users[role]).post(_save_url(fx), {f"resp-{rq.id}": "X"}).status_code in (403, 404)
    assert not QuestionResponsible.objects.exists()


def test_names_are_locked_with_the_theme(fx, client_for, answered):
    EntitySubmission.objects.create(entity=fx.entities["A"], theme="E1", period=answered.period, status=SubmissionStatus.SUBMITTED)
    rq = _rq(answered, "E1_1")
    assert client_for(fx.users["user_a"]).post(_save_url(fx), {f"resp-{rq.id}": "X"}).status_code == 403


def test_question_list_has_the_grid_rows_in_the_same_order(fx, client_for, answered):
    rq = _rq(answered, "E1_1")
    QuestionResponsible.objects.create(entity=fx.entities["A"], requested_question=rq, name="Anna", updated_by=fx.users["user_a"])
    response = client_for(fx.users["user_a"]).get(_list_url(fx))
    assert response.status_code == 200 and response["Content-Type"].startswith("application/vnd.openxmlformats")
    book = load_workbook(BytesIO(response.content))
    assert book.sheetnames == [t("grid.topic.ESRS2"), t("grid.topic.E1")]
    sheet = book[t("grid.topic.E1")]
    header = [c.value for c in sheet[1]]
    assert header[-5:] == ["Value", "Text", "Data quality", "Source", "Explanation"]  # the paste order of the grid (step 68)
    rows = list(sheet.iter_rows(min_row=2, values_only=True))
    expected = [r for r in grid.build(answered, fx.entities["A"], "E1")[0].rows]
    assert len(rows) == len(expected)
    assert [r[0] for r in rows] == [t(f"q.{e.question.key}.title") for e in expected]
    first = rows[[i for i, e in enumerate(expected) if e.requested_question == rq and e.site and e.site.name == "Plant A1"][0]]
    assert first[1] == "Plant A1" and first[4] == "Anna" and first[7] == "412.350"  # the notation of the user
    assert AuditLogEntry.objects.filter(action=AuditAction.EXPORT, new_value__export="question_list").exists()
