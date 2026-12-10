from django import forms

from core.texts import t


class NotationDecimalField(forms.DecimalField):
    """A decimal field that reads and shows numbers in the notation of the user (SPEC 5.7). A text box, because a
    browser number box only knows the point as decimal mark."""

    widget = forms.TextInput

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.widget.attrs.setdefault("inputmode", "decimal")

    def to_python(self, value):
        from core import numbers

        if value in self.empty_values:
            return None
        try:
            return numbers.parse(value)
        except numbers.NumberFormatError:
            raise forms.ValidationError(self.error_messages["invalid"], code="invalid") from None

    def prepare_value(self, value):
        from decimal import Decimal

        from core import numbers

        return numbers.format_number(value) if isinstance(value, Decimal) else value

    def widget_attrs(self, widget):
        return {k: v for k, v in super().widget_attrs(widget).items() if k not in ("step", "min", "max")}


def use_notation(form):
    """Swap every plain decimal field of a form for one in the notation of the user."""
    for name, field in list(form.fields.items()):
        if type(field) is forms.DecimalField:
            new = NotationDecimalField(
                required=field.required, max_digits=field.max_digits, decimal_places=field.decimal_places,
                min_value=field.min_value, max_value=field.max_value, label=field.label, help_text=field.help_text,
                initial=field.initial, validators=[v for v in field.validators if v not in field.default_validators],
            )
            new.widget.attrs.update({k: v for k, v in field.widget.attrs.items() if k not in ("step", "min", "max")})
            form.fields[name] = new


class TextLabelsMixin:
    """Sets labels and help texts from the language file: keys '<prefix>.<field>.label' and '.help'."""

    text_prefix = ""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from core.texts import load_texts
        from django.conf import settings

        use_notation(self)
        texts = load_texts(settings.TEXTS_LANGUAGE)
        for name, field in self.fields.items():
            field.label = t(f"{self.text_prefix}.{name}.label")
            help_key = f"{self.text_prefix}.{name}.help"
            if help_key in texts:
                field.help_text = texts[help_key]


class ReasonForm(TextLabelsMixin, forms.Form):
    text_prefix = "form.reason"
    reason = forms.CharField(widget=forms.Textarea(attrs={"rows": 3}), max_length=2000)
