"""Loads ESRS 1 Appendix A (Delegated Regulation (EU) 2026/1563) from reference/ so every database has it."""

import hashlib
import json
from pathlib import Path

from django.db import migrations
from django.utils import timezone

FILE = Path(__file__).resolve().parents[3] / "reference" / "esrs1-appendix-a-2026-1563.json"


def load(apps, schema_editor):
    TopicCatalogue = apps.get_model("materiality", "TopicCatalogue")
    Topic = apps.get_model("materiality", "Topic")
    SubTopic = apps.get_model("materiality", "SubTopic")
    raw = FILE.read_bytes()
    data = json.loads(raw.decode("utf-8"))
    if TopicCatalogue.objects.filter(esrs_version=data["esrs_version"]).exists():
        return
    catalogue = TopicCatalogue.objects.create(
        name=data["name"],
        esrs_version=data["esrs_version"],
        source=data["source"],
        source_url=data.get("source_url", ""),
        file_sha256=hashlib.sha256(raw).hexdigest(),
        status="draft",
    )
    for t_order, t in enumerate(data["topics"], start=1):
        topic = Topic.objects.create(
            catalogue=catalogue, code=t["code"], name=t["name"], source_label=t["source_label"], note=t.get("note", ""), order=t_order
        )
        for s_order, s in enumerate(t["sub_topics"], start=1):
            SubTopic.objects.create(topic=topic, code=s["code"], name=s["name"], note=s.get("note", ""), order=s_order)
    catalogue.status = "released"
    catalogue.released_at = timezone.now()
    catalogue.save()


class Migration(migrations.Migration):
    dependencies = [("materiality", "0002_catalogue_read_only")]
    operations = [migrations.RunPython(load, migrations.RunPython.noop)]
