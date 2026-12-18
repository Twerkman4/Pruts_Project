from django.conf import settings
from django.db import models

from tenancy.models import Entity, ReportingGroup, ReportingPeriod


class CatalogueStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    RELEASED = "released", "Released"


class QuestionCatalogue(models.Model):
    """The questions of the tool, loaded from reference/. Read-only after release (database trigger)."""

    name = models.CharField(max_length=200)
    version = models.CharField(max_length=20, unique=True)
    esrs_version = models.CharField(max_length=100)
    file_sha256 = models.CharField(max_length=64)
    status = models.CharField(max_length=10, choices=CatalogueStatus.choices, default=CatalogueStatus.DRAFT)
    released_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.name} {self.version}"


class Level(models.TextChoices):
    ENTITY = "entity", "Entity"
    SITE = "site", "Site"


class AnswerType(models.TextChoices):
    NUMBER = "number", "Number"
    TEXT = "text", "Text"
    SITES = "sites", "Sites"


class Question(models.Model):
    catalogue = models.ForeignKey(QuestionCatalogue, on_delete=models.PROTECT, related_name="questions")
    key = models.CharField(max_length=10)
    order = models.PositiveSmallIntegerField()
    level = models.CharField(max_length=10, choices=Level.choices)
    answer_type = models.CharField(max_length=10, choices=AnswerType.choices)
    unit = models.CharField(max_length=20, blank=True)
    text_required = models.BooleanField(default=False)
    evidence_required = models.BooleanField(default=False)
    always_required = models.BooleanField(default=False)
    sub_topic_codes = models.JSONField(default=list)
    esrs_references = models.JSONField(default=list)
    kinds = models.JSONField(default=list, help_text="List of {key, unit} (and parts for a combined kind); empty when the question has no kinds")

    class Meta:
        ordering = ["order"]
        constraints = [models.UniqueConstraint(fields=["catalogue", "key"], name="unique_question_key_in_catalogue")]

    def unit_for(self, kind=""):
        for k in self.kinds:
            if k["key"] == kind:
                return k["unit"]
        return self.unit

    @property
    def kind_keys(self):
        return [k["key"] for k in self.kinds]

    def needs_text(self, kind=""):
        """A short text is required with the value: for the whole question, or only for some kinds (step 24)."""
        if self.text_required:
            return True
        return any(k["key"] == kind and k.get("text_required") for k in self.kinds)

    @property
    def asks_text(self):
        """The question has a text field for at least one kind."""
        return self.text_required or any(k.get("text_required") for k in self.kinds)

    def __str__(self):
        return self.key


class SiteType(models.TextChoices):
    PRODUCTION = "production", "Production"
    OFFICE = "office", "Office"
    WAREHOUSE = "warehouse", "Warehouse"
    OTHER = "other", "Other"


class Site(models.Model):
    """A location of an entity. Entity data: the entity rules and the lock apply."""

    entity = models.ForeignKey(Entity, on_delete=models.PROTECT, related_name="sites")
    name = models.CharField(max_length=200)
    site_type = models.CharField(max_length=20, choices=SiteType.choices)
    country = models.CharField(max_length=2)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["entity", "name"], name="unique_site_name_per_entity")]

    def __str__(self):
        return self.name


class DataRequest(models.Model):
    group = models.ForeignKey(ReportingGroup, on_delete=models.PROTECT, related_name="data_requests")
    period = models.OneToOneField(ReportingPeriod, on_delete=models.PROTECT, related_name="data_request")
    catalogue = models.ForeignKey(QuestionCatalogue, on_delete=models.PROTECT, related_name="+")
    assessment = models.ForeignKey("materiality.MaterialityAssessment", on_delete=models.PROTECT, related_name="+")
    material_sub_topics = models.JSONField(help_text="Codes of material sub-topics in the approved DMA, at start or last update")
    scopes = models.JSONField(default=dict, help_text="Per material sub-topic: the 'applies to' choice of the approved DMA (SPEC 5.2)")
    based_on_approval_at = models.DateTimeField(help_text="approved_at of the DMA used")
    deadline = models.DateField()
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"Data request {self.group} {self.period}"


