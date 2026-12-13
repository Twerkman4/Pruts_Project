"""Temporary password, forced password change, two-step login with authenticator app and recovery codes."""

import re

from django.test import Client
from django.urls import reverse
from django_otp.plugins.otp_totp.models import TOTPDevice

from accounts import services as account_services
from tests.conftest import totp_token


def test_passwords_are_stored_as_argon2_hashes(fx):
    user = fx.users["admin"]
    assert user.password.startswith("argon2")
    assert fx.password not in user.password


def test_not_logged_in_redirects_to_login(fx):
    response = Client().get(reverse("core:home"))
    assert response.status_code == 302 and reverse("accounts:login") in response.url


def test_wrong_password_is_refused(fx):
    response = Client().post(reverse("accounts:login"), {"email": "admin@northwind.example", "password": "nope"})
    assert response.status_code == 200
    assert "_auth_user_id" not in Client().session


def test_password_alone_is_not_enough(fx):
    client = Client()
    client.post(reverse("accounts:login"), {"email": "admin@northwind.example", "password": fx.password})
    response = client.get(reverse("core:home"))
    assert response.status_code == 302 and response.url == reverse("accounts:two_factor_verify")
    entity_page = client.get(reverse("submissions:entity_detail", args=[fx.entities["A"].id]))
    assert entity_page.status_code == 302


def test_wrong_code_is_refused(fx):
    client = Client()
    client.post(reverse("accounts:login"), {"email": "admin@northwind.example", "password": fx.password})
    client.post(reverse("accounts:two_factor_verify"), {"code": "000000"})
    assert client.get(reverse("core:home")).status_code == 302


def test_right_code_works(fx):
    client = Client()
    client.post(reverse("accounts:login"), {"email": "admin@northwind.example", "password": fx.password})
    device = fx.users["admin"].totpdevice_set.get()
    client.post(reverse("accounts:two_factor_verify"), {"code": totp_token(device)})
    assert client.get(reverse("core:home")).status_code == 200


def test_repeated_wrong_codes_are_throttled(fx):
    """After a wrong code, even the right code is refused for a short time (protection against guessing)."""
    client = Client()
    client.post(reverse("accounts:login"), {"email": "admin@northwind.example", "password": fx.password})
    client.post(reverse("accounts:two_factor_verify"), {"code": "000000"})
    device = fx.users["admin"].totpdevice_set.get()
    client.post(reverse("accounts:two_factor_verify"), {"code": totp_token(device)})
    assert client.get(reverse("core:home")).status_code == 302


def test_new_user_full_first_login(fx):
    admin, group = fx.users["admin"], fx.groups["northwind"]
    user, temporary = account_services.create_user(admin, group, "first.login@northwind.example", "First Login")
    account_services.assign_role(admin, user, "entity_user", group, entity=fx.entities["A"])
    assert user.must_change_password

    client = Client()
    client.post(reverse("accounts:login"), {"email": user.email, "password": temporary})
    # 1. Must change the temporary password first.
    assert client.get(reverse("core:home")).url == reverse("accounts:password_change")
    weak = client.post(reverse("accounts:password_change"), {"current_password": temporary, "new_password": "short", "repeat_password": "short"})
    assert weak.status_code == 200
    new_password = "A-much-better-passphrase-77"
    client.post(
        reverse("accounts:password_change"),
        {"current_password": temporary, "new_password": new_password, "repeat_password": new_password},
    )
    user.refresh_from_db()
    assert not user.must_change_password and user.check_password(new_password)
    # 2. Must set up two-step login.
    assert client.get(reverse("core:home")).url == reverse("accounts:two_factor_setup")
    setup = client.get(reverse("accounts:two_factor_setup"))
    assert "<svg" in setup.content.decode()
    device = TOTPDevice.objects.get(user=user, confirmed=False)
    response = client.post(reverse("accounts:two_factor_setup"), {"code": totp_token(device)})
    codes = re.findall(r'<code class="secret">([a-z0-9]+)</code>', response.content.decode())
    assert len(codes) == 10
    # 3. A new entity user first gets the tour (SPEC 8, step 49); after skipping it, the start page opens.
    assert client.get(reverse("core:home")).url == reverse("accounts:tour")
    client.post(reverse("accounts:tour_done"), {"outcome": "skipped"})
    assert client.get(reverse("core:home")).status_code == 200

    # A recovery code works once at the next login.
    client.post(reverse("accounts:logout"))
    client.post(reverse("accounts:login"), {"email": user.email, "password": new_password})
    client.post(reverse("accounts:two_factor_verify"), {"code": codes[0]})
    assert client.get(reverse("core:home")).status_code == 200
    client.post(reverse("accounts:logout"))
    client.post(reverse("accounts:login"), {"email": user.email, "password": new_password})
    client.post(reverse("accounts:two_factor_verify"), {"code": codes[0]})
    assert client.get(reverse("core:home")).status_code == 302


def test_reset_two_factor_forces_new_setup(fx):
    account_services.reset_two_factor(fx.users["admin"], fx.groups["northwind"], fx.users["user_a"])
    client = Client()
    client.post(reverse("accounts:login"), {"email": "user.a@northwind.example", "password": fx.password})
    assert client.get(reverse("core:home")).url == reverse("accounts:two_factor_setup")


def test_reset_password_gives_working_temporary_password(fx):
    temporary = account_services.reset_password(fx.users["admin"], fx.groups["northwind"], fx.users["user_a"])
    client = Client()
    client.post(reverse("accounts:login"), {"email": "user.a@northwind.example", "password": temporary})
    assert client.get(reverse("core:home")).url == reverse("accounts:password_change")
