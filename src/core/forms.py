from django import forms

from core.texts import t


class TextLabelsMixin:
    """Sets labels and help texts from the language file: keys '<prefix>.<field>.label' and '.help'."""

    text_prefix = ""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from core.texts import load_texts
        from django.conf import settings

        texts = load_texts(settings.TEXTS_LANGUAGE)
        for name, field in self.fields.items():
            field.label = t(f"{self.text_prefix}.{name}.label")
            help_key = f"{self.text_prefix}.{name}.help"
            if help_key in texts:
                field.help_text = texts[help_key]


class ReasonForm(TextLabelsMixin, forms.Form):
    text_prefix = "form.reason"
    reason = forms.CharField(widget=forms.Textarea(attrs={"rows": 3}), max_length=2000)
