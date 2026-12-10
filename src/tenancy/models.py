from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class Tenant(models.Model):
    """A customer of the tool. Today there is one tenant: our own company."""

    name = models.CharField(max_length=200, unique=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class ConsolidationApproach(models.TextChoices):
    FINANCIAL_CONTROL = "financial_control", "Financial control"
    OPERATIONAL_CONTROL = "operational_control", "Operational control"
    EQUITY_SHARE = "equity_share", "Equity share"


class ReportingGroup(models.Model):
    """The group that prepares one consolidated sustainability statement."""

    tenant = models.ForeignKey(Tenant, on_delete=models.PROTECT, related_name="groups")
    name = models.CharField(max_length=200)
    country = models.CharField(max_length=2, help_text="ISO 3166-1 alpha-2 country code")
    reporting_currency = models.CharField(max_length=3, help_text="ISO 4217 currency code")
    consolidation_approach = models.CharField(
        max_length=32, choices=ConsolidationApproach.choices, default=ConsolidationApproach.FINANCIAL_CONTROL
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["tenant", "name"], name="unique_group_name_per_tenant")]

    def __str__(self):
        return self.name


class Entity(models.Model):
    group = models.ForeignKey(ReportingGroup, on_delete=models.PROTECT, related_name="entities")
    name = models.CharField(max_length=200)
    country = models.CharField(max_length=2)
    local_currency = models.CharField(max_length=3)
    legal_identifier = models.CharField(max_length=100, blank=True)
    is_active = models.BooleanField(default=True)
    ownership_share = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("100.00"),
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("100"))],
        help_text="Percentage owned by the group",
    )
    # Flat structure for now; the field exists so a hierarchy can be added later without a data migration.
    parent_entity = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="child_entities"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = "entities"
        constraints = [
            models.UniqueConstraint(fields=["group", "name"], name="unique_entity_name_per_group"),
            models.CheckConstraint(
                condition=models.Q(ownership_share__gte=0) & models.Q(ownership_share__lte=100),
                name="entity_ownership_share_between_0_and_100",
            ),
        ]

    @property
    def tenant_id(self):
        return self.group.tenant_id

    def __str__(self):
        return self.name


class PeriodStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    OPEN = "open", "Open"
    CLOSED = "closed", "Closed"


class ReportingPeriod(models.Model):
    """One reporting period for the whole group."""

    group = models.ForeignKey(ReportingGroup, on_delete=models.PROTECT, related_name="periods")
    name = models.CharField(max_length=50)
    start_date = models.DateField()
    end_date = models.DateField()
    status = models.CharField(max_length=10, choices=PeriodStatus.choices, default=PeriodStatus.DRAFT)
    esrs_version = models.CharField(max_length=100, help_text="For example 'Delegated Regulation (EU) 2026/1563'")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["group", "name"], name="unique_period_name_per_group"),
            models.CheckConstraint(condition=models.Q(end_date__gt=models.F("start_date")), name="period_end_after_start"),
        ]

    def __str__(self):
        return self.name
