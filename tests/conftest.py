import pytest
from django.test import Client
from django_otp import DEVICE_ID_SESSION_KEY
from django_otp.oath import TOTP

from core.fixtures import load


@pytest.fixture
def fx(db):
    return load()


def totp_token(device):
    return TOTP(device.bin_key, device.step, device.t0, device.digits, device.drift).token()


def logged_in_client(user):
    """A client that is logged in and has passed two-step login, as after the real flow."""
    client = Client()
    client.force_login(user)
    session = client.session
    session[DEVICE_ID_SESSION_KEY] = user.totpdevice_set.get(confirmed=True).persistent_id
    session.save()
    return client


@pytest.fixture
def client_for():
    return logged_in_client
