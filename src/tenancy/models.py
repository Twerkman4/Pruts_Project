from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.core.exceptions import ValidationError
from django.db import models

from core.texts import t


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
    code = models.CharField(max_length=20, blank=True, help_text="Short code of the top node, for example NL10 (SPEC 5.1, step 82)")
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

    @property
    def cons_name(self):
        """The consolidated node, as in OneStream (SPEC 5.1, step 45): 'Northwind Group (cons)'."""
        return t("consolidation.cons_name", name=self.name)


class UnitProcess(models.TextChoices):
    """What a sub-consolidation does in the tool (SPEC 5.1, step 82). Only the DMA scope is stored: the group is always
    the group report and an entity is always 'detailed information only'."""

    NONE = "none", "Adds up only"
    DMA_SCOPE = "dma_scope", "DMA scope"


class ConsolidationUnit(models.Model):
    """A sub-consolidation in the group's tree (for example one business line). It holds no data of its own:
    its figures are the sum of the entities under it. A unit can hang under another unit (SPEC 5.1)."""

    group = models.ForeignKey(ReportingGroup, on_delete=models.PROTECT, related_name="units")
    name = models.CharField(max_length=200)
    code = models.CharField(max_length=20, blank=True, help_text="Short code, for example NL20 (SPEC 5.1, step 82)")
    process = models.CharField(
        max_length=12, choices=UnitProcess.choices, default=UnitProcess.NONE,
        help_text="Whether this sub-consolidation holds the DMA scope for the entities under it (SPEC 5.1, step 82)",
    )
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="children")
    # Step 85: a sub-consolidation without its own DMA follows the DMA of a DMA scope elsewhere in the tree.
    dma_from = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="dma_followers",
        help_text="The DMA scope whose DMA this sub-consolidation follows (SPEC 5.2, step 85)",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["group", "name"], name="unique_unit_name_per_group"),
            models.UniqueConstraint(fields=["group", "code"], condition=~models.Q(code=""), name="unique_unit_code_per_group"),
        ]

    @property
    def is_dma_scope(self):
        return self.process == UnitProcess.DMA_SCOPE

    @property
    def label(self):
        """Code and name, for example 'NL20 Group NL Holdco' (step 82)."""
        return f"{self.code} {self.name}" if self.code else self.name

    @property
    def cons_name(self):
        """The consolidated node, as in OneStream (SPEC 5.1, step 45): 'Holding A (cons)'."""
        return t("consolidation.cons_name", name=self.name)

    def clean(self):
        if self.parent_id is not None:
            if self.parent.group_id != self.group_id:
                raise ValidationError({"parent": t("consolidation.error.parent_other_group")})
            node = self.parent
            while node is not None:  # no unit may end up under itself
                if self.pk is not None and node.pk == self.pk:
                    raise ValidationError({"parent": t("consolidation.error.cycle")})
                node = node.parent
        self._check_one_dma_scope_per_path()
        self._check_dma_from()

    def _check_dma_from(self):
        """DMA from (step 85): only a sub-consolidation that is not a DMA scope itself and has none above it; it points
        to a DMA scope of the same group that does not hang above it. A DMA scope that others follow keeps its process."""
        if self.dma_from_id is not None:
            target = self.dma_from
            if target.group_id != self.group_id:
                raise ValidationError({"dma_from": t("consolidation.error.dma_from_other_group")})
            if not target.is_dma_scope:
                raise ValidationError({"dma_from": t("consolidation.error.dma_from_not_scope")})
            if self.is_dma_scope or (self.parent_id is not None and any(u.is_dma_scope for u in self.parent.ancestors_and_self())):
                raise ValidationError({"dma_from": t("consolidation.error.dma_from_has_scope")})
            if target.pk in {u.pk for u in self.ancestors()}:
                raise ValidationError({"dma_from": t("consolidation.error.dma_from_above")})
        if self.pk is not None and not self.is_dma_scope and self.dma_followers.exists():
            raise ValidationError({"process": t("consolidation.error.process_has_followers")})

    def _check_one_dma_scope_per_path(self):
        """A DMA scope never sits under another DMA scope (SPEC 5.1, step 82): each entity has one DMA context.
        Checked for the unit itself and for every unit below it, so a move cannot create a nested pair either."""
        above = self.parent_id is not None and any(u.is_dma_scope for u in self.parent.ancestors_and_self())
        below = False
        if self.pk is not None:
            from .structure import descendant_unit_ids

            ids = descendant_unit_ids(self) - {self.pk}
            below = ConsolidationUnit.objects.filter(pk__in=ids, process=UnitProcess.DMA_SCOPE).exists()
        if (above and (self.is_dma_scope or below)) or (self.is_dma_scope and below):
            raise ValidationError({"process" if self.is_dma_scope else "parent": t("consolidation.error.dma_scope_nested")})

    def ancestors_and_self(self):
        return [self, *self.ancestors()]

    def ancestors(self):
        node, out = self.parent, []
        while node is not None:
            out.append(node)
            node = node.parent
        return out

    @property
    def tenant_id(self):
        return self.group.tenant_id

    def __str__(self):
        return self.name


