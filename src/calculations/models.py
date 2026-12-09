"""A calculation run and its results. Results are written once and never changed (database trigger)."""

from django.conf import settings
from django.db import models

from tenancy.models import Entity, ReportingGroup, ReportingPeriod


class CalculationRun(models.Model):
    group = models.ForeignKey(ReportingGroup, on_delete=models.PROTECT, related_name="calculation_runs")
    period = models.ForeignKey(ReportingPeriod, on_delete=models.PROTECT, related_name="calculation_runs")
    data_request = models.ForeignKey("datarequests.DataRequest", on_delete=models.PROTECT, related_name="calculation_runs")
    libraries = models.JSONField(help_text="Factor libraries used: name, version, file hash")
    submitted_entities = models.JSONField(default=list, help_text="Ids of entities that were submitted when the run started")
    started_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    started_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]

    def __str__(self):
        return f"Run {self.id} {self.group} {self.period}"


class Method(models.TextChoices):
    DIRECT = "direct", "Direct"
    LOCATION = "location_based", "Location-based"
    MARKET = "market_based", "Market-based"


class Status(models.TextChoices):
    OK = "ok", "OK"
    FACTOR_MISSING = "factor_missing", "Factor missing"
    UNIT_MISMATCH = "unit_mismatch", "Unit mismatch"
    GOO_EXCEEDS = "goo_exceeds", "Guarantees of origin exceed purchase"


class EmissionResult(models.Model):
    run = models.ForeignKey(CalculationRun, on_delete=models.PROTECT, related_name="emissions")
    entity = models.ForeignKey(Entity, on_delete=models.PROTECT, related_name="+")
    site = models.ForeignKey("datarequests.Site", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    answer = models.ForeignKey("datarequests.Answer", on_delete=models.PROTECT, related_name="+")
    question_key = models.CharField(max_length=10)
    kind = models.CharField(max_length=30, blank=True)
    scope = models.PositiveSmallIntegerField()
    category = models.CharField(max_length=30)
    method = models.CharField(max_length=20, choices=Method.choices)
    quantity = models.DecimalField(max_digits=30, decimal_places=12)
    unit = models.CharField(max_length=20)
    factor = models.ForeignKey("factors.EmissionFactor", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    factor_value = models.DecimalField(max_digits=30, decimal_places=12, null=True, blank=True)
    factor_unit = models.CharField(max_length=30, blank=True)
    factor_source = models.CharField(max_length=200, blank=True)
    factor_basis = models.CharField(max_length=50, blank=True)
    kg_co2e = models.DecimalField(max_digits=30, decimal_places=12, null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices)
    data_quality = models.CharField(max_length=30)
    entered_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    entered_at = models.DateTimeField()

    class Meta:
        ordering = ["entity__name", "scope", "question_key", "kind", "method", "id"]


class EnergyResult(models.Model):
    run = models.ForeignKey(CalculationRun, on_delete=models.PROTECT, related_name="energy")
    entity = models.ForeignKey(Entity, on_delete=models.PROTECT, related_name="+")
    site = models.ForeignKey("datarequests.Site", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    answer = models.ForeignKey("datarequests.Answer", on_delete=models.PROTECT, related_name="+")
    carrier = models.CharField(max_length=30)
    quantity = models.DecimalField(max_digits=30, decimal_places=12)
    unit = models.CharField(max_length=20)
    mwh = models.DecimalField(max_digits=30, decimal_places=12, null=True, blank=True)
    renewable_mwh = models.DecimalField(max_digits=30, decimal_places=12, default=0)
    status = models.CharField(max_length=20, choices=Status.choices)

    class Meta:
        ordering = ["entity__name", "carrier", "id"]
