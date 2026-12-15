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
    scope3_submitted_entities = models.JSONField(default=list, help_text="Ids of entities whose scope 3 amounts were submitted")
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
    SPEND = "spend_based", "Spend-based"
    AVERAGE_DATA = "average_data", "Average-data"


class Status(models.TextChoices):
    OK = "ok", "OK"
    FACTOR_MISSING = "factor_missing", "Factor missing"
    UNIT_MISMATCH = "unit_mismatch", "Unit mismatch"
    GOO_EXCEEDS = "goo_exceeds", "Guarantees of origin exceed purchase"
    RATE_MISSING = "rate_missing", "Exchange rate missing"
    EXPORTED_EXCEEDS = "exported_exceeds", "Electricity fed into the grid exceeds the electricity made"


class EmissionResult(models.Model):
    run = models.ForeignKey(CalculationRun, on_delete=models.PROTECT, related_name="emissions")
    entity = models.ForeignKey(Entity, on_delete=models.PROTECT, related_name="+")
    site = models.ForeignKey("datarequests.Site", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    answer = models.ForeignKey("datarequests.Answer", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    spend_line = models.ForeignKey("scope3.SpendLine", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    scope3_category = models.PositiveSmallIntegerField(null=True, blank=True)
    question_key = models.CharField(max_length=10, blank=True)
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
    exchange_rate = models.DecimalField(max_digits=24, decimal_places=12, null=True, blank=True)
    amount_usd = models.DecimalField(max_digits=30, decimal_places=12, null=True, blank=True)
    kg_co2e = models.DecimalField(max_digits=30, decimal_places=12, null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices)
    data_quality = models.CharField(max_length=30)
    entered_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    entered_at = models.DateTimeField()

    @property
    def current_question_key(self):
        """The v3 key of the question, also for lines of runs made before catalogue v3."""
        from datarequests.keys import current_key

        return current_key(self.question_key)

    class Meta:
        ordering = ["entity__name", "scope", "scope3_category", "question_key", "kind", "method", "id"]
        constraints = [
            models.CheckConstraint(
                name="result_from_answer_or_spend_line",
                condition=(models.Q(answer__isnull=False) & models.Q(spend_line__isnull=True))
                | (models.Q(answer__isnull=True) & models.Q(spend_line__isnull=False)),
            )
        ]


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


class BiogenicResult(models.Model):
    """Direct biogenic CO2 from burning fuels (E1 par. 31, ESRS26_E1-8_06), one row per fuel answer (step 58). Kept in
    its own table so that it can never be added to a scope total. Rows cannot be changed or deleted, like the run."""

    run = models.ForeignKey(CalculationRun, on_delete=models.PROTECT, related_name="biogenic")
    entity = models.ForeignKey(Entity, on_delete=models.PROTECT, related_name="+")
    site = models.ForeignKey("datarequests.Site", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    answer = models.ForeignKey("datarequests.Answer", on_delete=models.PROTECT, related_name="+")
    fuel = models.CharField(max_length=30)
    quantity = models.DecimalField(max_digits=30, decimal_places=12)
    unit = models.CharField(max_length=20)
    factor = models.ForeignKey("factors.EmissionFactor", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    factor_value = models.DecimalField(max_digits=30, decimal_places=12, null=True, blank=True)
    factor_unit = models.CharField(max_length=30, blank=True)
    factor_source = models.CharField(max_length=200, blank=True)
    kg_co2 = models.DecimalField(max_digits=30, decimal_places=12, null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices)
    data_quality = models.CharField(max_length=30)

    class Meta:
        ordering = ["entity__name", "fuel", "id"]
