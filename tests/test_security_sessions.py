"""Security audit (13 Dec 2026): every user must log in again at the latest 12 hours after login, enforced by the
server. Time is simulated by moving django.utils.timezone.now (the clock of the session store); the browser cookie
is kept, so only the server can refuse.

The tool has no access tokens, no refresh tokens, no "remember me" and no SSO (see the tests at the end, which fail
as soon as one of them is added without a test for the 12 hour rule).

Tests marked xfail(strict=True) prove a weakness that exists today (docs/security-audit-2026-12-13.md).
"""

from contextlib import contextmanager
from datetime import timedelta
from unittest import mock

import pytest
from django.conf import settings
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from accounts import services as account_services
from accounts.models import RoleAssignment
from tests.conftest import totp_token
from tests.test_security_tenants import _all_patterns, second_group  # noqa: F401 (pytest fixture)

MAX_SESSION = timedelta(hours=8)  # SPEC 8 (14 Dec 2026): 8 hours, within the audit requirement of at most 12
REAL_NOW = timezone.now


@contextmanager
def clock(offset):
    """Run the server as if it were `offset` later than the real time."""
    with mock.patch("django.utils.timezone.now", lambda: REAL_NOW() + offset):
        yield


def real_login(fx, email="admin@northwind.example"):
    """The full login of a user: password, then the code of the authenticator app."""
    client = Client()
    response = client.post(reverse("accounts:login"), {"email": email, "password": fx.password})
    assert response.status_code == 302
    from accounts.models import User

    device = User.objects.get(email=email).totpdevice_set.get(confirmed=True)
    response = client.post(reverse("accounts:two_factor_verify"), {"code": totp_token(device)})
    assert response.status_code == 302 and response.url == reverse("core:home")
    assert is_logged_in(client)
    return client


def is_logged_in(client):
    """Logged in: the start page opens, or sends the user on to the first-login tour (step 50), not to the login."""
    response = client.get(reverse("core:home"))
    return response.status_code == 200 or (response.status_code == 302 and response.url == reverse("accounts:tour"))


def group_page(client, fx):
    return client.get(reverse("tenancy:entity_list", args=[fx.groups["northwind"].id])).status_code


# 12 hours ------------------------------------------------------------------------------------------------------------

def test_configured_session_age_is_at_most_8_hours():
    assert settings.SESSION_COOKIE_AGE <= MAX_SESSION.total_seconds()


def test_session_without_activity_is_refused_after_8_hours(fx):
    client = real_login(fx)
    with clock(MAX_SESSION + timedelta(minutes=1)):
        assert not is_logged_in(client)
        assert group_page(client, fx) in (302, 403)


def test_session_with_page_views_is_refused_after_8_hours(fx):
    """Reading pages every hour does not extend the session."""
    client = real_login(fx)
    for hour in range(1, 8):
        with clock(timedelta(hours=hour)):
            assert is_logged_in(client)
    with clock(MAX_SESSION + timedelta(minutes=1)):
        assert not is_logged_in(client)


def test_active_session_is_refused_8_hours_after_login(fx):
    client = real_login(fx)
    group = fx.groups["northwind"]
    period = fx.periods[("northwind", "fy2026")]
    for minutes in (120, 240, 360, 470):
        with clock(timedelta(minutes=minutes)):
            response = client.post(reverse("core:select_period"), {"group": group.id, "period": period.id})
            assert response.status_code == 302
    with clock(MAX_SESSION + timedelta(minutes=1)):
        assert not is_logged_in(client)


def test_server_stores_the_login_time_in_the_session(fx):
    client = real_login(fx)
    keys = set(client.session.keys())
    assert keys & {"login_at", "auth_time", "authenticated_at"}


def test_remember_me_field_does_not_extend_the_session(fx):
    client = Client()
    client.post(reverse("accounts:login"), {"email": "admin@northwind.example", "password": fx.password,
                                            "remember": "on", "remember_me": "on"})
    assert client.session.get_expiry_age() <= MAX_SESSION.total_seconds()


def test_login_sets_only_the_session_and_csrf_cookie(fx):
    """No access or refresh token in a cookie that could live longer than the session."""
    client = real_login(fx)
    assert set(client.cookies.keys()) <= {settings.SESSION_COOKIE_NAME, settings.CSRF_COOKIE_NAME}
    cookie = client.cookies[settings.SESSION_COOKIE_NAME]
    assert cookie["httponly"]
    assert int(cookie["max-age"]) <= MAX_SESSION.total_seconds()


def test_there_is_no_token_refresh_or_sso_endpoint():
    """If a token, refresh, 'remember me' or SSO login is added, this test fails: then add 12 hour tests for it."""
    words = ("token", "refresh", "remember", "sso", "oauth", "oidc", "saml", "jwt", "api")
    names = [name for name, _ in _all_patterns() if any(w in name.lower() for w in words)]
    assert names == []
    assert not [a for a in settings.INSTALLED_APPS if any(w in a.lower() for w in ("allauth", "oauth", "saml", "jwt",
                                                                                     "rest_framework", "oidc"))]


def test_session_end_is_a_fixed_date_in_the_database(fx):
    """Saving the session later (period choice) keeps the end that was set at login."""
    from django.contrib.sessions.models import Session

    client = real_login(fx)
    key = client.cookies[settings.SESSION_COOKIE_NAME].value
    end = Session.objects.get(session_key=key).expire_date
    with clock(timedelta(hours=3)):
        client.post(reverse("core:select_period"), {"group": fx.groups["northwind"].id,
                                                    "period": fx.periods[("northwind", "fy2026")].id})
    assert Session.objects.get(session_key=key).expire_date == end
    assert end <= timezone.now() + MAX_SESSION


