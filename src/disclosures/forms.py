from decimal import Decimal

from django import forms

from core.forms import NotationDecimalField, TextLabelsMixin
from core.texts import t

from . import structure
from .models import Action, ActionKind, MetricKind, Policy, RiskType, Scope2Method, Target, ValueKind

YES_NO_OPEN = [("", "disclosures.answer.open"), ("yes", "disclosures.answer.yes"), ("no", "disclosures.answer.no")]


def _choices(pairs):
    return [(value, t(key)) for value, key in pairs]


def _enum(enum, prefix, blank=False):
    items = [(v, t(f"{prefix}.{v}")) for v in enum.values]
    return ([("", t("disclosures.answer.choose"))] + items) if blank else items


class SwitchForm(TextLabelsMixin, forms.Form):
    text_prefix = "form.disclosures_switch"
    switch = forms.ChoiceField(choices=[(s, s) for s in structure.ALL_SWITCHES], widget=forms.HiddenInput)
    value = forms.ChoiceField()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["value"].choices = _choices(YES_NO_OPEN)
        self.fields["value"].required = False


class NoItemsForm(TextLabelsMixin, forms.Form):
    text_prefix = "form.disclosures_no_items"
    reason = forms.CharField(widget=forms.Textarea(attrs={"rows": 3}), max_length=5000, required=False)


class NarrativeForm(forms.Form):
    """One field group per datapoint (and part) that applies. Labels are the datapoint names from the reference file."""

    def __init__(self, *args, section, requirement, ref, answers, risks, classifications, **kwargs):
        super().__init__(*args, **kwargs)
        self.rows = []
        for ask in requirement.asks:
            if not structure.applies(ask, section):
                continue
            dp = ref.datapoint(ask.datapoint_id)
            if ask.kind == structure.CLASSIFICATION:
                for iro in risks:
                    name = f"risk__{iro.pk}"
                    self.fields[name] = forms.ChoiceField(required=False, label=f"{iro.item.sub_topic.code}: {iro.description[:200]}")
                    self.fields[name].choices = _enum(RiskType, "disclosures.risk_type", blank=True)
                    self.initial[name] = classifications.get(iro.pk, "")
                self.rows.append({"ask": ask, "dp": dp, "kind": ask.kind, "parts": [{"fields": [f"risk__{i.pk}" for i in risks]}]})
                continue
            parts = []
            for part in structure.parts_of(ask, section):
                prefix = f"{ask.datapoint_id}__{part}"
                answer = answers.get((ask.datapoint_id, part))
                if ask.per_country and part:
                    label = t("disclosures.part.country", country=part)
                else:
                    label = t(f"disclosures.part.{part}") if part else t("disclosures.answer.label")
                kind = structure.part_kind(ask, part)
                if kind == structure.COUNT:
                    field = forms.IntegerField(required=False, min_value=0, label=f"{label} ({t('unit.persons')})")
                    initial = int(answer.amount) if answer and answer.amount is not None else None
                elif kind == structure.PERCENT:
                    field = NotationDecimalField(required=False, max_digits=5, decimal_places=2, min_value=0, max_value=100,
                                                 label=f"{label} (%)")
                    initial = answer.amount if answer else None
                elif kind == structure.AMOUNT:
                    field = NotationDecimalField(required=False, max_digits=20, decimal_places=2, min_value=0, label=f"{label} ({t('disclosures.unit.eur')})")
                    initial = answer.amount if answer else None
                elif kind == structure.YEAR:
                    field = forms.IntegerField(required=False, min_value=1990, max_value=2100, label=label)
                    initial = answer.year if answer else None
                elif kind == structure.YES_NO:
                    field = forms.ChoiceField(required=False, choices=_choices(YES_NO_OPEN), label=label)
                    initial = answer.text if answer else ""
                else:
                    field = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 4}), max_length=20000, label=label)
                    initial = answer.text if answer else ""
                self.fields[f"{prefix}__value"] = field
                self.fields[f"{prefix}__na"] = forms.BooleanField(required=False, label=t("disclosures.answer.not_applicable"))
                self.fields[f"{prefix}__reason"] = forms.CharField(
                    required=False, max_length=5000, label=t("disclosures.answer.reason"), widget=forms.Textarea(attrs={"rows": 2})
                )
                self.initial[f"{prefix}__value"] = initial
                self.initial[f"{prefix}__na"] = answer.not_applicable if answer else False
                self.initial[f"{prefix}__reason"] = answer.not_applicable_reason if answer else ""
                # Step 75: the grid shows the part label and the unit in their own columns.
                parts.append({"part": part, "fields": [f"{prefix}__value", f"{prefix}__na", f"{prefix}__reason"],
                              "label": label if (part or len(structure.parts_of(ask, section)) > 1) else "", "unit": _unit(kind)})
            self.rows.append({"ask": ask, "dp": dp, "kind": ask.kind, "parts": parts})

    def bound_rows(self):
        for row in self.rows:
            parts = []
            for p in row["parts"]:
                bound = [self[name] for name in p["fields"]]
                extra = {"value": bound[0], "na": bound[1], "reason": bound[2]} if len(bound) == 3 and p["fields"][0].endswith("__value") else {}
                parts.append({**p, "bound": bound, **extra})
            single = len(parts) == 1 and not parts[0].get("label") and row["kind"] != structure.CLASSIFICATION
            yield {**row, "parts": parts, "single": single}

    def read_rows(self):
        """The saved answers as values to read, for the document-like view of an approved section (step 62): choice
        labels instead of codes, numbers in the user's notation, and 'not applicable' with its reason."""
        for row in self.rows:
            entries = []
            for part in row["parts"]:
                if row["kind"] == structure.CLASSIFICATION:
                    entries += [{"label": self.fields[n].label, "value": _read(self.fields[n], self.initial.get(n), row["kind"])}
                                for n in part["fields"]]
                    continue
                value, na, reason = part["fields"]
                field = self.fields[value]
                entries.append({"label": field.label if len(row["parts"]) > 1 or part["part"] else "",
                                "value": _read(field, self.initial.get(value), structure.part_kind(row["ask"], part["part"])),
                                "unit": _unit(structure.part_kind(row["ask"], part["part"])),
                                "na": bool(self.initial.get(na)), "reason": self.initial.get(reason) or "",
                                "long": isinstance(field.widget, forms.Textarea)})
            yield {**row, "entries": entries}


