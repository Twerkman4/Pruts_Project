from django.contrib.auth import logout
from django.shortcuts import redirect
from django.utils import timezone
from django.urls import Resolver404, resolve, reverse

from .services import LOGIN_AT_SESSION_KEY, MAX_SESSION_HOURS, has_confirmed_two_factor

OPEN_URL_NAMES = {
    "accounts:login",
    "accounts:logout",
    "accounts:password_change",
    "accounts:two_factor_setup",
    "accounts:two_factor_verify",
}


class EnforceAccountSecurityMiddleware:
    """After login, a user must (1) change a temporary password, (2) set up two-factor, (3) enter a code.

    Until all three are done, every page except the ones in OPEN_URL_NAMES redirects.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = request.user
        if user.is_authenticated:
            try:
                name = resolve(request.path_info).view_name
            except Resolver404:
                name = None
            if name not in OPEN_URL_NAMES:
                if user.must_change_password:
                    return redirect(reverse("accounts:password_change"))
                if not has_confirmed_two_factor(user):
                    return redirect(reverse("accounts:two_factor_setup"))
                if not user.is_verified():
                    return redirect(reverse("accounts:two_factor_verify"))
        return self.get_response(request)


class SessionLifetimeMiddleware:
    """The server ends every session MAX_SESSION_HOURS after login, also when the user is active (SPEC 8). A session
    without a login time (from before this rule) is ended too. The browser cookie plays no part in this check."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated:
            if not request.user.tenant.is_active:
                # A blocked customer is locked out at once, also with an open session (security audit F5).
                logout(request)
                return redirect(reverse("accounts:login") + "?blocked=1")
            login_at = request.session.get(LOGIN_AT_SESSION_KEY)
            age = None if login_at is None else timezone.now().timestamp() - float(login_at)
            if age is None or age < 0 or age > MAX_SESSION_HOURS * 3600:
                logout(request)
                return redirect(reverse("accounts:login") + "?ended=1")
        return self.get_response(request)
