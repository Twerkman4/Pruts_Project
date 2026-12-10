"""Loads Cornerstone EEIO v1-2026 (purchaser price, 2026) and the well-to-tank factors, and releases them (step 06)."""

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

from django.db import migrations
from django.utils import timezone

REFERENCE = Path(__file__).resolve().parents[3] / "reference" / "factors"


def _library(Library, data):
    return Library.objects.create(
        name=data["name"],
        version=data["version"],
        source=data["source"],
        source_url=data["source_url"],
        file_name=data["file"],
        published_on=date.fromisoformat(data["published_on"]),
        file_sha256=data["file_sha256"],
        status="draft",
    )


def _release(library):
    library.status = "released"
    library.released_at = timezone.now()
    library.save()


def load(apps, schema_editor):
    Library = apps.get_model("factors", "FactorLibraryVersion")
    Factor = apps.get_model("factors", "EmissionFactor")
    Sector = apps.get_model("factors", "EeioSector")
    Location = apps.get_model("factors", "EeioLocation")
    Rate = apps.get_model("factors", "ExchangeRate")

    data = json.loads((REFERENCE / "co2emissiefactoren-2026-wtt.extract.json").read_text(encoding="utf-8"))
    if not Library.objects.filter(name=data["name"], version=data["version"]).exists():
        library = _library(Library, data)
        for f in data["factors"]:
            Factor.objects.create(
                library_version=library, code=f["code"], name=f["name"], location=f["location"], year=data["year"],
                unit=f["unit"], value=Decimal(f["value"]), gwp_set=f.get("gwp_set", ""), basis=f.get("basis", ""),
            )
        _release(library)

    data = json.loads((REFERENCE / "cornerstone-eeio-v1-2026.extract.json").read_text(encoding="utf-8"))
    if Library.objects.filter(name=data["name"], version=data["version"]).exists():
        return
    library = _library(Library, data)
    factors = data["factors_kg_co2e_per_usd"]
    with_factors = {code for per_location in factors.values() for code in per_location}
    names = {code: name for code, name, _ in data["sectors"]}
    Sector.objects.bulk_create(
        Sector(library_version=library, code=code, name=name, description=description or "",
               has_factors=code in with_factors, is_blocked=code in data["blocked_sectors"])
        for code, name, description in data["sectors"]
    )
    Location.objects.bulk_create(
        Location(library_version=library, code=code, name=name, has_country_factors=has) for code, name, has in data["locations"]
    )
    Rate.objects.bulk_create(
        Rate(library_version=library, currency=currency, year=data["year"], units_per_usd=Decimal(value))
        for currency, value in data["exchange_rates_per_usd"].items()
    )
    Factor.objects.bulk_create(
        (
            Factor(
                library_version=library, code=f"eeio.{code}", name=names[code][:300], location=location, year=data["year"],
                unit="USD", value=Decimal(value), price_basis=data["price_basis"], gwp_set=data["gwp_set"], basis="cradle-to-gate",
            )
            for location, per_location in factors.items()
            for code, value in per_location.items()
        ),
        batch_size=5000,
    )
    _release(library)


class Migration(migrations.Migration):
    dependencies = [("factors", "0006_eeio_reference_is_read_only")]
    operations = [migrations.RunPython(load, migrations.RunPython.noop)]
