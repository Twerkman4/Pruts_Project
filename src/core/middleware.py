from core import numbers


class NumberFormatMiddleware:
    """Show and read numbers in the notation the logged-in user chose (SPEC 5.7)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        style = user.number_format if user is not None and user.is_authenticated else numbers.DEFAULT
        token = numbers.activate(style)
        try:
            return self.get_response(request)
        finally:
            numbers.reset(token)


class ContextMiddleware:
    """The period the user chose in the top bar stays the same in every module (SPEC 8). Kept in the session."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        from access.policy import reset_periods, select_periods

        token = select_periods(request.session.get("periods", {}) if hasattr(request, "session") else {})
        try:
            return self.get_response(request)
        finally:
            reset_periods(token)
