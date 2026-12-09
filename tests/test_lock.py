"""After submit: entity user and manager cannot change data. Only the group admin can reopen, with a reason, and it is logged."""

import pytest
from django.urls import reverse

from access.policy import AccessDenied
from audit.models import AuditAction, AuditLogEntry
from submissions.models import SubmissionStatus
from submissions.services import ReasonRequired, reopen_entity, save_note, submit_entity


@pytest.fixture
def submitted(fx):
    save_note(fx.users["user_a"], fx.entities["A"], "before submit")
    return submit_entity(fx.users["manager_a"], fx.entities["A"])


def test_submit_locks(fx, submitted):
    assert submitted.status == SubmissionStatus.SUBMITTED
    for role in ["user_a", "manager_a"]:
        with pytest.raises(AccessDenied):
            save_note(fx.users[role], fx.entities["A"], "after submit")


def test_locked_over_http(fx, client_for, submitted):
    for role in ["user_a", "manager_a"]:
        response = client_for(fx.users[role]).post(reverse("submissions:note_save", args=[fx.entities["A"].id]), {"text": "x"})
        assert response.status_code == 403
    assert fx.entities["A"].notes.get().text == "before submit"


def test_submit_twice_refused(fx, submitted):
    with pytest.raises(AccessDenied):
        submit_entity(fx.users["manager_a"], fx.entities["A"])


def test_only_group_admin_can_reopen(fx, submitted):
    for role in ["manager_a", "user_a", "reviewer", "auditor", "manager_b"]:
        with pytest.raises(AccessDenied):
            reopen_entity(fx.users[role], fx.entities["A"], "reason")


def test_reopen_needs_reason(fx, submitted):
    with pytest.raises(ReasonRequired):
        reopen_entity(fx.users["admin"], fx.entities["A"], "   ")


def test_reopen_with_reason_unlocks_and_is_logged(fx, client_for, submitted):
    response = client_for(fx.users["admin"]).post(
        reverse("submissions:reopen", args=[fx.entities["A"].id]), {"reason": "Correction of gas volume"}
    )
    assert response.status_code == 302
    entry = AuditLogEntry.objects.filter(action=AuditAction.REOPEN).get()
    assert entry.reason == "Correction of gas volume"
    assert entry.actor == fx.users["admin"]
    assert entry.old_value == {"status": "submitted"} and entry.new_value == {"status": "in_progress"}
    save_note(fx.users["user_a"], fx.entities["A"], "after reopen")
    assert fx.entities["A"].notes.get().text == "after reopen"


def test_reopen_without_reason_over_http_is_refused(fx, client_for, submitted):
    client_for(fx.users["admin"]).post(reverse("submissions:reopen", args=[fx.entities["A"].id]), {"reason": ""})
    fx.entities["A"].submissions.get().refresh_from_db()
    assert fx.entities["A"].submissions.get().status == SubmissionStatus.SUBMITTED


def test_lock_of_a_does_not_lock_b(fx, submitted):
    save_note(fx.users["user_b"], fx.entities["B"], "B is still open")
