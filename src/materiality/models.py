from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from tenancy.models import ConsolidationUnit, Entity, ReportingGroup, ReportingPeriod

SCORE_VALIDATORS = [MinValueValidator(1), MaxValueValidator(5)]


class CatalogueStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    RELEASED = "released", "Released"


class TopicCatalogue(models.Model):
    """The list of topics and sub-topics from ESRS 1 Appendix A for one ESRS version.

    Reference data shared by all tenants, loaded from a file in reference/. Read-only after release
    (enforced in the database, see migration 0002).
    """

    name = models.CharField(max_length=200)
    esrs_version = models.CharField(max_length=100, unique=True)
    source = models.CharField(max_length=500)
    source_url = models.URLField(blank=True)
    file_sha256 = models.CharField(max_length=64)
    status = models.CharField(max_length=10, choices=CatalogueStatus.choices, default=CatalogueStatus.DRAFT)
    released_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.name} ({self.esrs_version})"


class Topic(models.Model):
    catalogue = models.ForeignKey(TopicCatalogue, on_delete=models.PROTECT, related_name="topics")
    code = models.CharField(max_length=10)
    name = models.CharField(max_length=200)
    source_label = models.CharField(max_length=200)
    note = models.TextField(blank=True)
    order = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ["order"]
        constraints = [models.UniqueConstraint(fields=["catalogue", "code"], name="unique_topic_code_in_catalogue")]

    def __str__(self):
        return f"{self.code} {self.name}"


class SubTopic(models.Model):
    topic = models.ForeignKey(Topic, on_delete=models.PROTECT, related_name="sub_topics")
    code = models.CharField(max_length=10)
    name = models.TextField()
    note = models.TextField(blank=True)
    order = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ["topic__order", "order"]
        constraints = [models.UniqueConstraint(fields=["topic", "code"], name="unique_sub_topic_code_in_topic")]

    def __str__(self):
        return f"{self.code} {self.name}"


class AssessmentStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    APPROVED = "approved", "Approved"


class MaterialityAssessment(models.Model):
    """The group's double materiality assessment for one reporting period."""

    group = models.ForeignKey(ReportingGroup, on_delete=models.PROTECT, related_name="materiality_assessments")
    period = models.ForeignKey(ReportingPeriod, on_delete=models.PROTECT, related_name="materiality_assessments")
    # Step 84: empty = the DMA of the group (as before); filled = the DMA of one sub-consolidation that is a DMA scope.
    # Only the access rules read it in step 84; the screens per sub-holding come in step 85.
    unit = models.ForeignKey(ConsolidationUnit, null=True, blank=True, on_delete=models.PROTECT, related_name="materiality_assessments")
    # Step 84b: filled = the DMA of one entity with its own DMA. Never together with unit.
    entity = models.ForeignKey(Entity, null=True, blank=True, on_delete=models.PROTECT, related_name="materiality_assessments")
    catalogue = models.ForeignKey(TopicCatalogue, on_delete=models.PROTECT, related_name="+")
    impact_threshold = models.PositiveSmallIntegerField(default=3, validators=SCORE_VALIDATORS)
    financial_threshold = models.PositiveSmallIntegerField(default=3, validators=SCORE_VALIDATORS)
    status = models.CharField(max_length=10, choices=AssessmentStatus.choices, default=AssessmentStatus.DRAFT)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    approved_at = models.DateTimeField(null=True, blank=True)
    approval_record = models.JSONField(null=True, blank=True, help_text="Scale descriptions, thresholds and results at approval")
    reopened_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    reopened_at = models.DateTimeField(null=True, blank=True)
    reopen_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["period"], condition=models.Q(unit__isnull=True, entity__isnull=True),
                                    name="one_group_dma_per_period"),
            models.UniqueConstraint(fields=["period", "unit"], condition=models.Q(unit__isnull=False), name="one_dma_per_unit_and_period"),
            models.UniqueConstraint(fields=["period", "entity"], condition=models.Q(entity__isnull=False),
                                    name="one_dma_per_entity_and_period"),
            models.CheckConstraint(condition=models.Q(unit__isnull=True) | models.Q(entity__isnull=True), name="dma_of_unit_or_entity_not_both"),
            models.CheckConstraint(condition=models.Q(impact_threshold__gte=1, impact_threshold__lte=5), name="impact_threshold_1_to_5"),
            models.CheckConstraint(
                condition=models.Q(financial_threshold__gte=1, financial_threshold__lte=5), name="financial_threshold_1_to_5"
            ),
        ]

    @property
    def is_approved(self):
        return self.status == AssessmentStatus.APPROVED

    def clean(self):
        if self.period_id and self.group_id and self.period.group_id != self.group_id:
            raise ValidationError("The period belongs to another group.")
        if self.unit_id and self.entity_id:
            raise ValidationError("A DMA belongs to a sub-consolidation or to an entity, not both.")
        if self.entity_id and (self.entity.group_id != self.group_id or not self.entity.own_dma):
            raise ValidationError("Only an entity of this group with its own DMA has a DMA.")

    def __str__(self):
        owner = self.unit.label if self.unit_id else self.entity.label if self.entity_id else self.group
        return f"DMA {owner} {self.period}"


class EntitySpecificTopic(models.Model):
    """A topic not covered by ESRS (ESRS 1 paragraph 11)."""

    assessment = models.ForeignKey(MaterialityAssessment, on_delete=models.PROTECT, related_name="entity_specific_topics")
    name = models.CharField(max_length=200)
    description = models.TextField()

    def __str__(self):
        return self.name


