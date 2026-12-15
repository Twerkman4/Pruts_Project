"""Group disclosures per topic (SPEC 5.5; E2 to E5 since step 22): for E1 the transition plan, risks and resilience;
for every topic policies, actions and targets.

The ESRS datapoints themselves are not stored here. They are read from the reference file (see reference.py).
"""

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from materiality.models import IRO, SubTopic
from tenancy.models import ReportingGroup, ReportingPeriod

PERCENT = [MinValueValidator(0), MaxValueValidator(100)]
NOT_NEGATIVE = [MinValueValidator(0)]


class SectionStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    APPROVED = "approved", "Approved"


class PhaseInCategory(models.TextChoices):
    """The three phase-in columns of the reference file (ESRS 1 paragraphs 125 to 127)."""

    WAVE_ONE_LARGE = "wave_one_large", "Wave-one, large"
    WAVE_ONE_OTHER = "wave_one_other", "Wave-one, other"
    OTHER_UNDERTAKINGS = "other_undertakings", "Other undertakings"


class DisclosureSection(models.Model):
    """The group's disclosures of one topic (E1 to E5) for one reporting period."""

    group = models.ForeignKey(ReportingGroup, on_delete=models.PROTECT, related_name="disclosure_sections")
    period = models.ForeignKey(ReportingPeriod, on_delete=models.PROTECT, related_name="disclosure_sections")
    topic_code = models.CharField(max_length=10, default="E1")
    reference_sha256 = models.CharField(max_length=64)
    # Questions that decide which datapoints apply. None means: not answered yet.
    has_transition_plan = models.BooleanField(null=True, blank=True)
    has_fossil_capex = models.BooleanField(null=True, blank=True)
    uses_scenario_analysis = models.BooleanField(null=True, blank=True)
    high_climate_impact = models.BooleanField(null=True, blank=True)  # E1 par. 27: operations in high climate impact sectors (step 58)
    applies_circular_principles = models.BooleanField(null=True, blank=True)  # E5-1 start question (step 24c)
    # E2-5 start questions (step 30b): manufacturer, formulator or importer of substances (paragraph 18), user of
    # substances (paragraph 19), procures or places on the market articles with SVHC (paragraph 20).
    makes_substances = models.BooleanField(null=True, blank=True)
    uses_substances = models.BooleanField(null=True, blank=True)
    svhc_in_articles = models.BooleanField(null=True, blank=True)
    # E4 start questions (step 31): a transition plan for biodiversity (paragraph 11), biodiversity offsets used
    # (paragraphs 15 and 17).
    has_biodiversity_plan = models.BooleanField(null=True, blank=True)
    uses_biodiversity_offsets = models.BooleanField(null=True, blank=True)
    # S1 (step 27): non-employees are connected to material impacts, risks or opportunities (S1 AR 12).
    non_employees_material = models.BooleanField(null=True, blank=True)
    all_paid_adequate_wage = models.BooleanField(null=True, blank=True)  # S1-9 paragraph 29 / AR 18 (step 27b)
    # ESRS 2 GOV-2 paragraph 14 (step 62): sustainability performance is part of incentive schemes.
    has_sustainability_incentives = models.BooleanField(null=True, blank=True)
    # ESRS 2 paragraph 39 and 52: when the group has no policies, actions or targets.
    no_policies_reason = models.TextField(blank=True)
    no_actions_reason = models.TextField(blank=True)
    no_targets_reason = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=SectionStatus.choices, default=SectionStatus.DRAFT)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    approved_at = models.DateTimeField(null=True, blank=True)
    approval_record = models.JSONField(null=True, blank=True, help_text="Full content at approval")
    reopened_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    reopened_at = models.DateTimeField(null=True, blank=True)
    reopen_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["period", "topic_code"], name="one_section_per_period_topic")]

    @property
    def is_approved(self):
        return self.status == SectionStatus.APPROVED

    def __str__(self):
        return f"{self.topic_code} disclosures {self.period}"


