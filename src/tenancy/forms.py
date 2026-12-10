from django import forms

from accounts.models import Role
from core.forms import TextLabelsMixin
from tenancy.models import Entity, PeriodStatus, ReportingPeriod


class EntityForm(TextLabelsMixin, forms.ModelForm):
    text_prefix = "form.entity"

    class Meta:
        model = Entity
        fields = ["name", "country", "local_currency", "legal_identifier", "is_active"]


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
