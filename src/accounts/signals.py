from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.dispatch import receiver

from audit.models import AuditAction
from audit.services import record


@receiver(user_logged_in)
def log_login(sender, request, user, **kwargs):
    record(AuditAction.LOGIN, actor=user, obj=user)


@receiver(user_logged_in)
def start_session_clock(sender, request, user, **kwargs):
    """Store the login time and give the session a fixed end (SPEC 8). A fixed end date is not moved by later changes
    of the session, so activity never extends it. The middleware below refuses the session after that time."""
    from datetime import timedelta

    from django.utils import timezone

    from .services import LOGIN_AT_SESSION_KEY, MAX_SESSION_HOURS

    session = getattr(request, "session", None)
    if session is None:
        return
    now = timezone.now()
    session[LOGIN_AT_SESSION_KEY] = now.timestamp()
    session.set_expiry(now + timedelta(hours=MAX_SESSION_HOURS))


@receiver(user_logged_out)
def log_logout(sender, request, user, **kwargs):
    if user is not None:
        record(AuditAction.LOGOUT, actor=user, obj=user)


@receiver(user_login_failed)
def log_login_failed(sender, credentials, request=None, **kwargs):
    # Never log the password. Only the email that was typed.
    email = str(credentials.get("username") or credentials.get("email") or "")[:254]
    record(AuditAction.LOGIN_FAILED, actor_label=email or "unknown", new={"email": email})