class NarrativeAnswer(models.Model):
    """The answer to one datapoint (or one part of it, for example one fossil fuel type)."""

    section = models.ForeignKey(DisclosureSection, on_delete=models.PROTECT, related_name="answers")
    datapoint_id = models.CharField(max_length=40)
    part = models.CharField(max_length=20, blank=True)
    text = models.TextField(blank=True)
    amount = models.DecimalField(max_digits=20, decimal_places=2, null=True, blank=True)
    year = models.PositiveSmallIntegerField(null=True, blank=True)
    not_applicable = models.BooleanField(default=False)
    not_applicable_reason = models.TextField(blank=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["section", "datapoint_id", "part"], name="one_answer_per_datapoint_part"),
            models.CheckConstraint(name="not_applicable_needs_reason", condition=models.Q(not_applicable=False) | ~models.Q(not_applicable_reason="")),
        ]

    def __str__(self):
        return f"{self.datapoint_id}{'/' + self.part if self.part else ''}"


class RiskType(models.TextChoices):
    PHYSICAL = "physical", "Physical risk"
    TRANSITION = "transition", "Transition risk"


class RiskClassification(models.Model):
    """ESRS E1 paragraph 15: each material climate-related risk is a physical or a transition risk."""

    section = models.ForeignKey(DisclosureSection, on_delete=models.PROTECT, related_name="risk_classifications")
    iro = models.ForeignKey(IRO, on_delete=models.PROTECT, related_name="+")
    risk_type = models.CharField(max_length=12, choices=RiskType.choices)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["section", "iro"], name="one_classification_per_risk")]

    def __str__(self):
        return f"{self.iro_id}: {self.risk_type}"


class Policy(models.Model):
    """ESRS 2 GDR-P paragraph 42 (a) to (c): E1-4, E2-1, E3-1, E4-2 or E5-1, by the topic of the section."""

    section = models.ForeignKey(DisclosureSection, on_delete=models.PROTECT, related_name="policies")
    name = models.CharField(max_length=200)
    key_contents = models.TextField()
    scope = models.TextField()
    third_party_standards = models.TextField(blank=True)
    # GDR-P paragraph 42 (d), social topics only (S1 to S4, step 60): how the interests of key stakeholders were
    # considered when the policy was set. Conditional in the catalogue, so optional.
    stakeholder_interests = models.TextField(blank=True)
    iros = models.ManyToManyField(IRO, blank=True, related_name="+")
    sub_topics = models.ManyToManyField(SubTopic, blank=True, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return self.name


class ActionKind(models.TextChoices):
    MITIGATION = "mitigation", "Climate change mitigation"
    ADAPTATION = "adaptation", "Climate change adaptation"


class Action(models.Model):
    """ESRS 2 GDR-A paragraphs 45 and 46 (E1-5, E2-2, E3-2, E4-3, E5-2). Kind, lever and reductions: E1 paragraph 22,
    E1 only (blank for the other topics)."""

    section = models.ForeignKey(DisclosureSection, on_delete=models.PROTECT, related_name="actions")
    name = models.CharField(max_length=200)
    kind = models.CharField(max_length=12, choices=ActionKind.choices, blank=True)
    description = models.TextField()
    timeframe = models.CharField(max_length=200)
    scope = models.TextField()
    expected_outcomes = models.TextField()
    decarbonisation_lever = models.CharField(max_length=200, blank=True)
    achieved_reduction_tco2e = models.DecimalField(max_digits=20, decimal_places=3, null=True, blank=True, validators=NOT_NEGATIVE)
    expected_reduction_tco2e = models.DecimalField(max_digits=20, decimal_places=3, null=True, blank=True, validators=NOT_NEGATIVE)
    resources_type = models.TextField(blank=True)
    preconditions = models.TextField(blank=True)
    resources_amount_eur = models.DecimalField(max_digits=20, decimal_places=2, null=True, blank=True, validators=NOT_NEGATIVE)
    resources_line_item = models.CharField(max_length=300, blank=True)
    future_resources_min_eur = models.DecimalField(max_digits=20, decimal_places=2, null=True, blank=True, validators=NOT_NEGATIVE)
    future_resources_max_eur = models.DecimalField(max_digits=20, decimal_places=2, null=True, blank=True, validators=NOT_NEGATIVE)
    related_to_water_stress = models.BooleanField(default=False, help_text="ESRS E3-2 paragraph 13; water (E3) only")
    policies = models.ManyToManyField(Policy, blank=True, related_name="actions")
    iros = models.ManyToManyField(IRO, blank=True, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return self.name


class WaterStressSite(models.Model):
    """ESRS E3 paragraphs 11, 13 and 16(b): the group admin marks a site as in an area with water stress, with the basis
    (for example WRI Aqueduct baseline water stress 'High', AR 2). The tool holds no map data itself (step 23)."""

    section = models.ForeignKey(DisclosureSection, on_delete=models.PROTECT, related_name="water_stress_sites")
    site = models.ForeignKey("datarequests.Site", on_delete=models.PROTECT, related_name="+")
    in_area = models.BooleanField()
    basis = models.TextField()
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["section", "site"], name="one_water_stress_mark_per_site")]

    def __str__(self):
        return f"{self.site_id}: {'water stress' if self.in_area else 'no water stress'}"


