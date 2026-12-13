"""A cache that lives for one web request only (load test, SPEC 8: 50 concurrent users).

Some reads are repeated many times while one page is built, for example the group's start questions that switch a
question on (datarequests.conditions). The cache keeps such a read for the rest of the request. It is empty at the
start of every request, and a change to a cached model clears it at once, so a page never shows an old value.
Outside a web request (tests that call services, management commands) there is no cache: every read goes to the
database, as before.
"""

from contextvars import ContextVar

_store: ContextVar[dict | None] = ContextVar("request_cache", default=None)
_MISSING = object()


def get_or_set(key, compute):
    """The value for key in this request; compute() runs on the first read only. Without a request: always compute()."""
    store = _store.get()
    if store is None:
        return compute()
    value = store.get(key, _MISSING)
    if value is _MISSING:
        value = store[key] = compute()
    return value


def clear(*args, **kwargs):
    """Forget everything cached in this request. Connected to post_save and post_delete of cached models."""
    store = _store.get()
    if store is not None:
        store.clear()


class RequestCacheMiddleware:
    """Gives each request its own empty cache."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        token = _store.set({})
        try:
            return self.get_response(request)
        finally:
            _store.reset(token)
