"""Entity start page per theme and help in the input grid (SPEC 5.3 and 5.7, tasks/step-33-entity-start-and-grid-help.md)."""

from datetime import date

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from attachments.models import Attachment
from datarequests import grid
from datarequests.models import Answer
from datarequests.services import entity_status
from submissions import services as sub
from submissions.models import EntitySubmission, SubmissionStatus
from tests.test_calculations import answered, period, request_  # noqa: F401 (shared scenario fixtures)


def _page(client, fx, key="A"):
    return client.get(reverse("submissions:entity_detail", args=[fx.entities[key].id]))


def _grid_url(fx, key="A", topic="E1"):
    return reverse("datarequests:topic", args=[fx.entities[key].id, topic])


def _e1_answer(fx):
    return Answer.objects.get(entity=fx.entities["A"], requested_question__question__key="E1_1", site__name="Plant A1")


def _row_key(answer):
    return f"{answer.requested_question_id}-{answer.site_id or 0}-{answer.kind or '_'}"


def _submit(fx, request, theme):
    EntitySubmission.objects.create(entity=fx.entities["A"], theme=theme, period=request.period, status=SubmissionStatus.SUBMITTED)


# Next step and deadline (pure functions) ----------------------------------------------------------------------------

def _theme(theme, done, total, submitted=False):
    class S:  # a question status: complete or not
        def __init__(self, complete):
            self.complete, self.evidence_missing = complete, 0
    return sub.ThemeProgress(theme=theme, statuses=[S(i < done) for i in range(total)], submitted=submitted)


def test_next_step_starts_with_the_profile():
    step = sub.next_step([_theme("ESRS2", 1, 2), _theme("E1", 0, 5)], True, False)
    assert step == {"key": "entity.next.profile", "theme": "ESRS2", "open": 1}


def test_next_step_is_the_first_open_theme():
    themes = [_theme("ESRS2", 2, 2), _theme("E1", 5, 5, submitted=True), _theme("E3", 1, 4), _theme("S1", 0, 3)]
    assert sub.next_step(themes, True, False) == {"key": "entity.next.continue", "theme": "E3", "open": 3}


def test_next_step_submit_then_scope3_then_done():
    themes = [_theme("ESRS2", 2, 2), _theme("E1", 5, 5)]
    assert sub.next_step(themes, True, False)["key"] == "entity.next.submit"
    themes[1].submitted = True
    assert sub.next_step(themes, True, False)["key"] == "entity.next.scope3"
    assert sub.next_step(themes, True, True)["key"] == "entity.next.done"
    assert sub.next_step(themes, False, False)["key"] == "entity.next.done"


@pytest.mark.parametrize("today, expected", [
    (date(2027, 3, 22), {"key": "entity.deadline.days_left", "days": 9}),
    (date(2027, 3, 31), {"key": "entity.deadline.today", "days": 0}),
    (date(2027, 4, 3), {"key": "entity.deadline.days_late", "days": 3}),
])
def test_days_to_deadline(today, expected):
    assert sub.days_to_deadline(date(2027, 3, 31), today) == expected


# Start page ----------------------------------------------------------------------------------------------------------

def test_progress_per_theme_matches_the_question_statuses(fx, answered):
    statuses = entity_status(answered, fx.entities["A"])
    found = sub.progress(answered, fx.entities["A"], answered.period, statuses)
    assert [p.theme for p in found] == ["ESRS2", "E1"]
    for p in found:
        mine = [s for s in statuses if grid.topic_of(s.question) == p.theme]
        assert (p.total, p.done) == (len(mine), sum(1 for s in mine if s.complete))
        assert p.evidence_missing == sum(s.evidence_missing for s in mine)
    assert sum(p.total for p in found) == len(statuses)


def test_start_page_shows_a_block_per_theme_with_progress(fx, client_for, answered):
    page = _page(client_for(fx.users["user_a"]), fx).content.decode()
    e1 = next(p for p in sub.progress(answered, fx.entities["A"], answered.period, entity_status(answered, fx.entities["A"]))
              if p.theme == "E1")
    for text in ['id="theme-ESRS2"', 'id="theme-E1"', 'id="theme-scope3"', "Your next step",
                 f"{e1.done} of {e1.total} questions complete", "Show the questions", f'href="{_grid_url(fx)}"']:
        assert text in page, text
    assert page.index('id="theme-ESRS2"') < page.index('id="theme-E1"')


