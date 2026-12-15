"""Submission per theme (step 32, tasks/step-32-submit-per-theme.md): each theme is submitted, locked and reopened on
its own; the profile is locked while any theme is submitted; the entity is Submitted when every theme is."""

import importlib

import pytest
from django.urls import reverse

from access.policy import AccessDenied, is_locked
from attachments.services import store_attachment
from audit.models import AuditAction, AuditLogEntry
from core.status import Lifecycle, entity_lifecycle
from datarequests import services as dr
from datarequests.grid import topic_of
from review.models import ReviewStatus
from review.services import _set_review, review_status
from submissions import services
from submissions.models import EntitySubmission, SubmissionStatus
from tests.test_datarequests import DEADLINE, approved_dma, invoice


@pytest.fixture
def media(tmp_path, settings):
    settings.STORAGES = {**settings.STORAGES, "default": {"BACKEND": "django.core.files.storage.FileSystemStorage", "OPTIONS": {"location": str(tmp_path)}}}


@pytest.fixture
def period(fx):
    return fx.periods[("northwind", "fy2026")]


@pytest.fixture
def request_(fx, period):
    approved_dma(fx, period, ("E1.1", "E3.1"))
    return dr.start_request(fx.users["admin"], fx.groups["northwind"], period, DEADLINE)


@pytest.fixture
def site(fx, request_):
    return dr.add_site(fx.users["user_a"], fx.entities["A"], "Plant A1", "production", "NL")


def answer(fx, request, entity, user, site, themes):
    """Answer every question of the given themes for one site, with evidence where it is required."""
    for status in dr.entity_status(request, entity):
        q = status.question
        if q.answer_type == "sites" or topic_of(q) not in themes:
            continue
        kwargs = {"site": site} if q.level == "site" else {}
        if q.answer_type == "text":  # the NACE code of the profile
            kwargs["text"] = "25.62"
            if q.key == "E1_12":  # country of the guarantees of origin (step 57)
                kwargs["text"] = "NL"
        else:
            kwargs["text"] = "Example Energy" if q.text_required else ""
        for i, kind in enumerate(dr.kind_keys_of(q, request) if q.answer_type != "text" and q.kinds else [""]):
            if q.answer_type != "text":
                kwargs.update(value="10" if i == 0 else "0", kind=kind)
            saved = dr.save_answer(user, entity, status.requested_question, **kwargs)
            if q.evidence_required:
                store_attachment(user, entity, invoice(), linked=saved)


@pytest.fixture
def e3_submitted(fx, request_, site, media):
    answer(fx, request_, fx.entities["A"], fx.users["user_a"], site, {"ESRS2", "E3"})
    return services.submit_entity(fx.users["manager_a"], fx.entities["A"], "E3")


def _rq(request, key):
    return request.requested_questions.get(question__key=key)


def test_the_themes_of_an_entity_come_from_its_questions(fx, period, request_):
    assert services.themes(fx.entities["A"], period) == ["E1", "E3"]


def test_a_theme_is_submitted_only_when_it_and_the_profile_are_complete(fx, request_, site, media):
    entity = fx.entities["A"]
    with pytest.raises(services.IncompleteSubmission):
        services.submit_entity(fx.users["manager_a"], entity, "E3")
    answer(fx, request_, entity, fx.users["user_a"], site, {"ESRS2", "E3"})
    assert services.theme_is_complete(request_, entity, "E3") and not services.theme_is_complete(request_, entity, "E1")
    submission = services.submit_entity(fx.users["manager_a"], entity, "E3")
    assert submission.status == SubmissionStatus.SUBMITTED and submission.theme == "E3"
    entry = AuditLogEntry.objects.filter(action=AuditAction.SUBMIT).get()
    assert entry.new_value == {"status": "submitted", "theme": "E3"}


def test_a_theme_without_questions_cannot_be_submitted(fx, request_):
    with pytest.raises(services.IncompleteSubmission, match="unknown_theme"):
        services.submit_entity(fx.users["manager_a"], fx.entities["A"], "E5")


def test_a_submitted_theme_locks_its_answers_and_not_the_others(fx, request_, site, e3_submitted):
    entity, user = fx.entities["A"], fx.users["user_a"]
    with pytest.raises(AccessDenied):
        dr.save_answer(user, entity, _rq(request_, "E3_2"), site=site, value="5")
    dr.save_answer(user, entity, _rq(request_, "E1_1"), site=site, value="100")  # E1 stays open


def test_the_profile_is_locked_while_any_theme_is_submitted(fx, request_, site, e3_submitted):
    entity = fx.entities["A"]
    with pytest.raises(AccessDenied):
        dr.add_site(fx.users["user_a"], entity, "Office A2", "office", "NL")
    services.reopen_entity(fx.users["admin"], entity, "E3", "Wrong meter reading.")
    dr.add_site(fx.users["user_a"], entity, "Office A2", "office", "NL")


