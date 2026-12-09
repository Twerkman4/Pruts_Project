"""Review and approval (SPEC 5.4).

The group reviewer and group admin place comments on an entity's data; the entity replies. Comments, replies and
status changes are written once (database trigger). The group admin marks an entity as reviewed, and two group admins
(managing director and finance manager) approve the period. The approval fixes one calculation run.
"""

from django.conf import settings
from django.db import models

from tenancy.models import Entity, ReportingPeriod


class TargetType(models.TextChoices):
    ENTITY = "entity", "Entity"
    ANSWER = "answer", "Answer"
    SPEND_LINE = "spend_line", "Scope 3 amount"
    RESULT = "result", "Result line"


class ReviewComment(models.Model):
    """A comment on one item of one entity. The target is stored as type, id and a label written at the time, so the
    comment stays readable when the item is later changed or deleted."""

    entity = models.ForeignKey(Entity, on_delete=models.PROTECT, related_name="review_comments")
    period = models.ForeignKey(ReportingPeriod, on_delete=models.PROTECT, related_name="review_comments")
    target_type = models.CharField(max_length=20, choices=TargetType.choices)
    target_id = models.BigIntegerField(null=True, blank=True)
    target_label = models.CharField(max_length=300, blank=True)
    text = models.TextField()
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(
                name="comment_target_id_matches_type",
                condition=(models.Q(target_type="entity") & models.Q(target_id__isnull=True))
                | (~models.Q(target_type="entity") & models.Q(target_id__isnull=False)),
            ),
            models.CheckConstraint(name="comment_text_not_empty", condition=~models.Q(text="")),
        ]

    def __str__(self):
        return f"Comment {self.id} on {self.entity}"


class CommentReply(models.Model):
    comment = models.ForeignKey(ReviewComment, on_delete=models.PROTECT, related_name="replies")
    text = models.TextField()
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
        constraints = [models.CheckConstraint(name="reply_text_not_empty", condition=~models.Q(text=""))]

    def __str__(self):
        return f"Reply {self.id} to comment {self.comment_id}"


class CommentStatus(models.TextChoices):
    OPEN = "open", "Open"
    CLOSED = "closed", "Closed"


class CommentStatusChange(models.Model):
    """History of a comment's status. The latest row is the current status; no row means open."""

    comment = models.ForeignKey(ReviewComment, on_delete=models.PROTECT, related_name="status_changes")
    status = models.CharField(max_length=10, choices=CommentStatus.choices)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]


class ReviewStatus(models.TextChoices):
    IN_REVIEW = "in_review", "In review"
    REVIEWED = "reviewed", "Reviewed"


class EntityReview(models.Model):
    entity = models.ForeignKey(Entity, on_delete=models.PROTECT, related_name="reviews")
    period = models.ForeignKey(ReportingPeriod, on_delete=models.PROTECT, related_name="entity_reviews")
    status = models.CharField(max_length=20, choices=ReviewStatus.choices, default=ReviewStatus.IN_REVIEW)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    changed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["entity", "period"], name="one_review_per_entity_period")]

    def __str__(self):
        return f"Review {self.entity} / {self.period}"


class ApprovalStatus(models.TextChoices):
    PENDING = "pending", "Waiting for the second approval"
    APPROVED = "approved", "Approved"
    WITHDRAWN = "withdrawn", "Withdrawn"


class Capacity(models.TextChoices):
    MANAGING_DIRECTOR = "managing_director", "Managing director"
    FINANCE_MANAGER = "finance_manager", "Finance manager"


class PeriodApproval(models.Model):
    """Approval of the period's figures: one calculation run, signed by both capacities (two different people)."""

    period = models.ForeignKey(ReportingPeriod, on_delete=models.PROTECT, related_name="approvals")
    run = models.ForeignKey("calculations.CalculationRun", on_delete=models.PROTECT, related_name="approvals")
    totals = models.JSONField(help_text="Tonnes CO2e per scope, for the group and per entity, as approved")
    status = models.CharField(max_length=20, choices=ApprovalStatus.choices, default=ApprovalStatus.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    withdrawn_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    withdrawn_at = models.DateTimeField(null=True, blank=True)
    withdraw_reason = models.TextField(blank=True)

    class Meta:
        ordering = ["-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["period"], condition=~models.Q(status="withdrawn"), name="one_live_approval_per_period"
            ),
            models.CheckConstraint(name="withdrawn_needs_reason", condition=~models.Q(status="withdrawn") | ~models.Q(withdraw_reason="")),
        ]

    def __str__(self):
        return f"Approval {self.id} {self.period}"


class ApprovalSignature(models.Model):
    approval = models.ForeignKey(PeriodApproval, on_delete=models.PROTECT, related_name="signatures")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    capacity = models.CharField(max_length=30, choices=Capacity.choices)
    signed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(fields=["approval", "user"], name="one_signature_per_person"),
            models.UniqueConstraint(fields=["approval", "capacity"], name="one_signature_per_capacity"),
        ]