class KeyMaterial(models.Model):
    """ESRS E5 paragraph 13 (a): a key material of the group, with the critical and strategic raw materials it contains.
    The group admin makes this list in the E5 section (owner decision, 11 December 2026); it is UD6 'Material' for the
    key materials. Entities give the weight per key material in their E5 grid (question E5_3, step 24b)."""

    section = models.ForeignKey(DisclosureSection, on_delete=models.PROTECT, related_name="key_materials")
    name = models.CharField(max_length=100)
    description = models.TextField()
    raw_materials = models.TextField(blank=True, help_text="Critical and strategic raw materials it contains; empty when none")
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "id"]
        constraints = [models.UniqueConstraint(fields=["section", "name"], name="unique_key_material_name")]

    def __str__(self):
        return self.name


class Pollutant(models.Model):
    """ESRS E2 paragraph 15 and AR 2: a pollutant that the group finds material, for one medium (air, water or soil).
    Either a row of Annex II of Regulation (EU) 2024/1244 (annex_row) or a pollutant the group measures itself (no
    annex_row). The group admin makes this list in the E2 section (step 30a); entities give the amount per site in kg
    (question E2_1). It is UD2 'Pollutant' on the facts."""

    MEDIA = [("air", "Air"), ("water", "Water"), ("soil", "Soil")]

    section = models.ForeignKey(DisclosureSection, on_delete=models.PROTECT, related_name="pollutants")
    medium = models.CharField(max_length=10, choices=MEDIA)
    annex_row = models.PositiveSmallIntegerField(null=True, blank=True)
    name = models.CharField(max_length=200)
    cas = models.CharField(max_length=30, blank=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["medium", "name", "id"]
        constraints = [models.UniqueConstraint(fields=["section", "medium", "name"], name="unique_pollutant_per_medium")]

    def __str__(self):
        return f"{self.name} ({self.medium})"


class KeyProduct(models.Model):
    """ESRS E5 paragraph 15: a key product of the group with its expected durability and repairability (text) and the
    weights from which the tool calculates the designed recyclability rate of the product and of its packaging. The
    group admin makes this list in the E5 section (step 24c); it is UD6 'Material' for the key products."""

    section = models.ForeignKey(DisclosureSection, on_delete=models.PROTECT, related_name="key_products")
    name = models.CharField(max_length=100)
    durability = models.TextField()
    repairability = models.TextField()
    product_weight = models.DecimalField(max_digits=14, decimal_places=4)
    product_recyclable_weight = models.DecimalField(max_digits=14, decimal_places=4)
    packaging_weight = models.DecimalField(max_digits=14, decimal_places=4, null=True, blank=True, help_text="Empty when the product has no packaging")
    packaging_recyclable_weight = models.DecimalField(max_digits=14, decimal_places=4, null=True, blank=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "id"]
        constraints = [models.UniqueConstraint(fields=["section", "name"], name="unique_key_product_name")]

    def __str__(self):
        return self.name


class SupplierCategory(models.Model):
    """ESRS G1 paragraph 18 (a): a main category of suppliers with the group's standard payment terms in days, and the
    terms for SME suppliers only when they are different. The group admin makes this list in the G1 section
    (step 28a); it is UD8 'Supplier category'."""

    section = models.ForeignKey(DisclosureSection, on_delete=models.PROTECT, related_name="supplier_categories")
    name = models.CharField(max_length=100)
    standard_days = models.PositiveSmallIntegerField()
    sme_days = models.PositiveSmallIntegerField(null=True, blank=True, help_text="Empty when SMEs have the same terms")
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "id"]
        constraints = [models.UniqueConstraint(fields=["section", "name"], name="unique_supplier_category_name")]

    def __str__(self):
        return self.name


