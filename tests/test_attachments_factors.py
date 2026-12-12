import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import DatabaseError, transaction

from access.policy import AccessDenied
from attachments.services import delete_attachment, store_attachment, verify_attachment
from factors.models import EmissionFactor, FactorLibraryVersion
from factors.services import release_library
from submissions.services import submit_entity


@pytest.fixture(autouse=True)
def media(tmp_path, settings):
    settings.STORAGES = {**settings.STORAGES, "default": {"BACKEND": "django.core.files.storage.FileSystemStorage", "OPTIONS": {"location": str(tmp_path)}}}


def invoice():
    return SimpleUploadedFile("gas-invoice-2026.pdf", b"%PDF-1.4 fictional invoice", content_type="application/pdf")


def test_store_attachment_keeps_hash(fx):
    attachment = store_attachment(fx.users["user_a"], fx.entities["A"], invoice())
    assert len(attachment.sha256) == 64
    assert attachment.tenant == fx.tenants["main"]
    assert verify_attachment(attachment)


def test_other_entity_cannot_upload(fx):
    with pytest.raises(AccessDenied):
        store_attachment(fx.users["user_b"], fx.entities["A"], invoice())


def test_attachment_cannot_be_deleted_after_submit(fx):
    attachment = store_attachment(fx.users["user_a"], fx.entities["A"], invoice())
    submit_entity(fx.users["manager_a"], fx.entities["A"], "E1")
    with pytest.raises(AccessDenied):
        delete_attachment(fx.users["manager_a"], attachment)
    with pytest.raises(AccessDenied):
        store_attachment(fx.users["user_a"], fx.entities["A"], invoice())


def test_attachment_can_be_deleted_before_submit(fx):
    attachment = store_attachment(fx.users["user_a"], fx.entities["A"], invoice())
    delete_attachment(fx.users["user_a"], attachment)


@pytest.fixture
def library(db):
    lib = FactorLibraryVersion.objects.create(name="Test EEIO", source="Fictional test library", version="v1")
    EmissionFactor.objects.create(
        library_version=lib, code="331110", name="Iron and steel", location="NLD", year=2026,
        unit="kg CO2e/USD", value="1.234500000000", price_basis="purchaser", gwp_set="IPCC AR6",
    )
    return lib


def test_released_library_is_read_only(library):
    release_library(library)
    factor = library.factors.get()
    factor.value = "9.9"
    with pytest.raises(DatabaseError), transaction.atomic():
        factor.save()
    with pytest.raises(DatabaseError), transaction.atomic():
        EmissionFactor.objects.create(library_version=library, code="X", name="X", unit="kg", value="1")
    with pytest.raises(DatabaseError), transaction.atomic():
        library.factors.all().delete()
    library.refresh_from_db()
    library.version = "v2"
    with pytest.raises(DatabaseError), transaction.atomic():
        library.save()


def test_released_library_refused_in_validation(library):
    release_library(library)
    with pytest.raises(ValidationError):
        EmissionFactor(library_version=library, code="Y", name="Y", unit="kg", value="1").full_clean()


def test_factor_values_are_exact_decimals(library):
    from decimal import Decimal

    assert library.factors.get().value == Decimal("1.2345")
