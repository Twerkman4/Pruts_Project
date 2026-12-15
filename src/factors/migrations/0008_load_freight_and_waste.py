"""Loads the freight (tonne-km) and waste treatment (tonne) factors of CO2emissiefactoren.nl 2026 and releases them (step 74).

For scope 3 category 9 (downstream transport) and 12 (end-of-life treatment of sold products), SPEC 6.7.
"""

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

from django.db import migrations
from django.utils import timezone

REFERENCE = Path(__file__).resolve().parents[3] / "reference" / "factors"


def load(apps, schema_editor):
    Library = apps.get_model("factors", "FactorLibraryVersion")
    Factor = apps.get_model("factors", "EmissionFactor")
    data = json.loads((REFERENCE / "co2emissiefactoren-2026-downstream.extract.json").read_text(encoding="utf-8"))
    if Library.objects.filter(name=data["name"], version=data["version"]).exists():
        return
    library = Library.objects.create(
        name=data["name"], version=data["version"], source=data["source"], source_url=data["source_url"],
        file_name=data["file"], published_on=date.fromisoformat(data["published_on"]),
        file_sha256=data["file_sha256"], status="draft",
    )
    Factor.objects.bulk_create(
        Factor(
            library_version=library, code=f["code"], name=f["name"], location=f["location"], year=data["year"],
            unit=f["unit"], value=Decimal(f["value"]), gwp_set=f["gwp_set"], basis=f["basis"],
        )
        for f in data["factors"]
    )
    library.status = "released"
    library.released_at = timezone.now()
    library.save()


class Migration(migrations.Migration):
    dependencies = [("factors", "0007_load_cornerstone_and_wtt")]
    operations = [migrations.RunPython(load, migrations.RunPython.noop)]
