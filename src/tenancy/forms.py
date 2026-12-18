from django import forms

from accounts.models import Role
from core.forms import TextLabelsMixin
from tenancy.models import ConsolidationApproach, ConsolidationUnit, Entity, PeriodStatus, ReportingGroup, ReportingPeriod, UnitProcess


class EntityForm(TextLabelsMixin, forms.ModelForm):
    text_prefix = "form.entity"

    class Meta:
        model = Entity
        fields = ["name", "code", "country", "local_currency", "legal_identifier", "unit", "is_active", "own_dma"]

    def __init__(self, group=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["unit"].queryset = group.units.order_by("name") if group is not None else ConsolidationUnit.objects.none()
        self.fields["unit"].required = False
        _country_and_currency(self, "country", "local_currency", default_currency=group.reporting_currency if group else "")


def _country_and_currency(form, country, currency, default_currency=""):
    """Drop-down lists for country and currency instead of free text (step 51)."""
    from core.choices import country_choices, currency_choices, with_empty
    from core.texts import t

    current = (form.initial.get(currency) or getattr(form.instance, currency, "") or default_currency or "").upper()
    for name, choices in [(country, country_choices()), (currency, currency_choices(current))]:
        old = form.fields[name]
        error = t("form.error.country" if name == country else "form.error.currency")
        form.fields[name] = forms.ChoiceField(choices=with_empty(choices, t("form.choose")), required=True,
                                              label=old.label, help_text=old.help_text,
                                              error_messages={"invalid_choice": error, "required": error})
    if not form.is_bound and not form.initial.get(currency) and default_currency:
        form.initial[currency] = default_currency


class UnitForm(TextLabelsMixin, forms.Form):
    text_prefix = "form.unit"
    name = forms.CharField(max_length=200)
    code = forms.CharField(max_length=20, required=False)
    process = forms.ChoiceField(choices=UnitProcess.choices, initial=UnitProcess.NONE, required=False)
    parent = forms.ModelChoiceField(queryset=ConsolidationUnit.objects.none(), required=False)
    dma_from = forms.ModelChoiceField(queryset=ConsolidationUnit.objects.none(), required=False)

    def __init__(self, group=None, *args, exclude=None, **kwargs):
        super().__init__(*args, **kwargs)
        from core.texts import t

        self.fields["process"].choices = [(v, t(f"consolidation.process.{v}")) for v in UnitProcess.values]

        if group is None:
            return
        units = group.units.order_by("name")
        if exclude is not None:
            units = units.exclude(pk=exclude.pk)
        self.fields["parent"].queryset = units
        self.fields["dma_from"].queryset = units.filter(process=UnitProcess.DMA_SCOPE)


class PeriodForm(TextLabelsMixin, forms.ModelForm):
    text_prefix = "form.period"

    class Meta:
        model = ReportingPeriod
        fields = ["name", "start_date", "end_date", "esrs_version"]
        widgets = {"start_date": forms.DateInput(attrs={"type": "date"}), "end_date": forms.DateInput(attrs={"type": "date"})}


class PeriodStatusForm(TextLabelsMixin, forms.Form):
    text_prefix = "form.period_status"
    status = forms.ChoiceField(choices=PeriodStatus.choices)


class UserCreateForm(TextLabelsMixin, forms.Form):
    text_prefix = "form.user"
    email = forms.EmailField()
    full_name = forms.CharField(max_length=200)


class RoleAssignForm(TextLabelsMixin, forms.Form):
    text_prefix = "form.role"
    role = forms.ChoiceField(choices=Role.choices)
    entity = forms.ModelChoiceField(queryset=Entity.objects.none(), required=False)
    unit = forms.ModelChoiceField(queryset=ConsolidationUnit.objects.none(), required=False)
    valid_until = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))

    def __init__(self, group, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from core.texts import t

        self.fields["role"].choices = [(value, t(f"role.{value}")) for value in Role.values]
        self.fields["entity"].queryset = group.entities.order_by("name")
        self.fields["unit"].queryset = group.units.filter(process=UnitProcess.DMA_SCOPE).order_by("name")  # step 84


class GroupSettingsForm(TextLabelsMixin, forms.ModelForm):
    """The settings of the group (SPEC 8, step 40). The choice labels come from the language file."""

    text_prefix = "form.group"

    class Meta:
        model = ReportingGroup
        fields = ["name", "code", "country", "reporting_currency", "consolidation_approach"]

    def __init__(self, *args, **kwargs):
        from core.texts import t

        super().__init__(*args, **kwargs)
        self.fields["consolidation_approach"].choices = [
            (value, t(f"consolidation_approach.{value}")) for value in ConsolidationApproach.values]
        _country_and_currency(self, "country", "reporting_currency")