class MetricKind(models.TextChoices):
    ABSOLUTE = "absolute", "Absolute"
    INTENSITY = "intensity", "Intensity"


class Scope2Method(models.TextChoices):
    LOCATION = "location_based", "Location-based"
    MARKET = "market_based", "Market-based"


class Target(models.Model):
    """ESRS 2 GDR-T paragraph 51 (E1-6, E2-3, E3-3, E4-4, E5-3), and E1 paragraph 24 for GHG emission reduction targets
    (E1 only)."""

    section = models.ForeignKey(DisclosureSection, on_delete=models.PROTECT, related_name="targets")
    name = models.CharField(max_length=200)
    relation_to_policies = models.TextField()
    metric_kind = models.CharField(max_length=10, choices=MetricKind.choices)
    unit = models.CharField(max_length=100)
    intensity_denominator = models.CharField(max_length=200, blank=True)
    scope_description = models.TextField()
    milestones_description = models.TextField(blank=True)
    methodology = models.TextField()
    required_by_law = models.BooleanField()
    scenarios = models.TextField(blank=True)
    science_based = models.BooleanField()
    is_ghg_target = models.BooleanField(default=True)
    covers_scope1 = models.BooleanField(default=False)
    covers_scope2 = models.BooleanField(default=False)
    covers_scope3 = models.BooleanField(default=False)
    scope2_method = models.CharField(max_length=20, choices=Scope2Method.choices, blank=True)
    share_scope1 = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True, validators=PERCENT)
    share_scope2 = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True, validators=PERCENT)
    share_scope3 = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True, validators=PERCENT)
    diverges_from_inventory = models.BooleanField(default=False)
    coverage_scope1 = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True, validators=PERCENT)
    coverage_scope2 = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True, validators=PERCENT)
    coverage_scope3 = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True, validators=PERCENT)
    gases_covered = models.TextField(blank=True)
    statement_1_5 = models.TextField(blank=True)
    framework_and_pathway = models.TextField(blank=True)
    future_developments = models.TextField(blank=True)
    policies = models.ManyToManyField(Policy, blank=True, related_name="targets")
    actions = models.ManyToManyField(Action, blank=True, related_name="targets")
    iros = models.ManyToManyField(IRO, blank=True, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return self.name

    @property
    def covered_scopes(self):
        return [n for n, flag in [(1, self.covers_scope1), (2, self.covers_scope2), (3, self.covers_scope3)] if flag]


class ValueKind(models.TextChoices):
    BASELINE = "baseline", "Baseline"
    MILESTONE = "milestone", "Milestone"
    TARGET = "target", "Target"


class TargetValue(models.Model):
    """Baseline, milestone or target value of a target, in the target's unit. Entered by the group."""

    target = models.ForeignKey(Target, on_delete=models.PROTECT, related_name="values")
    kind = models.CharField(max_length=10, choices=ValueKind.choices)
    year = models.PositiveSmallIntegerField(validators=[MinValueValidator(1990), MaxValueValidator(2100)])
    value = models.DecimalField(max_digits=20, decimal_places=4, validators=NOT_NEGATIVE)
    source = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["year", "kind"]
        constraints = [
            models.UniqueConstraint(fields=["target", "kind", "year"], name="one_value_per_target_kind_year"),
            models.UniqueConstraint(fields=["target"], condition=models.Q(kind="baseline"), name="one_baseline_per_target"),
        ]

    def __str__(self):
        return f"{self.target_id} {self.kind} {self.year}"

    @property
    def from_run_id(self):
        """The calculation run the value was taken from, when the tool took it from approved figures."""
        prefix = "approved_run:"
        return int(self.source[len(prefix):]) if self.source.startswith(prefix) and self.source[len(prefix):].isdigit() else None


class CountryRegion(models.Model):
    """ESRS S1-7 paragraph 24 (c): the region of a country outside the EEA where the group has an entity. The group admin
    chooses the regions in the S1 section (owner decision, 11 December 2026); the tool shows the collective bargaining
    coverage outside the EEA per region (step 27f)."""

    section = models.ForeignKey(DisclosureSection, on_delete=models.PROTECT, related_name="country_regions")
    country = models.CharField(max_length=2, help_text="ISO 3166-1 alpha-2 code of a country outside the EEA")
    region = models.CharField(max_length=100)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["country"]
        constraints = [models.UniqueConstraint(fields=["section", "country"], name="unique_country_region")]


class BiodiversityLocation(models.Model):
    """ESRS E4 paragraph 19: a location in the own operations to which a material E4 impact, risk or opportunity
    relates (a), with the name and type of the biodiversity-sensitive area (b) and the activities related to material
    negative impacts on that area (c). The group admin makes this list in the E4 section (step 31); the sites come from
    the entities' profiles and the IROs from the approved DMA."""

    section = models.ForeignKey(DisclosureSection, on_delete=models.PROTECT, related_name="biodiversity_locations")
    site = models.ForeignKey("datarequests.Site", on_delete=models.PROTECT, related_name="+")
    iro = models.ForeignKey("materiality.IRO", on_delete=models.PROTECT, related_name="+")
    sensitive_area = models.CharField(max_length=200, blank=True, help_text="Empty when the site is not in or near a biodiversity-sensitive area")
    area_type = models.CharField(max_length=200, blank=True)
    activity = models.TextField(blank=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["site__entity__name", "site__name", "iro_id", "id"]
        constraints = [models.UniqueConstraint(fields=["section", "site", "iro"], name="one_biodiversity_location_per_site_iro")]

    def __str__(self):
        return f"{self.site_id} / {self.iro_id}"


class BiodiversityMetric(models.Model):
    """ESRS E4 paragraph 20: a metric that the group uses for its material impacts on biodiversity and ecosystems, with
    its unit, value and method (GDR-M). The group admin makes this list in the E4 section (step 31). The tool does not
    calculate it."""

    section = models.ForeignKey(DisclosureSection, on_delete=models.PROTECT, related_name="biodiversity_metrics")
    name = models.CharField(max_length=200)
    unit = models.CharField(max_length=40)
    value = models.DecimalField(max_digits=20, decimal_places=4)
    method = models.TextField()
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "id"]
        constraints = [models.UniqueConstraint(fields=["section", "name"], name="unique_biodiversity_metric_name")]

    def __str__(self):
        return self.name
