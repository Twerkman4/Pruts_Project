from django import forms

from core.forms import TextLabelsMixin
from core.texts import t

from .models import SPEND_BASED, LineLabel
from . import services


class CategoryStatusForm(TextLabelsMixin, forms.Form):
    text_prefix = "form.scope3_status"
    status = forms.ChoiceField()
    reason = forms.CharField(widget=forms.Textarea(attrs={"rows": 1}), max_length=2000, required=False)

    def __init__(self, *args, number, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["status"].choices = [(v, t(f"scope3.status.{v}")) for v in services.allowed_statuses(number)]


class SpendCategoryForm(TextLabelsMixin, forms.Form):
    text_prefix = "form.spend_category"
    name = forms.CharField(max_length=100)
    scope3_number = forms.TypedChoiceField(coerce=int)
    sector_code = forms.ChoiceField()

    def __init__(self, *args, form_id="", **kwargs):
        super().__init__(*args, **kwargs)
        if form_id:  # step 75: the add row sits in the table; its fields belong to a form outside the table
            for field in self.fields.values():
                field.widget.attrs["form"] = form_id
            self.fields["name"].widget.attrs["placeholder"] = t("scope3.add_placeholder")
        self.fields["scope3_number"].choices = [(n, f"{n}. {t(f'scope3.category.{n}')}") for n in sorted(SPEND_BASED)]
        self.fields["sector_code"].choices = [(s.code, f"{s.code} {s.name}") for s in services.selectable_sectors()]


class RenameForm(TextLabelsMixin, forms.Form):
    text_prefix = "form.spend_category"
    name = forms.CharField(max_length=100)


class SpendLineForm(TextLabelsMixin, forms.Form):
    """The amount is kept as text so the service can parse it as an exact decimal."""

    text_prefix = "form.spend_line"
    spend_category = forms.TypedChoiceField(coerce=int)
    amount = forms.CharField(max_length=40)
    currency = forms.ChoiceField()
    supplier_country = forms.ChoiceField()
    description = forms.CharField(max_length=300, required=False)
    label = forms.ChoiceField()
    reason = forms.CharField(widget=forms.Textarea(attrs={"rows": 1}), max_length=2000, required=False)

    def __init__(self, *args, group, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["spend_category"].choices = [
            (sc.id, f"{sc.name} ({t('scope3.category_short', number=sc.scope3_number)})")
            for sc in group.spend_categories.filter(is_active=True)
        ]
        self.fields["currency"].choices = [(c, c) for c in services.currencies()]
        self.fields["supplier_country"].choices = [(loc.code, f"{loc.name} ({loc.code})") for loc in services.locations()]
        self.fields["label"].choices = [(v, t(f"scope3.label.{v}")) for v in LineLabel.values]


class SubmitForm(TextLabelsMixin, forms.Form):
    text_prefix = "form.scope3_submit"
    third_party_confirmed = forms.BooleanField()
