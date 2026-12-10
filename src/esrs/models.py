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


class DatapointAnswer(models.Model):
    """The group's answer to one datapoint that has no screen of its own (SPEC 5.6), or to one part of it (for example
    one time horizon). The value is an exact decimal in the unit of the datapoint's data type."""

    period = models.ForeignKey(ReportingPeriod, on_delete=models.PROTECT, related_name="datapoint_answers")
    datapoint_id = models.CharField(max_length=40)
    part = models.CharField(max_length=20, blank=True)
    text = models.TextField(blank=True)
    value = models.DecimalField(max_digits=20, decimal_places=4, null=True, blank=True)
    not_applicable = models.BooleanField(default=False)
    reason = models.TextField(blank=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["datapoint_id", "part"]
        constraints = [
            models.UniqueConstraint(fields=["period", "datapoint_id", "part"], name="one_group_answer_per_datapoint_part"),
            models.CheckConstraint(name="group_answer_not_applicable_needs_reason", condition=models.Q(not_applicable=False) | ~models.Q(reason="")),
            models.CheckConstraint(name="datapoint_value_not_negative", condition=models.Q(value__isnull=True) | models.Q(value__gte=0)),
        ]

    def __str__(self):
        return f"{self.datapoint_id} {self.part}".strip()
