from django.conf import settings
from django.db import models

from tenancy.models import Entity, ReportingPeriod


class SubmissionStatus(models.TextChoices):
    IN_PROGRESS = "in_progress", "In progress"
    SUBMITTED = "submitted", "Submitted"


class EntitySubmission(models.Model):
    """One record per entity per period. While status is 'submitted', the entity's data for the period is locked."""

    entity = models.ForeignKey(Entity, on_delete=models.PROTECT, related_name="submissions")
    period = models.ForeignKey(ReportingPeriod, on_delete=models.PROTECT, related_name="submissions")
    status = models.CharField(max_length=20, choices=SubmissionStatus.choices, default=SubmissionStatus.IN_PROGRESS)
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    submitted_at = models.DateTimeField(null=True, blank=True)
    reopened_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    reopened_at = models.DateTimeField(null=True, blank=True)
    reopen_reason = models.TextField(blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["entity", "period"], name="one_submission_per_entity_period")]

    @property
    def is_locked(self):
        return self.status == SubmissionStatus.SUBMITTED

    def __str__(self):
        return f"{self.entity} / {self.period}"


class EntityNote(models.Model):
    """Placeholder for entity data in step 02. It proves isolation and locking until real datapoints exist."""

    entity = models.ForeignKey(Entity, on_delete=models.PROTECT, related_name="notes")
    period = models.ForeignKey(ReportingPeriod, on_delete=models.PROTECT, related_name="notes")
    text = models.TextField(blank=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["entity", "period"], name="one_note_per_entity_period")]

    def __str__(self):
        return f"Note {self.entity} / {self.period}"
