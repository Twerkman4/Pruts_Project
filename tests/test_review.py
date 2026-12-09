"""Review and approval (SPEC 5.4, tasks/step-07-review.md)."""

from datetime import date
from decimal import Decimal

import pytest
from django.db import DatabaseError, transaction
from django.urls import reverse
from django_otp.plugins.otp_totp.models import TOTPDevice

from access.policy import AccessDenied, Action, decide
from accounts.models import RoleAssignment, User
from audit.models import AuditAction, AuditLogEntry
from calculations import services as calc
from core.texts import t
from review import services
from review.models import (
    ApprovalSignature,
    CommentReply,
    CommentStatusChange,
    EntityReview,
    PeriodApproval,
    ReviewComment,
)
from scope3 import services as scope3
from scope3.models import SpendLine
from submissions import services as submissions
from submissions.models import EntitySubmission
from tests.test_calculations import answered, period, request_  # noqa: F401  (pytest fixtures)
from tests.test_scope3 import amounts, group, short_list  # noqa: F401  (pytest fixtures)

MD, FM = "managing_director", "finance_manager"


@pytest.fixture
def finance(fx):
    """A second group admin (fictional), so two different people can approve."""
    user = User.objects.create_user(
        email="fiona.finance@example.test", tenant=fx.tenants["main"], full_name="Fiona Finance", password=fx.password,
        must_change_password=False,
    )
    TOTPDevice.objects.create(user=user, name="Fixture authenticator", confirmed=True)
    RoleAssignment.objects.create(user=user, role="group_admin", group=fx.groups["northwind"], valid_from=date(2026, 1, 1))
    return user


def _submit_energy(fx, key):
    entity = fx.entities[key]
    try:
        submissions.submit_entity(fx.users[f"manager_{key.lower()}"], entity)
    except submissions.IncompleteSubmission:  # the step 05 answers do not cover every question; lock directly
        from django.utils import timezone

        EntitySubmission.objects.update_or_create(
            entity=entity, period=fx.periods[("northwind", "fy2026")],
            defaults={"status": "submitted", "submitted_by": fx.users[f"manager_{key.lower()}"], "submitted_at": timezone.now()},
        )


@pytest.fixture
def submitted(fx, amounts):  # noqa: F811
    for key in ["A", "B"]:
        _submit_energy(fx, key)
        scope3.submit(fx.users[f"manager_{key.lower()}"], fx.entities[key], True)
    return fx


@pytest.fixture
def reviewed(fx, submitted):
    for key in ["A", "B"]:
        services.mark_reviewed(fx.users["admin"], fx.entities[key])
    return calc.run_calculation(fx.users["admin"], fx.groups["northwind"])


# Comments ------------------------------------------------------------------------------------------

def test_reviewer_comments_on_items_of_an_entity(fx, submitted):
    a = fx.entities["A"]
    line = SpendLine.objects.filter(entity=a).first()
    comment = services.add_comment(fx.users["reviewer"], a, "Is this amount without VAT?", "spend_line", line.id)
    assert comment.target_label.startswith(line.spend_category.name) and services.current_status(comment) == "open"
    general = services.add_comment(fx.users["admin"], a, "Please check the totals.")
    assert general.target_type == "entity" and general.target_id is None
    entry = AuditLogEntry.objects.filter(object_type="review.ReviewComment", action=AuditAction.CREATE).last()
    assert entry.new_value["text"] == "Please check the totals." and entry.actor == fx.users["admin"]


def test_comment_target_must_belong_to_the_entity(fx, submitted):
    line_b = SpendLine.objects.filter(entity=fx.entities["B"]).first()
    with pytest.raises(services.ReviewError, match="target"):
        services.add_comment(fx.users["reviewer"], fx.entities["A"], "x", "spend_line", line_b.id)
    with pytest.raises(services.ReviewError, match="text_required"):
        services.add_comment(fx.users["reviewer"], fx.entities["A"], "   ")


def test_comment_on_an_answer_and_a_result(fx, submitted):
    a = fx.entities["A"]
    run = calc.run_calculation(fx.users["admin"], fx.groups["northwind"])
    answer = a.answers.filter(requested_question__question__key="E3").first()
    c1 = services.add_comment(fx.users["reviewer"], a, "Meter reading photo?", "answer", answer.id)
    assert "E3" in c1.target_label and "18240" in c1.target_label
    row = run.emissions.filter(entity=a, spend_line__isnull=False).first()
    c2 = services.add_comment(fx.users["reviewer"], a, "Factor looks high.", "result", row.id)
    assert c2.target_label.startswith(f"Run {run.id}, scope 3")
    row_b = run.emissions.filter(entity=fx.entities["B"]).first()
    with pytest.raises(services.ReviewError):
        services.add_comment(fx.users["reviewer"], a, "x", "result", row_b.id)


