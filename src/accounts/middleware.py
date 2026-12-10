from django.shortcuts import redirect
from django.urls import Resolver404, resolve, reverse

from .services import has_confirmed_two_factor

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
