from django import forms

from accounts.models import Role
from core.forms import TextLabelsMixin
from tenancy.models import ConsolidationUnit, Entity, PeriodStatus, ReportingPeriod


class EntityForm(TextLabelsMixin, forms.ModelForm):
    text_prefix = "form.entity"

    class Meta:
        model = Entity
        fields = ["name", "country", "local_currency", "legal_identifier", "unit", "is_active"]

    def __init__(self, group=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["unit"].queryset = group.units.order_by("name") if group is not None else ConsolidationUnit.objects.none()
        self.fields["unit"].required = False


class UnitForm(TextLabelsMixin, forms.Form):
    text_prefix = "form.unit"
    name = forms.CharField(max_length=200)
    parent = forms.ModelChoiceField(queryset=ConsolidationUnit.objects.none(), required=False)

    def __init__(self, group=None, *args, exclude=None, **kwargs):
        super().__init__(*args, **kwargs)
        if group is None:
            return
        units = group.units.order_by("name")
        if exclude is not None:
            units = units.exclude(pk=exclude.pk)
        self.fields["parent"].queryset = units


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
    valid_until = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))

    def __init__(self, group, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["entity"].queryset = group.entities.order_by("name")