@pytest.mark.parametrize("role", ["auditor", "manager_a", "user_a", "dual", "other_admin"])
def test_only_reviewer_and_admin_comment_and_close(fx, submitted, role):
    a = fx.entities["A"]
    comment = services.add_comment(fx.users["reviewer"], a, "Check.")
    with pytest.raises(AccessDenied):
        services.add_comment(fx.users[role], a, "x")
    with pytest.raises(AccessDenied):
        services.set_comment_status(fx.users[role], comment, "closed")


def test_entity_people_reply_also_when_locked(fx, submitted):
    a = fx.entities["A"]
    comment = services.add_comment(fx.users["reviewer"], a, "Is the gas meter reading from 31 December?")
    services.reply(fx.users["user_a"], comment, "Yes, read on 31 Dec 2026.")
    services.reply(fx.users["manager_a"], comment, "Confirmed.")
    assert comment.replies.count() == 2
    for role in ["auditor", "manager_b", "user_b", "other_admin"]:
        with pytest.raises(AccessDenied):
            services.reply(fx.users[role], comment, "x")


def test_comments_replies_and_status_cannot_change(fx, submitted):
    comment = services.add_comment(fx.users["reviewer"], fx.entities["A"], "Check.")
    services.reply(fx.users["user_a"], comment, "Done.")
    services.set_comment_status(fx.users["reviewer"], comment, "closed")
    for change in [
        lambda: ReviewComment.objects.filter(pk=comment.pk).update(text="changed"),
        lambda: ReviewComment.objects.filter(pk=comment.pk).delete(),
        lambda: CommentReply.objects.all().update(text="changed"),
        lambda: CommentStatusChange.objects.all().delete(),
    ]:
        with pytest.raises(DatabaseError), transaction.atomic():
            change()


def test_close_and_reopen_comment_is_logged(fx, submitted):
    comment = services.add_comment(fx.users["reviewer"], fx.entities["A"], "Check.")
    services.set_comment_status(fx.users["reviewer"], comment, "closed")
    services.set_comment_status(fx.users["admin"], comment, "open")
    entries = list(AuditLogEntry.objects.filter(object_type="review.ReviewComment", action=AuditAction.UPDATE).order_by("id"))
    assert [e.new_value["status"] for e in entries] == ["closed", "open"]
    with pytest.raises(services.ReviewError, match="status_unchanged"):
        services.set_comment_status(fx.users["admin"], comment, "open")


# Entity review --------------------------------------------------------------------------------------

def test_only_the_group_admin_marks_reviewed(fx, submitted):
    for role in ["reviewer", "auditor", "manager_a", "user_a", "other_admin"]:
        with pytest.raises(AccessDenied):
            services.mark_reviewed(fx.users[role], fx.entities["A"])
    services.mark_reviewed(fx.users["admin"], fx.entities["A"])
    assert services.review_status(fx.entities["A"], fx.periods[("northwind", "fy2026")]) == "reviewed"


def test_reviewed_needs_both_submissions_and_no_open_comments(fx, amounts):  # noqa: F811
    a, admin = fx.entities["A"], fx.users["admin"]
    with pytest.raises(services.ReviewError, match="not_submitted"):
        services.mark_reviewed(admin, a)
    _submit_energy(fx, "A")
    with pytest.raises(services.ReviewError, match="not_submitted"):
        services.mark_reviewed(admin, a)
    scope3.submit(fx.users["manager_a"], a, True)
    comment = services.add_comment(fx.users["reviewer"], a, "Check.")
    with pytest.raises(services.ReviewError, match="open_comments"):
        services.mark_reviewed(admin, a)
    services.set_comment_status(fx.users["reviewer"], comment, "closed")
    services.mark_reviewed(admin, a)


@pytest.mark.parametrize("part", ["energy", "scope3"])
def test_reopen_sets_review_back(fx, submitted, part):
    a, admin = fx.entities["A"], fx.users["admin"]
    services.mark_reviewed(admin, a)
    if part == "energy":
        submissions.reopen_entity(admin, a, "Gas reading was wrong.")
    else:
        scope3.reopen(admin, a, "Steel amount in wrong currency.")
    assert services.review_status(a, fx.periods[("northwind", "fy2026")]) == "in_review"
    entry = AuditLogEntry.objects.filter(object_type="review.EntityReview").last()
    assert entry.new_value["status"] == "in_review" and entry.reason