def test_start_page_shows_the_deadline(fx, client_for, answered):
    page = _page(client_for(fx.users["user_a"]), fx).content.decode()
    assert "31 Mar 2027" in page and "days left" in page  # the test runs before the deadline of the fixture


def test_submitted_theme_moves_the_next_step(fx, client_for, answered):
    _submit(fx, answered, "E1")
    page = _page(client_for(fx.users["manager_a"]), fx).content.decode()
    block = page[page.index('id="theme-E1"'):page.index('id="theme-scope3"')]
    assert "Submitted" in block and "Open E1 again" not in block  # only the group admin reopens
    assert "Enter and submit the scope 3 amounts" in page or "Start with the profile" in page


def test_only_the_manager_sees_submit_and_only_the_admin_reopen(fx, client_for, answered):
    assert "Submit E1" in _page(client_for(fx.users["manager_a"]), fx).content.decode()
    assert "Submit E1" not in _page(client_for(fx.users["user_a"]), fx).content.decode()
    _submit(fx, answered, "E1")
    assert "Open E1 again" in _page(client_for(fx.users["admin"]), fx).content.decode()


@pytest.mark.parametrize("role", ["user_a", "manager_a", "other_admin"])
def test_start_page_of_another_entity_is_refused(fx, client_for, answered, role):
    assert _page(client_for(fx.users[role]), fx, "B").status_code in (403, 404)


# Help and evidence in the grid ---------------------------------------------------------------------------------------

def test_grid_has_help_texts_and_open_counts(fx, client_for, answered):
    page = client_for(fx.users["user_a"]).get(_grid_url(fx)).content.decode()
    from core.texts import t

    # Step 75: the grid panel shows two headings (what and example); why and where stay on the detail screen.
    for text in [t("q.E1_1.what"), t("q.E1_1.example"), "Show only open rows", 'class="help-row"', "data-unsaved="]:
        assert text in page, text
    assert t("q.E1_1.why") not in page
    sections = grid.build(answered, fx.entities["A"], "E1")
    assert f"{sections[0].open_count} open" in page


def test_upload_from_the_grid_returns_to_the_grid(fx, client_for, answered):
    answer = _e1_answer(fx)
    client = client_for(fx.users["user_a"])
    page = client.get(_grid_url(fx)).content.decode()
    assert f'id="ev-{_row_key(answer)}"' in page
    back = f"{_grid_url(fx)}#help-{_row_key(answer)}"
    response = client.post(reverse("datarequests:evidence_add", args=[answer.id]),
                           {"file": SimpleUploadedFile("invoice.pdf", b"%PDF fictional"), "next": back})
    assert response.status_code == 302 and response["Location"] == back
    assert Attachment.objects.filter(linked_id=str(answer.id), original_name="invoice.pdf").exists()
    assert "invoice.pdf" in client.get(_grid_url(fx)).content.decode()


def test_upload_does_not_follow_a_link_to_another_site(fx, client_for, answered):
    answer = _e1_answer(fx)
    response = client_for(fx.users["user_a"]).post(reverse("datarequests:evidence_add", args=[answer.id]),
                                                   {"file": SimpleUploadedFile("a.pdf", b"%PDF"), "next": "https://example.org/"})
    assert response.status_code == 302 and "example.org" not in response["Location"]


def test_upload_from_the_grid_follows_rights_and_lock(fx, client_for, answered):
    answer = _e1_answer(fx)
    url = reverse("datarequests:evidence_add", args=[answer.id])
    for role in ["user_b", "reviewer", "auditor"]:
        assert client_for(fx.users[role]).post(url, {"file": SimpleUploadedFile("a.pdf", b"%PDF"), "next": "/"}).status_code == 403
    _submit(fx, answered, "E1")
    client = client_for(fx.users["user_a"])
    assert client.post(url, {"file": SimpleUploadedFile("a.pdf", b"%PDF"), "next": "/"}).status_code == 403
    assert 'id="ev-' + _row_key(answer) + '"' not in client.get(_grid_url(fx)).content.decode()
    assert not Attachment.objects.filter(linked_id=str(answer.id)).exists()


def test_failed_save_shows_the_error_summary(fx, client_for, answered):
    answer = _e1_answer(fx)
    page = client_for(fx.users["user_a"]).post(_grid_url(fx), {f"v-{_row_key(answer)}": "abc"}).content.decode()
    assert "Rows with an error: 1. Nothing was saved." in page