class UnitSchedule(models.Model):
    """Step 87: an own open-on date and deadline for the entities under one sub-consolidation (SPEC 5.3).
    The open-on date is shown only; it does not lock anything. The nearest schedule above an entity applies."""

    request = models.ForeignKey(DataRequest, on_delete=models.CASCADE, related_name="schedules")
    unit = models.ForeignKey("tenancy.ConsolidationUnit", on_delete=models.PROTECT, related_name="+")
    opens_on = models.DateField(null=True, blank=True)
    deadline = models.DateField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["request", "unit"], name="one_schedule_per_unit_and_request")]

    def __str__(self):
        return f"Schedule {self.unit} in {self.request}"


class RequestedQuestion(models.Model):
    request = models.ForeignKey(DataRequest, on_delete=models.PROTECT, related_name="requested_questions")
    question = models.ForeignKey(Question, on_delete=models.PROTECT, related_name="+")
    is_required = models.BooleanField(default=True)
    reason_codes = models.JSONField(default=list, help_text="Material sub-topics that made this question required, or ['always']")
    added_at = models.DateTimeField(auto_now_add=True)
    no_longer_required_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["question__order"]
        constraints = [models.UniqueConstraint(fields=["request", "question"], name="unique_question_per_request")]

    def __str__(self):
        return f"{self.question.key} in {self.request}"


class AnswerLabel(models.TextChoices):
    MEASURED = "measured", "Measured"
    ESTIMATED = "estimated", "Estimated"
    NOT_APPLICABLE = "not_applicable", "Not applicable"


class Answer(models.Model):
    requested_question = models.ForeignKey(RequestedQuestion, on_delete=models.PROTECT, related_name="answers")
    entity = models.ForeignKey(Entity, on_delete=models.PROTECT, related_name="answers")
    site = models.ForeignKey(Site, null=True, blank=True, on_delete=models.PROTECT, related_name="answers")
    kind = models.CharField(max_length=60, blank=True, help_text="Kind key; a combined kind joins its parts with '.' (kinds.py)")
    value = models.DecimalField(max_digits=20, decimal_places=6, null=True, blank=True)
    unit = models.CharField(max_length=20, blank=True)
    text = models.CharField(max_length=300, blank=True)
    label = models.CharField(max_length=20, choices=AnswerLabel.choices)
    reason = models.TextField(blank=True)
    # Step 64: where the number comes from (for example "Invoice 2026-114, page 2"), next to or instead of a file.
    # It does not replace a file where the catalogue requires evidence (SPEC 5.3).
    source = models.CharField(max_length=300, blank=True)
    entered_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    entered_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(
                fields=["requested_question", "entity", "site", "kind"],
                name="one_answer_per_question_entity_site_kind",
                nulls_distinct=False,
            ),
            models.CheckConstraint(name="answer_value_not_negative", condition=models.Q(value__isnull=True) | models.Q(value__gte=0)),
            models.CheckConstraint(
                name="estimated_and_not_applicable_need_reason",
                condition=models.Q(label="measured") | ~models.Q(reason=""),
            ),
        ]

    def __str__(self):
        return f"{self.requested_question.question.key} {self.entity} {self.site or ''} {self.kind}".strip()


class QuestionResponsible(models.Model):
    """The name of the person inside the entity who gives the answer to a question (step 35). Free text, not a user
    account: there is one user per entity (owner decision, 12 December 2026)."""

    entity = models.ForeignKey(Entity, on_delete=models.PROTECT, related_name="question_responsibles")
    requested_question = models.ForeignKey(RequestedQuestion, on_delete=models.PROTECT, related_name="responsibles")
    name = models.CharField(max_length=100)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["entity", "requested_question"], name="one_responsible_per_question"),
        ]

    def __str__(self):
        return self.name
