"""Save and Save and close (step 51): one rule for every edit screen.

The command bar of an edit screen has two submit buttons with the same form: *Save* keeps the user on the screen
and *Save and close* goes back to the list or the page above. The button sends `_after=close`; the view calls
`after_save` instead of choosing a page itself."""

from django.shortcuts import redirect

CLOSE = "close"


def wants_close(request) -> bool:
    return request.POST.get("_after") == CLOSE


def after_save(request, stay_url, close_url):
    return redirect(close_url if wants_close(request) else stay_url)