class SubTopicAssessment(models.Model):
    """Scores and justification for one sub-topic (or one entity-specific topic) in one assessment."""

    assessment = models.ForeignKey(MaterialityAssessment, on_delete=models.PROTECT, related_name="items")
    sub_topic = models.ForeignKey(SubTopic, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    entity_specific_topic = models.OneToOneField(
        EntitySpecificTopic, null=True, blank=True, on_delete=models.PROTECT, related_name="item"
    )
    impact_score = models.PositiveSmallIntegerField(null=True, blank=True, validators=SCORE_VALIDATORS)
    financial_score = models.PositiveSmallIntegerField(null=True, blank=True, validators=SCORE_VALIDATORS)
    justification = models.TextField(blank=True)
    # "Applies to" (SPEC 5.2): which entities a material sub-topic is for. Default: all entities of the group.
    applies_to_all = models.BooleanField(default=True)
    applies_to_units = models.ManyToManyField(ConsolidationUnit, blank=True, related_name="+")
    applies_to_entities = models.ManyToManyField(Entity, blank=True, related_name="+")
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)
    # Step 86: in the derived DMA of the top, the material items of the DMAs of sub-holdings and entities this row comes
    # from. Their IROs are the IROs of this row.
    derived_from = models.ManyToManyField("self", symmetrical=False, blank=True, related_name="derived_into")

    class Meta:
        constraints = [
            models.CheckConstraint(
                name="item_is_sub_topic_xor_entity_specific",
                condition=(
                    models.Q(sub_topic__isnull=False, entity_specific_topic__isnull=True)
                    | models.Q(sub_topic__isnull=True, entity_specific_topic__isnull=False)
                ),
            ),
            models.CheckConstraint(
                name="impact_score_1_to_5",
                condition=models.Q(impact_score__isnull=True) | models.Q(impact_score__gte=1, impact_score__lte=5),
            ),
            models.CheckConstraint(
                name="financial_score_1_to_5",
                condition=models.Q(financial_score__isnull=True) | models.Q(financial_score__gte=1, financial_score__lte=5),
            ),
            models.UniqueConstraint(fields=["assessment", "sub_topic"], name="one_item_per_sub_topic"),
        ]

    @property
    def code(self):
        return self.sub_topic.code if self.sub_topic_id else f"ES.{self.entity_specific_topic_id}"

    @property
    def name(self):
        return self.sub_topic.name if self.sub_topic_id else self.entity_specific_topic.name

    @property
    def is_complete(self):
        return self.impact_score is not None and self.financial_score is not None and bool(self.justification.strip())

    def __str__(self):
        return f"{self.code} in {self.assessment}"


class IROType(models.TextChoices):
    IMPACT = "impact", "Impact"
    RISK = "risk", "Risk"
    OPPORTUNITY = "opportunity", "Opportunity"


class Actuality(models.TextChoices):
    ACTUAL = "actual", "Actual"
    POTENTIAL = "potential", "Potential"


class Effect(models.TextChoices):
    POSITIVE = "positive", "Positive"
    NEGATIVE = "negative", "Negative"


class ValueChainLocation(models.TextChoices):
    OWN_OPERATIONS = "own_operations", "Own operations"
    UPSTREAM = "upstream", "Upstream"
    DOWNSTREAM = "downstream", "Downstream"


class TimeHorizon(models.TextChoices):
    SHORT = "short", "Short term"
    MEDIUM = "medium", "Medium term"
    LONG = "long", "Long term"


class IRO(models.Model):
    """An impact, risk or opportunity that supports the assessment of a sub-topic. It has no score of its own."""

    item = models.ForeignKey(SubTopicAssessment, on_delete=models.PROTECT, related_name="iros")
    description = models.TextField()
    iro_type = models.CharField(max_length=12, choices=IROType.choices)
    actuality = models.CharField(max_length=10, choices=Actuality.choices, blank=True)
    effect = models.CharField(max_length=10, choices=Effect.choices, blank=True)
    value_chain_location = models.CharField(max_length=20, choices=ValueChainLocation.choices)
    time_horizon = models.CharField(max_length=10, choices=TimeHorizon.choices)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(
                name="impact_has_actuality_and_effect_others_do_not",
                condition=(
                    (models.Q(iro_type="impact") & ~models.Q(actuality="") & ~models.Q(effect=""))
                    | (~models.Q(iro_type="impact") & models.Q(actuality="", effect=""))
                ),
            )
        ]

    def clean(self):
        if self.iro_type == IROType.IMPACT and (not self.actuality or not self.effect):
            raise ValidationError({"actuality": "dma.iro.error.impact_fields"})
        if self.iro_type != IROType.IMPACT and (self.actuality or self.effect):
            raise ValidationError({"actuality": "dma.iro.error.not_for_risk"})

    def __str__(self):
        return self.description[:80]


def group_assessment(period):
    """The DMA of the group for a period (the top of the tree), or None. Without DMA scopes it is filled in by hand; with
    DMA scopes it only carries the shared thresholds until it is derived (step 85, 86)."""
    return MaterialityAssessment.objects.filter(period=period, unit__isnull=True, entity__isnull=True).first()


def assessment_for(unit, period):
    """The DMA of one DMA scope for a period, or None."""
    return MaterialityAssessment.objects.filter(period=period, unit=unit).first()


def uses_unit_dma(group) -> bool:
    """True when the group has at least one DMA scope or entity with its own DMA: then the DMA of the group follows from
    those (SPEC 5.2, steps 85 and 84b)."""
    from tenancy.models import UnitProcess

    return group.units.filter(process=UnitProcess.DMA_SCOPE).exists() or group.entities.filter(own_dma=True).exists()
