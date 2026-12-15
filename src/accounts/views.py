import base64
import io

import qrcode
import qrcode.image.svg
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_not_required, login_required
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from django_otp import login as otp_login

from audit.models import AuditAction
from audit.services import record
from core.texts import t

from . import services
from .forms import CodeForm, ConfirmPasswordForm, LoginForm, PasswordChangeForm


@login_not_required
def login_view(request):
    if request.user.is_authenticated:
        return redirect("core:home")
    form = LoginForm(request, data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        login(request, form.user)
        return redirect("core:home")
    return render(request, "accounts/login.html", {"form": form, "session_ended": request.GET.get("ended") == "1", "blocked": request.GET.get("blocked") == "1",
                                                   "session_hours": services.MAX_SESSION_HOURS})


@require_POST
def logout_view(request):
    logout(request)
    return redirect("accounts:login")


@require_POST
def logout_all_view(request):
    """Log out everywhere: ends every session of the own user, also this one (security audit S3)."""
    user = request.user
    services.end_sessions(user)
    logout(request)
    return redirect("accounts:login")


@login_required
@require_POST
def toggle_entities_view(request):
    """Menu preference of a group role: show or hide the entities in the left menu (SPEC 8). Changes no data or rights."""
    user = request.user
    old = {"show_entities": user.show_entities}
    user.show_entities = not user.show_entities
    user.save(update_fields=["show_entities"])
    record(AuditAction.UPDATE, actor=user, obj=user, old=old, new={"show_entities": user.show_entities})
    target = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        target = reverse("core:home")
    return redirect(target)


@require_POST
@login_required
def number_format_view(request):
    """The notation of numbers for this user (SPEC 5.7). Changes no data or rights."""
    from core import numbers

    user = request.user
    choice = request.POST.get("number_format", "")
    if choice in numbers.CHOICES and choice != user.number_format:
        old = {"number_format": user.number_format}
        user.number_format = choice
        user.save(update_fields=["number_format"])
        record(AuditAction.UPDATE, actor=user, obj=user, old=old, new={"number_format": choice})
    target = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        target = reverse("core:home")
    return redirect(target)


@login_required
def password_change_view(request):
    form = PasswordChangeForm(request.user, data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        services.change_own_password(request.user, form.cleaned_data["new_password"])
        # Changing the password ends the session; log in again with the same session to continue.
        login(request, request.user)
        messages.success(request, t("password_change.done"))
        return redirect("accounts:settings" if request.GET.get("from") == "settings" else "core:home")
    return render(request, "accounts/password_change.html", {"form": form, "from_settings": request.GET.get("from") == "settings"})


@login_required
def settings_view(request):
    """My settings (step 51): profile, display, security and help in one place. Changes nothing by itself."""
    from django_otp.plugins.otp_totp.models import TOTPDevice

    from accounts.models import ENTITY_ROLES, RoleAssignment

    roles = RoleAssignment.objects.active().filter(user=request.user).select_related("group", "entity").order_by("group__name", "role")
    return render(request, "accounts/settings.html", {
        "roles": roles,
        "has_group_role": any(a.role not in ENTITY_ROLES for a in roles),
        "device": TOTPDevice.objects.filter(user=request.user, confirmed=True).first(),
        "codes_left": services.recovery_codes_left(request.user),
        "codes_form": ConfirmPasswordForm(request.user),
    })


@login_required
@require_POST
def recovery_codes_view(request):
    """New recovery codes after the current password (step 51). The codes are shown once."""
    form = ConfirmPasswordForm(request.user, data=request.POST)
    if not form.is_valid() or not services.has_confirmed_two_factor(request.user):
        messages.error(request, t("settings.codes_error"))
        return redirect("accounts:settings")
    codes = services.renew_recovery_codes(request.user)
    return render(request, "accounts/recovery_codes.html", {"codes": codes, "from_settings": True})


def _qr_svg(uri):
    image = qrcode.make(uri, image_factory=qrcode.image.svg.SvgPathImage, box_size=8)
    buffer = io.BytesIO()
    image.save(buffer)
    return buffer.getvalue().decode("utf-8")


@login_required
def two_factor_setup_view(request):
    if services.has_confirmed_two_factor(request.user):
        return redirect("accounts:two_factor_verify")
    device = services.unconfirmed_totp_device(request.user)
    form = CodeForm(data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        if device.verify_token(form.cleaned_data["code"].strip()):
            codes = services.confirm_totp_device(request.user, device)
            otp_login(request, device)
            return render(request, "accounts/recovery_codes.html", {"codes": codes})
        form.add_error("code", t("two_factor.error.wrong_code"))
    secret_b32 = base64.b32encode(device.bin_key).decode("ascii").rstrip("=")
    return render(
        request,
        "accounts/two_factor_setup.html",
        {"form": form, "qr_svg": _qr_svg(device.config_url), "secret": secret_b32},
    )


@login_required
def two_factor_verify_view(request):
    if request.user.is_verified():
        return redirect("core:home")
    form = CodeForm(data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        device = services.device_for_code(request.user, form.cleaned_data["code"].strip())
        if device is not None:
            otp_login(request, device)
            return redirect("core:home")
        form.add_error("code", t("two_factor.error.wrong_code"))
    return render(request, "accounts/two_factor_verify.html", {"form": form})


@login_required
def tour_view(request):
    """Start the spotlight tour on the user's own entity pages (step 63). With ?cards=1, or without an entity with a
    data request, the same steps show as cards on this page. Shows no data."""
    from . import tour

    if not request.GET.get("cards") and "card" not in request.GET:
        steps = tour.spotlight_steps(request.user)
        if steps:
            request.session[tour.SESSION_KEY] = steps
            return redirect(f"{steps[0]['url']}?tour=1")
    try:
        number = int(request.GET.get("card", "1"))
    except ValueError:
        number = 1
    count = tour.card_count()
    number = min(max(number, 1), count)
    keys = tour.card_keys(number, tour.is_entity_manager(request.user))
    return render(
        request,
        "accounts/tour.html",
        {
            "card": keys,
            "number": number,
            "count": count,
            "previous": number - 1 if number > 1 else None,
            "next": number + 1 if number < count else None,
        },
    )


@require_POST
@login_required
def tour_done_view(request):
    """Finish or skip the tour. Stored and logged once; going through it again later changes nothing."""
    from . import tour

    outcome = "finished" if request.POST.get("outcome") == "finished" else "skipped"
    tour.mark_done(request.user, outcome)
    request.session.pop(tour.SESSION_KEY, None)
    return redirect("core:home")