def test_session_without_login_time_is_ended(fx, client_for):
    """Sessions from before the rule (or made in another way) have no login time: they are ended."""
    client = client_for(fx.users["admin"])
    session = client.session
    del session["login_at"]
    session.save()
    response = client.get(reverse("core:home"))
    assert response.status_code == 302 and response.url == reverse("accounts:login") + "?ended=1"
    assert not is_logged_in(client)


def test_login_page_explains_why_the_session_ended(fx):
    """When the middleware ends the session it says why. (When the session store already dropped the expired session,
    the user is simply not logged in and sees the normal login page.)"""
    client = Client()
    response = client.get(reverse("accounts:login") + "?ended=1")
    assert "Your session has ended" in response.content.decode()
    assert "Your session has ended" not in client.get(reverse("accounts:login")).content.decode()


# Logout, password change, block --------------------------------------------------------------------------------------

def test_logout_ends_the_session_on_the_server(fx):
    client = real_login(fx)
    stolen = Client()
    stolen.cookies[settings.SESSION_COOKIE_NAME] = client.cookies[settings.SESSION_COOKIE_NAME].value
    assert is_logged_in(stolen)
    client.post(reverse("accounts:logout"))
    assert not is_logged_in(stolen)


def test_own_password_change_ends_other_sessions(fx, client_for):
    laptop, other = real_login(fx), client_for(fx.users["admin"])  # a second session of the same user
    assert is_logged_in(other)
    new = "A-new-and-long-password-2026"
    response = laptop.post(reverse("accounts:password_change"),
                           {"current_password": fx.password, "new_password": new, "repeat_password": new})
    assert response.status_code == 302
    assert not is_logged_in(other)


def test_password_reset_by_group_admin_ends_sessions_of_the_user(fx):
    client = real_login(fx, "user.a@northwind.example")
    account_services.reset_password(fx.users["admin"], fx.groups["northwind"], fx.users["user_a"])
    assert not is_logged_in(client)


def test_blocked_user_is_refused_at_once(fx):
    """The tool has no 'block' button yet; is_active=False is the block in the data model."""
    client = real_login(fx, "user.a@northwind.example")
    user = fx.users["user_a"]
    user.is_active = False
    user.save(update_fields=["is_active"])
    assert not is_logged_in(client)
    assert client.get(reverse("submissions:entity_detail", args=[fx.entities["A"].id])).status_code in (302, 403)


def test_removed_role_takes_effect_at_once(fx):
    client = real_login(fx, "user.a@northwind.example")
    url = reverse("submissions:entity_detail", args=[fx.entities["A"].id])
    assert client.get(url).status_code == 200
    RoleAssignment.objects.filter(user=fx.users["user_a"]).delete()
    assert client.get(url).status_code == 403


def test_two_factor_reset_ends_existing_sessions(fx):
    client = real_login(fx, "user.a@northwind.example")
    account_services.reset_two_factor(fx.users["admin"], fx.groups["northwind"], fx.users["user_a"])
    response = client.get(reverse("accounts:two_factor_setup"))
    assert response.status_code == 302 and reverse("accounts:login") in response.url


def test_a_user_can_end_all_own_sessions():
    names = [name for name, _ in _all_patterns()]
    assert any("logout_all" in n or "sessions" in n for n in names)


# Fixes of 14 December 2026 (S2, S3, F5) -----------------------------------------------------------------------------

def test_password_reset_by_group_admin_deletes_the_sessions_of_the_user(fx):
    client = real_login(fx, "user.a@northwind.example")
    account_services.reset_password(fx.users["admin"], fx.groups["northwind"], fx.users["user_a"])
    assert not is_logged_in(client)


def test_log_out_everywhere_ends_all_sessions_of_the_user_only(fx):
    first = real_login(fx, "user.a@northwind.example")
    from tests.conftest import logged_in_client

    second = logged_in_client(fx.users["user_a"])
    other = logged_in_client(fx.users["admin"])
    assert first.post(reverse("accounts:logout_all")).status_code == 302
    assert not is_logged_in(first) and not is_logged_in(second)
    assert is_logged_in(other)


def test_group_admin_ends_sessions_of_a_user_but_not_of_another_group(fx, second_group):
    user_client = real_login(fx, "user.a@northwind.example")
    from tests.conftest import logged_in_client

    admin = logged_in_client(fx.users["admin"])
    url = reverse("tenancy:user_end_sessions", args=[fx.groups["northwind"].id, fx.users["user_a"].id])
    assert admin.post(url).status_code == 302
    assert not is_logged_in(user_client)
    group2, admin2 = second_group
    other = logged_in_client(admin2)
    assert other.post(reverse("tenancy:user_end_sessions", args=[group2.id, fx.users["user_a"].id])).status_code == 404


def test_blocked_customer_cannot_log_in_and_open_sessions_end(fx):
    from tenancy.models import Tenant

    client = real_login(fx, "admin@northwind.example")
    Tenant.objects.filter(pk=fx.users["admin"].tenant_id).update(is_active=False)
    assert not is_logged_in(client)
    response = Client().post(reverse("accounts:login"), {"email": "admin@northwind.example", "password": fx.password})
    assert response.status_code == 200  # form shown again with an error, no login
