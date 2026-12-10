from django import forms

from core.forms import TextLabelsMixin


class NoteForm(TextLabelsMixin, forms.Form):
    text_prefix = "form.note"
    text = forms.CharField(widget=forms.Textarea(attrs={"rows": 5}), required=False, max_length=10000)