class Entity(models.Model):
    group = models.ForeignKey(ReportingGroup, on_delete=models.PROTECT, related_name="entities")
    name = models.CharField(max_length=200)
    code = models.CharField(max_length=20, blank=True, help_text="Short code, for example NL01 (SPEC 5.1, step 82)")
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
    unit = models.ForeignKey(ConsolidationUnit, null=True, blank=True, on_delete=models.PROTECT, related_name="entities")
    # Step 84b: the entity has a DMA of its own (SPEC 5.1, 5.2). Set by the group admin; the screens follow in step 85b.
    own_dma = models.BooleanField(default=False, help_text="This entity has its own DMA (SPEC 5.2, step 84b)")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = "entities"
        constraints = [
            models.UniqueConstraint(fields=["group", "name"], name="unique_entity_name_per_group"),
            models.UniqueConstraint(fields=["group", "code"], condition=~models.Q(code=""), name="unique_entity_code_per_group"),
            models.CheckConstraint(
                condition=models.Q(ownership_share__gte=0) & models.Q(ownership_share__lte=100),
                name="entity_ownership_share_between_0_and_100",
            ),
        ]

    def clean(self):
        if self.unit_id is not None and self.unit.group_id != self.group_id:
            raise ValidationError({"unit": t("consolidation.error.unit_other_group")})

    def units(self):
        """The units this entity sits in, nearest first."""
        return [self.unit, *self.unit.ancestors()] if self.unit_id else []

    @property
    def label(self):
        """Code and name, for example 'NL01 Netherlands MU' (step 82)."""
        return f"{self.code} {self.name}" if self.code else self.name

    @property
    def dma_node(self):
        """The sub-consolidation that holds the DMA scope for this entity: the nearest one above it, or None.
        Derived, never stored, so moving an entity in the tree moves its DMA context (SPEC 5.1, step 82)."""
        for unit in self.units():
            if unit.is_dma_scope:
                return unit
            if unit.dma_from_id is not None:  # step 85: the nearest unit above that follows another DMA scope
                return unit.dma_from
        return None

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
    # The period this one was filled from (SPEC 5.11, step 41). Empty when it was not.
    started_from = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["group", "name"], name="unique_period_name_per_group"),
            models.CheckConstraint(condition=models.Q(end_date__gt=models.F("start_date")), name="period_end_after_start"),
        ]

    @property
    def materiality_assessment(self):
        """The DMA of the group for this period (the one without a sub-consolidation, step 84), or None."""
        return self.materiality_assessments.filter(unit__isnull=True, entity__isnull=True).first()

    def previous(self):
        """The period of the group that ends last before this one starts (SPEC 5.11)."""
        return (ReportingPeriod.objects.filter(group_id=self.group_id, end_date__lt=self.start_date)
                .order_by("-end_date").first())

    def __str__(self):
        return self.name
