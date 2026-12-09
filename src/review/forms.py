from django import forms

from core.forms import TextLabelsMixin
from core.texts import t

from .models import Capacity


class CommentForm(TextLabelsMixin, forms.Form):
    text_prefix = "form.review_comment"
    target = forms.ChoiceField()
    text = forms.CharField(widget=forms.Textarea(attrs={"rows": 3}), max_length=4000)

    def __init__(self, *args, targets, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["target"].choices = targets


class ReplyForm(TextLabelsMixin, forms.Form):
    text_prefix = "form.review_reply"
    text = forms.CharField(widget=forms.Textarea(attrs={"rows": 2}), max_length=4000)


class ApproveForm(TextLabelsMixin, forms.Form):
    text_prefix = "form.approve"
    capacity = forms.ChoiceField()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["capacity"].choices = [(v, t(f"review.capacity.{v}")) for v in Capacity.values]
