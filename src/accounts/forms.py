from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password

from core.forms import TextLabelsMixin
from core.texts import t


class LoginForm(TextLabelsMixin, forms.Form):
    text_prefix = "form.login"
    email = forms.EmailField()
    password = forms.CharField(widget=forms.PasswordInput)

    def __init__(self, request=None, *args, **kwargs):
        self.request = request
        self.user = None
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned = super().clean()
        email, password = cleaned.get("email"), cleaned.get("password")
        if email and password:
            self.user = authenticate(self.request, username=email.lower(), password=password)
            if self.user is None:
                raise forms.ValidationError(t("login.error.invalid"))
            if not self.user.tenant.is_active:
                self.user = None
                raise forms.ValidationError(t("login.error.tenant_blocked"))
        return cleaned


class PasswordChangeForm(TextLabelsMixin, forms.Form):
    text_prefix = "form.password_change"
    current_password = forms.CharField(widget=forms.PasswordInput)
    new_password = forms.CharField(widget=forms.PasswordInput)
    repeat_password = forms.CharField(widget=forms.PasswordInput)

    def __init__(self, user, *args, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_current_password(self):
        value = self.cleaned_data["current_password"]
        if not self.user.check_password(value):
            raise forms.ValidationError(t("password_change.error.current_wrong"))
        return value

    def clean(self):
        cleaned = super().clean()
        new, repeat = cleaned.get("new_password"), cleaned.get("repeat_password")
        if new and repeat and new != repeat:
            raise forms.ValidationError(t("password_change.error.no_match"))
        if new:
            try:
                validate_password(new, self.user)
            except forms.ValidationError as exc:
                self.add_error("new_password", forms.ValidationError(t("password_change.error.too_weak")))
                del exc
        return cleaned


class ConfirmPasswordForm(TextLabelsMixin, forms.Form):
    """Asks the current password again before a change to the user's own login (My settings, step 51)."""

    text_prefix = "form.confirm_password"
    current_password = forms.CharField(widget=forms.PasswordInput)

    def __init__(self, user, *args, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_current_password(self):
        value = self.cleaned_data["current_password"]
        if not self.user.check_password(value):
            raise forms.ValidationError(t("password_change.error.current_wrong"))
        return value


class CodeForm(TextLabelsMixin, forms.Form):
    text_prefix = "form.code"
    code = forms.CharField(max_length=16, widget=forms.TextInput(attrs={"autocomplete": "one-time-code"}))
