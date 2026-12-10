"""Phase-in choices of the group per reporting period (SPEC 5.6, step 12). The datapoints themselves are not stored:
they are read from the reference file (catalogue.py)."""

from django.conf import settings
from django.db import models

from tenancy.models import ReportingPeriod


class PhaseInChoice(models.Model):
    """The group admin leaves out a datapoint that has a phase-in. One row per period and datapoint; never deleted."""

    period = models.ForeignKey(ReportingPeriod, on_delete=models.PROTECT, related_name="phase_in_choices")
    datapoint_id = models.CharField(max_length=40)
    omitted = models.BooleanField(default=True)
    reason = models.TextField(blank=True)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    changed_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["period", "datapoint_id"], name="one_phase_in_choice_per_datapoint"),
            models.CheckConstraint(name="omitted_needs_reason", condition=models.Q(omitted=False) | ~models.Q(reason="")),
        ]

    def __str__(self):
        return f"{self.datapoint_id} {'omitted' if self.omitted else 'reported'} ({self.period})"