def test_reviewer_cannot_reopen(fx, submitted):
    for action in [Action.REOPEN_ENTITY, Action.REOPEN_SCOPE3]:
        assert not decide(fx.users["reviewer"], action, fx.entities["A"])


# Approval -------------------------------------------------------------------------------------------

def test_approval_needs_everything_ready(fx, finance, submitted):
    nw = fx.groups["northwind"]
    with pytest.raises(services.ReviewError, match="not_reviewed"):
        services.approve(fx.users["admin"], nw, MD)
    for key in ["A", "B"]:
        services.mark_reviewed(fx.users["admin"], fx.entities[key])
    with pytest.raises(services.ReviewError, match="run_outdated"):
        services.approve(fx.users["admin"], nw, MD)
    calc.run_calculation(fx.users["admin"], nw)
    services.add_comment(fx.users["reviewer"], fx.entities["B"], "Late remark.")
    with pytest.raises(services.ReviewError, match="open_comments"):
        services.approve(fx.users["admin"], nw, MD)


def test_two_different_people_approve_and_totals_are_fixed(fx, finance, reviewed):
    nw = fx.groups["northwind"]
    first = services.approve(fx.users["admin"], nw, MD)
    assert first.status == "pending" and first.run == reviewed
    with pytest.raises(services.ReviewError, match="already_signed"):
        services.approve(fx.users["admin"], nw, FM)
    with pytest.raises(services.ReviewError, match="capacity_taken"):
        services.approve(finance, nw, MD)
    approval = services.approve(finance, nw, FM)
    assert approval.status == "approved" and approval.approved_at is not None
    assert {s.capacity for s in approval.signatures.all()} == {MD, FM}
    a = str(fx.entities["A"].id)
    assert Decimal(approval.totals["entities"][a]["scope1"]) == Decimal("80.56576")
    assert Decimal(approval.totals["entities"][a]["scope3"]) == Decimal("356.152917030763361")
    assert services.approved_run_id(approval.period) == reviewed.id
    entries = AuditLogEntry.objects.filter(object_type="review.PeriodApproval", action=AuditAction.APPROVE)
    assert entries.count() == 2 and entries.last().new_value["status"] == "approved"
    with pytest.raises(services.ReviewError, match="already_approved"):
        services.approve(finance, nw, FM)


def test_newer_run_between_approvals_is_refused(fx, finance, reviewed):
    nw = fx.groups["northwind"]
    services.approve(fx.users["admin"], nw, MD)
    calc.run_calculation(fx.users["admin"], nw)
    with pytest.raises(services.ReviewError, match="newer_run"):
        services.approve(finance, nw, FM)


@pytest.mark.parametrize("role", ["reviewer", "auditor", "manager_a", "user_a", "other_admin"])
def test_only_group_admins_approve_and_withdraw(fx, reviewed, role):
    nw = fx.groups["northwind"]
    with pytest.raises(AccessDenied):
        services.approve(fx.users[role], nw, MD)
    with pytest.raises(AccessDenied):
        services.withdraw(fx.users[role], nw, "x")


def test_approval_locks_until_withdrawn(fx, finance, reviewed):
    nw, a, admin = fx.groups["northwind"], fx.entities["A"], fx.users["admin"]
    services.approve(admin, nw, MD)
    for action in [Action.REOPEN_ENTITY, Action.REOPEN_SCOPE3, Action.MARK_REVIEWED]:
        assert not decide(admin, action, a)
    with pytest.raises(AccessDenied):
        submissions.reopen_entity(admin, a, "Change needed.")
    with pytest.raises(scope3.Scope3Error, match="period_approved"):
        scope3.set_category_status(admin, fx.periods[("northwind", "fy2026")], 13, "not_relevant", "x")
    services.approve(finance, nw, FM)
    with pytest.raises(services.ReviewError):
        services.withdraw(admin, nw, " ")
    services.withdraw(admin, nw, "Auditor found a wrong meter reading.")
    assert decide(admin, Action.REOPEN_ENTITY, a)
    submissions.reopen_entity(admin, a, "Correct the meter reading.")
    entry = AuditLogEntry.objects.filter(object_type="review.PeriodApproval", action=AuditAction.UPDATE).last()
    assert entry.new_value["status"] == "withdrawn" and entry.reason == "Auditor found a wrong meter reading."
    assert PeriodApproval.objects.get().status == "withdrawn"


