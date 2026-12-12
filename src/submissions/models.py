from django.conf import settings
from django.db import models

from tenancy.models import Entity, ReportingPeriod


class SubmissionStatus(models.TextChoices):
    IN_PROGRESS = "in_progress", "In progress"
    SUBMITTED = "submitted", "Submitted"


class EntitySubmission(models.Model):
    """One record per entity, period and theme (step 32; SPEC 5.3). While its status is 'submitted', the answers of that
    theme are locked for the entity. The profile (sites, NACE codes) is locked while any theme is submitted. The theme
    is the topic of the question (E1, E3, S1, ...), as in the input grid."""

    entity = models.ForeignKey(Entity, on_delete=models.PROTECT, related_name="submissions")
    period = models.ForeignKey(ReportingPeriod, on_delete=models.PROTECT, related_name="submissions")
    theme = models.CharField(max_length=10)
    status = models.CharField(max_length=20, choices=SubmissionStatus.choices, default=SubmissionStatus.IN_PROGRESS)
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    submitted_at = models.DateTimeField(null=True, blank=True)
    reopened_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    reopened_at = models.DateTimeField(null=True, blank=True)
    reopen_reason = models.TextField(blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["entity", "period", "theme"], name="one_submission_per_entity_period_theme")]

    @property
    def is_locked(self):
        return self.status == SubmissionStatus.SUBMITTED

    def __str__(self):
        return f"{self.entity} / {self.period} / {self.theme}"

