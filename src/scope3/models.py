"""Scope 3 by manual entry of amounts (SPEC 6.2 and 6.3).

The group decides per period which of the 15 GHG Protocol categories are relevant and keeps a short list of spend
categories, each linked to one scope 3 category and one Cornerstone sector. Entities enter yearly amounts per spend
category and submit them separately from the energy questions.
"""

from django.conf import settings
from django.db import models

from tenancy.models import Entity, ReportingGroup, ReportingPeriod

# GHG Protocol scope 3 categories and how the tool handles them (owner decisions, 9 and 15 December 2026, SPEC 6.2 and 6.7).
SPEND_BASED = {1, 2, 4, 5, 6, 7, 8}
ENERGY_BASED = {3}
# Categories 9 to 15: each has its own input and method (SPEC 6.7). Without a factor the result is "factor missing".
DOWNSTREAM_METHODS = {
    9: "distance_based",
    10: "reported_or_average",
    11: "use_phase",
    12: "end_of_life",
    13: "leased_energy",
    14: "franchise",
    15: "investment",
}
NUMBERS = range(1, 16)


def method_for(number):
    if number in SPEND_BASED:
        return "spend_based"
    if number in ENERGY_BASED:
        return "average_data"
    return DOWNSTREAM_METHODS.get(number, "none")


class CategoryStatus(models.TextChoices):
    RELEVANT = "relevant", "Relevant"
    NOT_RELEVANT = "not_relevant", "Not relevant"
    NOT_CALCULATED = "not_calculated", "Not calculated yet"


class Scope3Category(models.Model):
    period = models.ForeignKey(ReportingPeriod, on_delete=models.PROTECT, related_name="scope3_categories")
    number = models.PositiveSmallIntegerField()
    status = models.CharField(max_length=20, choices=CategoryStatus.choices)
    reason = models.TextField(blank=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    updated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["number"]
        constraints = [
            models.UniqueConstraint(fields=["period", "number"], name="one_scope3_category_per_period"),
            models.CheckConstraint(condition=models.Q(number__gte=1, number__lte=15), name="scope3_number_1_to_15"),
            models.CheckConstraint(
                condition=~models.Q(status="not_relevant") | ~models.Q(reason=""), name="not_relevant_needs_reason"
            ),
        ]

    @property
    def method(self):
        return method_for(self.number)

    def __str__(self):
        return f"Scope 3 category {self.number} {self.period}"


class SpendCategory(models.Model):
    """One line of the group's short list. Name can change; scope 3 category and sector cannot (turn it off instead)."""

    group = models.ForeignKey(ReportingGroup, on_delete=models.PROTECT, related_name="spend_categories")
    name = models.CharField(max_length=100)
    scope3_number = models.PositiveSmallIntegerField()
    sector_code = models.CharField(max_length=10, help_text="Cornerstone EEIO sector code")
    is_active = models.BooleanField(default=True)
    # A rest category such as "Other goods": an amount needs a description (step 34, SPEC 6.3)
    requires_description = models.BooleanField(default=False)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["scope3_number", "name"]
        constraints = [
            models.UniqueConstraint(fields=["group", "name"], name="unique_spend_category_name_per_group"),
            models.CheckConstraint(condition=models.Q(scope3_number__in=sorted(SPEND_BASED)), name="spend_category_number_is_spend_based"),
        ]

    def __str__(self):
        return self.name


class LineLabel(models.TextChoices):
    MEASURED = "measured", "Measured"
    ESTIMATED = "estimated", "Estimated"


class SpendLine(models.Model):
    """A yearly amount paid to third parties, without VAT, for one spend category and supplier country."""

    entity = models.ForeignKey(Entity, on_delete=models.PROTECT, related_name="spend_lines")
    period = models.ForeignKey(ReportingPeriod, on_delete=models.PROTECT, related_name="spend_lines")
    spend_category = models.ForeignKey(SpendCategory, on_delete=models.PROTECT, related_name="lines")
    amount = models.DecimalField(max_digits=20, decimal_places=2)
    currency = models.CharField(max_length=3)
    supplier_country = models.CharField(max_length=3, help_text="ISO 3166-1 alpha-3")
    description = models.CharField(max_length=300, blank=True)
    label = models.CharField(max_length=20, choices=LineLabel.choices)
    reason = models.TextField(blank=True)
    entered_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    entered_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["spend_category__scope3_number", "spend_category__name", "id"]
        constraints = [
            models.CheckConstraint(condition=models.Q(amount__gt=0), name="spend_amount_positive"),
            models.CheckConstraint(condition=models.Q(label="measured") | ~models.Q(reason=""), name="estimated_spend_needs_reason"),
        ]

    def __str__(self):
        return f"{self.spend_category} {self.amount} {self.currency} {self.supplier_country}"


class SubmissionStatus(models.TextChoices):
    IN_PROGRESS = "in_progress", "In progress"
    SUBMITTED = "submitted", "Submitted"


class Scope3Submission(models.Model):
    """Separate from the energy submission. While submitted, the entity's amounts for the period are locked."""

    entity = models.ForeignKey(Entity, on_delete=models.PROTECT, related_name="scope3_submissions")
    period = models.ForeignKey(ReportingPeriod, on_delete=models.PROTECT, related_name="scope3_submissions")
    status = models.CharField(max_length=20, choices=SubmissionStatus.choices, default=SubmissionStatus.IN_PROGRESS)
    third_party_confirmed = models.BooleanField(default=False)
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    submitted_at = models.DateTimeField(null=True, blank=True)
    reopened_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    reopened_at = models.DateTimeField(null=True, blank=True)
    reopen_reason = models.TextField(blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["entity", "period"], name="one_scope3_submission_per_entity_period")]

    @property
    def is_locked(self):
        return self.status == SubmissionStatus.SUBMITTED

    def __str__(self):
        return f"Scope 3 {self.entity} / {self.period}"