def test_signatures_cannot_change(fx, finance, reviewed):
    services.approve(fx.users["admin"], fx.groups["northwind"], MD)
    with pytest.raises(DatabaseError), transaction.atomic():
        ApprovalSignature.objects.all().delete()


# Screens and isolation ------------------------------------------------------------------------------

@pytest.mark.parametrize("role", ["user_a", "manager_a", "other_admin"])
def test_entity_a_cannot_see_or_answer_comments_of_b(fx, client_for, submitted, role):
    b = fx.entities["B"]
    comment = services.add_comment(fx.users["reviewer"], b, "Secret remark about B.")
    client = client_for(fx.users[role])
    assert client.get(reverse("review:entity", args=[b.id])).status_code == 403
    assert client.post(reverse("review:reply_add", args=[comment.id]), {"text": "x"}).status_code == 403
    assert client.post(reverse("review:comment_status", args=[comment.id, "closed"])).status_code == 403
    assert client.post(reverse("review:comment_add", args=[b.id]), {"target": "entity", "text": "x"}).status_code == 403
    assert client.post(reverse("review:mark", args=[b.id])).status_code == 403
    if role != "other_admin":
        page = client.get(reverse("review:entity", args=[fx.entities["A"].id])).content.decode()
        assert "Secret remark about B." not in page
    assert comment.replies.count() == 0


@pytest.mark.parametrize("role", ["reviewer", "auditor", "manager_a", "user_a", "other_admin"])
def test_group_approval_screens_refuse_non_admins(fx, client_for, reviewed, role):
    client = client_for(fx.users[role])
    nw = fx.groups["northwind"]
    assert client.post(reverse("review:approve", args=[nw.id]), {"capacity": MD}).status_code == 403
    assert client.post(reverse("review:withdraw", args=[nw.id]), {"reason": "x"}).status_code == 403
    expected = 200 if role in ("reviewer", "auditor") else 403
    assert client.get(reverse("review:group", args=[nw.id])).status_code == expected


def test_review_flow_on_screen(fx, client_for, finance, submitted):
    a, nw = fx.entities["A"], fx.groups["northwind"]
    reviewer = client_for(fx.users["reviewer"])
    line = SpendLine.objects.filter(entity=a).first()
    reviewer.post(reverse("review:comment_add", args=[a.id]), {"target": f"spend_line:{line.id}", "text": "Without VAT?"})
    comment = ReviewComment.objects.get()
    page = client_for(fx.users["user_a"]).get(reverse("scope3:entity", args=[a.id])).content.decode()
    assert t("review.badge", count=1) in page
    client_for(fx.users["user_a"]).post(reverse("review:reply_add", args=[comment.id]), {"text": "Yes, without VAT."})
    reviewer.post(reverse("review:comment_status", args=[comment.id, "closed"]))
    admin = client_for(fx.users["admin"])
    for key in ["A", "B"]:
        admin.post(reverse("review:mark", args=[fx.entities[key].id]))
    assert EntityReview.objects.filter(status="reviewed").count() == 2
    admin.post(reverse("calculations:start", args=[nw.id]))
    admin.post(reverse("review:approve", args=[nw.id]), {"capacity": MD})
    client_for(finance).post(reverse("review:approve", args=[nw.id]), {"capacity": FM})
    assert PeriodApproval.objects.get().status == "approved"
    page = reviewer.get(reverse("review:group", args=[nw.id])).content.decode()
    for text in [t("review.approval.approved"), "Ada Admin", "Fiona Finance", t("review.capacity.finance_manager")]:
        assert text in page, text
    page = reviewer.get(reverse("calculations:overview", args=[nw.id])).content.decode()
    assert t("review.approved_badge") in page
    page = reviewer.get(reverse("review:entity", args=[a.id])).content.decode()
    assert "Yes, without VAT." in page and t("review.comment_status.closed") in page


def test_reviewer_sees_comment_form_with_target_prefilled(fx, client_for, submitted):
    a = fx.entities["A"]
    line = SpendLine.objects.filter(entity=a).first()
    page = client_for(fx.users["reviewer"]).get(reverse("review:entity", args=[a.id]) + f"?target=spend_line:{line.id}").content.decode()
    assert f'value="spend_line:{line.id}" selected' in page
    page = client_for(fx.users["auditor"]).get(reverse("review:entity", args=[a.id])).content.decode()
    assert t("review.add_comment") not in page
