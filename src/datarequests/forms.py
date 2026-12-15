from django import forms

from core.forms import TextLabelsMixin
from core.texts import t

from .models import AnswerLabel, AnswerType, SiteType
from .kinds import label as kind_label


class StartRequestForm(TextLabelsMixin, forms.Form):
    text_prefix = "form.datarequest"
    deadline = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))


class SiteForm(TextLabelsMixin, forms.Form):
    text_prefix = "form.site"
    name = forms.CharField(max_length=200)
    site_type = forms.ChoiceField()
    country = forms.ChoiceField()

    def __init__(self, *args, **kwargs):
        from core.choices import country_choices, with_empty

        super().__init__(*args, **kwargs)
        self.fields["site_type"].choices = [(v, t(f"site.type.{v}")) for v in SiteType.values]
        # Step 63: an ISO 3166-1 list instead of a typed code; the list shows the two-letter code next to the name.
        self.fields["country"].choices = with_empty(country_choices(), t("form.choose"))
        self.fields["country"].widget.attrs.update({"data-searchable": t("site.country_search"), "data-show-code": ""})


class AnswerForm(TextLabelsMixin, forms.Form):
    """Fields depend on the question. The value is kept as text so the service can parse it as an exact decimal."""

    text_prefix = "form.answer"
    kind = forms.ChoiceField()
    value = forms.CharField(max_length=40, required=False)
    text = forms.CharField(max_length=300, required=False)
    label = forms.ChoiceField()
    reason = forms.CharField(widget=forms.Textarea(attrs={"rows": 3}), max_length=2000, required=False)

    def __init__(self, *args, question, kind_keys=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["label"].choices = [(v, t(f"answer.label.{v}")) for v in AnswerLabel.values]
        keys = [k["key"] for k in question.kinds] if kind_keys is None else kind_keys
        if keys:
            self.fields["kind"].choices = [(k, f'{kind_label(k)} ({t(f"unit.{question.unit_for(k)}")})') for k in keys]
            self.fields["kind"].required = False
        else:
            del self.fields["kind"]
        if question.answer_type == AnswerType.NUMBER:
            self.fields["value"].label = t("form.answer.value.label_unit", unit=t(f"unit.{question.unit}")) if not keys else t(
                "form.answer.value.label"
            )
            if question.asks_text:
                self.fields["text"].label = t(f"q.{question.key}.text_label")
            else:
                del self.fields["text"]
        else:
            del self.fields["value"]
            self.fields["text"].label = t(f"q.{question.key}.text_label")


class EvidenceForm(TextLabelsMixin, forms.Form):
    text_prefix = "form.evidence"
    file = forms.FileField()
