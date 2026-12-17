from django import forms

from core.forms import TextLabelsMixin
from core.texts import t

from tenancy.models import ConsolidationUnit, Entity

from .models import Actuality, Effect, IROType, TimeHorizon, ValueChainLocation

SCORE_CHOICES = [(n, str(n)) for n in range(1, 6)]


def _choices(enum, prefix, blank=False):
    items = [(value, t(f"{prefix}.{value}")) for value in enum.values]
    return ([("", t("dma.choice.not_applicable"))] + items) if blank else items


class ItemForm(TextLabelsMixin, forms.Form):
    text_prefix = "form.dma_item"
    impact_score = forms.TypedChoiceField(choices=SCORE_CHOICES, coerce=int, widget=forms.RadioSelect)
    financial_score = forms.TypedChoiceField(choices=SCORE_CHOICES, coerce=int, widget=forms.RadioSelect)
    justification = forms.CharField(widget=forms.Textarea(attrs={"rows": 5}), max_length=5000)


class ThresholdForm(TextLabelsMixin, forms.Form):
    text_prefix = "form.dma_threshold"
    impact_threshold = forms.TypedChoiceField(choices=SCORE_CHOICES, coerce=int)
    financial_threshold = forms.TypedChoiceField(choices=SCORE_CHOICES, coerce=int)


class EntitySpecificTopicForm(TextLabelsMixin, forms.Form):
    text_prefix = "form.dma_entity_specific"
    name = forms.CharField(max_length=200)
    description = forms.CharField(widget=forms.Textarea(attrs={"rows": 3}), max_length=2000)


class IROForm(TextLabelsMixin, forms.Form):
    text_prefix = "form.dma_iro"
    description = forms.CharField(widget=forms.Textarea(attrs={"rows": 3}), max_length=2000)
    iro_type = forms.ChoiceField()
    actuality = forms.ChoiceField(required=False)
    effect = forms.ChoiceField(required=False)
    value_chain_location = forms.ChoiceField()
    time_horizon = forms.ChoiceField()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["iro_type"].choices = _choices(IROType, "dma.iro_type")
        self.fields["actuality"].choices = _choices(Actuality, "dma.actuality", blank=True)
        self.fields["effect"].choices = _choices(Effect, "dma.effect", blank=True)
        self.fields["value_chain_location"].choices = _choices(ValueChainLocation, "dma.value_chain")
        self.fields["time_horizon"].choices = _choices(TimeHorizon, "dma.time_horizon")


class EvidenceForm(TextLabelsMixin, forms.Form):
    text_prefix = "form.dma_evidence"
    file = forms.FileField()


class ScopeForm(TextLabelsMixin, forms.Form):
    """"Applies to" for a material sub-topic (SPEC 5.2)."""

    text_prefix = "form.dma_scope"
    applies_to = forms.ChoiceField(choices=[("all", "all"), ("selected", "selected")], widget=forms.RadioSelect)
    units = forms.ModelMultipleChoiceField(queryset=ConsolidationUnit.objects.none(), required=False, widget=forms.CheckboxSelectMultiple)
    entities = forms.ModelMultipleChoiceField(queryset=Entity.objects.none(), required=False, widget=forms.CheckboxSelectMultiple)

    def __init__(self, group=None, *args, unit=None, entity=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["applies_to"].choices = [("all", t("dma.scope.all")), ("selected", t("dma.scope.selected"))]
        if group is not None:
            units, entities = group.units.order_by("name"), group.entities.filter(is_active=True).order_by("name")
            if unit is not None:  # the DMA of a sub-holding only reaches the entities of that sub-holding (step 85)
                from .services import scope_limits

                unit_ids, entity_ids = scope_limits(unit)
                units, entities = units.filter(id__in=unit_ids), entities.filter(id__in=entity_ids)
            if entity is not None:  # the DMA of one entity only covers that entity (step 84b)
                units, entities = units.none(), entities.filter(id=entity.id)
            self.fields["units"].queryset = units
            self.fields["entities"].queryset = entities