class _LinkedForm(TextLabelsMixin, forms.ModelForm):
    link_fields = ()

    def __init__(self, *args, section, status, **kwargs):
        super().__init__(*args, **kwargs)
        querysets = {
            "iros": status.iros,
            "sub_topics": status.sub_topics,
            "policies": list(section.policies.all()),
            "actions": list(section.actions.all()),
        }
        for name in self.link_fields:
            items = querysets[name]
            field = self.fields[name]
            field.queryset = field.queryset.filter(pk__in=[i.pk for i in items])
            field.required = False
        self.topic = section.topic_code
        if self.topic != "E1":
            for name in self.climate_fields:
                self.fields.pop(name, None)
        if self.topic != "E3":
            self.fields.pop("related_to_water_stress", None)  # ESRS E3-2 paragraph 13: water only
        # Step 75: the datapoint code is shown as a small tag after the help text, not inside the text.
        self.datapoint_ids = {name: dp for name, dp in self.datapoints().items() if name in self.fields}
        for name, field in self.fields.items():
            field.datapoint_id = self.datapoint_ids.get(name, "")

    climate_fields = ()  # E1 only (E1 paragraphs 22 and 24): removed from the form for E2 to E5
    blocks = ()  # step 75: (text key of the block title, field names), in screen order

    def field_blocks(self):
        """The visible fields in titled blocks (step 75). A field that no block names goes into the first block."""
        named = {n for _, names in self.blocks for n in names}
        out = []
        for i, (title, names) in enumerate(self.blocks):
            fields = [self[n] for n in names if n in self.fields]
            if i == 0:
                fields += [self[n] for n in self.fields if n not in named and n not in self.link_fields]
            if fields:
                out.append({"title": title, "fields": fields})
        links = [self[n] for n in self.link_fields if n in self.fields]
        if links:
            out.append({"title": "disclosures.block.links", "fields": links})
        return out

    def datapoints(self):
        return {}

    def links(self):
        return {name: list(self.cleaned_data.get(name) or []) for name in self.link_fields}

    def values(self):
        return {name: self.cleaned_data[name] for name in self.fields if name not in self.link_fields}