def test_evidence_follows_the_lock_of_its_answer(fx, request_, site, e3_submitted):
    from datarequests.models import Answer

    withdrawn = Answer.objects.filter(entity=fx.entities["A"], requested_question__question__key="E3_1").first()
    with pytest.raises(AccessDenied):
        store_attachment(fx.users["user_a"], fx.entities["A"], invoice("late.pdf"), linked=withdrawn)


def test_the_entity_is_submitted_when_every_theme_is(fx, period, request_, site, e3_submitted):
    entity = fx.entities["A"]
    assert not is_locked(entity, period) and is_locked(entity, period, "E3") and not is_locked(entity, period, "E1")
    assert entity_lifecycle(entity, period) != Lifecycle.SUBMITTED
    answer(fx, request_, entity, fx.users["user_a"], site, {"E1"})
    services.submit_entity(fx.users["manager_a"], entity, "E1")
    assert is_locked(entity, period) and entity_lifecycle(entity, period) == Lifecycle.SUBMITTED


@pytest.mark.parametrize("role", ["manager_a", "user_a", "reviewer", "auditor", "manager_b"])
def test_only_the_group_admin_reopens_a_theme(fx, e3_submitted, role):
    with pytest.raises(AccessDenied):
        services.reopen_entity(fx.users[role], fx.entities["A"], "E3", "Correction.")


def test_reopening_a_theme_is_logged_and_resets_reviewed(fx, period, e3_submitted):
    entity, admin = fx.entities["A"], fx.users["admin"]
    _set_review(admin, entity, period, ReviewStatus.REVIEWED)
    with pytest.raises(services.ReasonRequired):
        services.reopen_entity(admin, entity, "E3", "  ")
    services.reopen_entity(admin, entity, "E3", "Wrong meter reading.")
    entry = AuditLogEntry.objects.filter(action=AuditAction.REOPEN).get()
    assert entry.reason == "Wrong meter reading." and entry.old_value == {"status": "submitted", "theme": "E3"}
    assert review_status(entity, period) == ReviewStatus.IN_REVIEW
    with pytest.raises(AccessDenied):  # E1 was never submitted
        services.reopen_entity(admin, entity, "E1", "Correction.")


def test_other_entities_are_not_locked_and_cannot_submit(fx, request_, e3_submitted):
    dr.add_site(fx.users["user_b"], fx.entities["B"], "Plant B1", "production", "DE")
    with pytest.raises(AccessDenied):
        services.submit_entity(fx.users["manager_b"], fx.entities["A"], "E1")


def test_submit_and_reopen_per_theme_over_http(fx, client_for, request_, site, media):
    entity = fx.entities["A"]
    answer(fx, request_, entity, fx.users["user_a"], site, {"ESRS2", "E3"})
    page = client_for(fx.users["manager_a"]).get(reverse("submissions:entity_detail", args=[entity.id])).content.decode()
    assert "Submit E3" in page and "Submit E1" in page
    assert client_for(fx.users["user_a"]).post(reverse("submissions:submit", args=[entity.id, "E3"])).status_code == 403
    assert client_for(fx.users["manager_a"]).post(reverse("submissions:submit", args=[entity.id, "E3"])).status_code == 302
    assert services.submitted_themes(entity, request_.period) == {"E3"}
    grid = client_for(fx.users["user_a"]).get(reverse("datarequests:topic", args=[entity.id, "E1"])).content.decode()
    assert 'class="badge locked">' not in grid  # E1 stays open
    profile = client_for(fx.users["user_a"]).get(reverse("datarequests:topic", args=[entity.id, "ESRS2"])).content.decode()
    assert "You can read this grid but not change it." in profile  # step 65: the profile is locked
    url = reverse("submissions:reopen", args=[entity.id, "E3"])
    assert client_for(fx.users["manager_a"]).post(url, {"reason": "x"}).status_code == 403
    assert client_for(fx.users["admin"]).post(url, {"reason": "Wrong meter reading."}).status_code == 302
    assert services.submitted_themes(entity, request_.period) == set()


def test_existing_submissions_move_to_every_theme(fx, period, request_):
    from django.apps import apps

    old = EntitySubmission.objects.create(entity=fx.entities["A"], period=period, theme="E1", status=SubmissionStatus.SUBMITTED)
    migration = importlib.import_module("submissions.migrations.0003_submission_per_theme")
    migration.copy_to_themes(apps, None)
    copies = EntitySubmission.objects.filter(entity=fx.entities["A"], period=period)
    assert {(c.theme, c.status) for c in copies} == {("E1", "submitted"), ("E3", "submitted")}
    assert old.pk in {c.pk for c in copies}
