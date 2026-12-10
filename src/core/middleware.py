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
