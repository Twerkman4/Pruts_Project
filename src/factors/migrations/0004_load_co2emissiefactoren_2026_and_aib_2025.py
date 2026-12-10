"""Loads the factor extracts from reference/factors/ and releases them (step 05)."""

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

from django.db import migrations
from django.utils import timezone

REFERENCE = Path(__file__).resolve().parents[3] / "reference" / "factors"
EXTRACTS = ["co2emissiefactoren-2026.extract.json", "aib-residual-mix-2025.extract.json"]


def load(apps, schema_editor):
    Library = apps.get_model("factors", "FactorLibraryVersion")
    Factor = apps.get_model("factors", "EmissionFactor")
    for name in EXTRACTS:
        data = json.loads((REFERENCE / name).read_text(encoding="utf-8"))
        if Library.objects.filter(name=data["name"], version=data["version"]).exists():
            continue
        library = Library.objects.create(
            name=data["name"],
            version=data["version"],
            source=data["source"],
            source_url=data["source_url"],
            file_name=data["file"],
            published_on=date.fromisoformat(data["published_on"]),
            file_sha256=data["file_sha256"],
            status="draft",
        )
        for f in data["factors"]:
            Factor.objects.create(
                library_version=library,
                code=f["code"],
                name=f["name"],
                location=f["location"],
                year=data["year"],
                unit=f["unit"],
                value=Decimal(f["value"]),
                gwp_set=f.get("gwp_set", ""),
                basis=f.get("basis", ""),
                energy_mj_per_unit=Decimal(f["mj_per_unit"]) if "mj_per_unit" in f else None,
                biogenic_per_unit=Decimal(f["biogenic"]) if "biogenic" in f else None,
                source_value=f.get("source_value", ""),
            )
        library.status = "released"
        library.released_at = timezone.now()
        library.save()


class Migration(migrations.Migration):
    dependencies = [("factors", "0003_factor_details")]
    operations = [migrations.RunPython(load, migrations.RunPython.noop)]