class PolicyForm(_LinkedForm):
    text_prefix = "form.disclosures_policy"
    link_fields = ("sub_topics", "iros")
    blocks = (("disclosures.block.policy", ["name", "key_contents", "scope", "third_party_standards", "stakeholder_interests"]),)

    class Meta:
        model = Policy
        fields = ["name", "key_contents", "scope", "third_party_standards", "stakeholder_interests", "sub_topics", "iros"]
        widgets = {f: forms.Textarea(attrs={"rows": 4}) for f in ["key_contents", "scope", "third_party_standards", "stakeholder_interests"]} | {
            f: forms.CheckboxSelectMultiple for f in ["sub_topics", "iros"]
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.topic not in structure.SOCIAL_TOPICS:  # GDR-P paragraph 42 (d): social topics only (step 60)
            self.fields.pop("stakeholder_interests", None)

    def datapoints(self):
        return structure.POLICY_FIELDS


class ActionForm(_LinkedForm):
    text_prefix = "form.disclosures_action"
    link_fields = ("policies", "iros")
    climate_fields = ("kind", "decarbonisation_lever", "achieved_reduction_tco2e", "expected_reduction_tco2e")
    blocks = (
        ("disclosures.block.action", ["name", "kind", "description", "timeframe", "scope", "expected_outcomes", "related_to_water_stress"]),
        ("disclosures.block.climate", ["decarbonisation_lever", "achieved_reduction_tco2e", "expected_reduction_tco2e"]),
        ("disclosures.block.money", ["resources_type", "preconditions", "resources_amount_eur", "resources_line_item",
                                     "future_resources_min_eur", "future_resources_max_eur"]),
    )

    class Meta:
        model = Action
        fields = [
            "name", "kind", "description", "timeframe", "scope", "expected_outcomes", "decarbonisation_lever",
            "achieved_reduction_tco2e", "expected_reduction_tco2e", "resources_type", "preconditions", "resources_amount_eur",
            "resources_line_item", "future_resources_min_eur", "future_resources_max_eur", "related_to_water_stress", "policies", "iros",
        ]
        widgets = {f: forms.Textarea(attrs={"rows": 3}) for f in ["description", "scope", "expected_outcomes", "resources_type", "preconditions"]} | {
            f: forms.CheckboxSelectMultiple for f in ["policies", "iros"]
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if "kind" in self.fields:
            self.fields["kind"].choices = _enum(ActionKind, "disclosures.action_kind", blank=True)
            self.fields["kind"].required = True

    def datapoints(self):
        return structure.ACTION_FIELDS


BOOL_CHOICES = [("", "disclosures.answer.choose"), ("true", "disclosures.answer.yes"), ("false", "disclosures.answer.no")]


class TargetForm(_LinkedForm):
    text_prefix = "form.disclosures_target"
    link_fields = ("policies", "actions", "iros")
    climate_fields = (
        "is_ghg_target", "covers_scope1", "covers_scope2", "covers_scope3", "scope2_method", "share_scope1", "share_scope2",
        "share_scope3", "diverges_from_inventory", "coverage_scope1", "coverage_scope2", "coverage_scope3", "gases_covered",
        "statement_1_5", "framework_and_pathway", "future_developments",
    )
    blocks = (
        ("disclosures.block.target", ["name", "relation_to_policies", "metric_kind", "unit", "intensity_denominator", "scope_description",
                                      "milestones_description", "methodology", "required_by_law", "scenarios", "science_based"]),
        ("disclosures.block.ghg", ["is_ghg_target", "covers_scope1", "covers_scope2", "covers_scope3", "scope2_method", "share_scope1",
                                   "share_scope2", "share_scope3", "diverges_from_inventory", "coverage_scope1", "coverage_scope2",
                                   "coverage_scope3", "gases_covered", "statement_1_5", "framework_and_pathway", "future_developments"]),
    )

    class Meta:
        model = Target
        fields = [
            "name", "relation_to_policies", "is_ghg_target", "metric_kind", "unit", "intensity_denominator", "scope_description",
            "milestones_description", "methodology", "required_by_law", "scenarios", "science_based", "covers_scope1", "covers_scope2",
            "covers_scope3", "scope2_method", "share_scope1", "share_scope2", "share_scope3", "diverges_from_inventory",
            "coverage_scope1", "coverage_scope2", "coverage_scope3", "gases_covered", "statement_1_5", "framework_and_pathway",
            "future_developments", "policies", "actions", "iros",
        ]
        widgets = {
            f: forms.Textarea(attrs={"rows": 3})
            for f in ["relation_to_policies", "scope_description", "milestones_description", "methodology", "scenarios", "gases_covered",
                      "statement_1_5", "framework_and_pathway", "future_developments"]
        } | {f: forms.CheckboxSelectMultiple for f in ["policies", "actions", "iros"]}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["metric_kind"].choices = _enum(MetricKind, "disclosures.metric_kind", blank=True)
        if "scope2_method" in self.fields:
            self.fields["scope2_method"].choices = _enum(Scope2Method, "calc.method", blank=True)
        self.fields["unit"].required = False
        for name in ["required_by_law", "science_based"]:
            self.fields[name] = forms.TypedChoiceField(
                choices=_choices(BOOL_CHOICES), coerce=lambda v: v == "true", label=self.fields[name].label, help_text=self.fields[name].help_text
            )
            if self.instance.pk:
                self.initial[name] = "true" if getattr(self.instance, name) else "false"

    def datapoints(self):
        return structure.TARGET_FIELDS

    def values(self):
        values = super().values()
        if self.topic != "E1":
            values["is_ghg_target"] = False  # a GHG emission reduction target is E1 only
        return values


class TargetValueForm(TextLabelsMixin, forms.Form):
    text_prefix = "form.disclosures_value"
    kind = forms.ChoiceField()
    year = forms.IntegerField(min_value=1990, max_value=2100)
    value = forms.DecimalField(max_digits=20, decimal_places=4, min_value=0)
    source = forms.CharField(max_length=300, required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["kind"].choices = _enum(ValueKind, "disclosures.value_kind")


def _read(field, value, kind):
    """One saved value as text to read. An empty value is ''."""
    if value in (None, ""):
        return ""
    if isinstance(field, forms.ChoiceField):
        return str(dict(field.choices).get(value, value))
    if kind == structure.YEAR:
        return str(value)
    if kind in (structure.AMOUNT, structure.PERCENT, structure.COUNT):
        from core.numbers import format_number

        return format_number(Decimal(str(value)), 0 if kind == structure.COUNT else None)
    return str(value)


def _unit(kind):
    return {structure.PERCENT: "%", structure.AMOUNT: t("disclosures.unit.eur"), structure.COUNT: t("unit.persons")}.get(kind, "")
