"""Loads the question catalogue v1 from reference/ so every database has it, then releases it."""

import hashlib
import json
from pathlib import Path

from django.db import migrations
from django.utils import timezone

FILE = Path(__file__).resolve().parents[3] / "reference" / "question-catalogue-v1.json"


def load(apps, schema_editor):
    QuestionCatalogue = apps.get_model("datarequests", "QuestionCatalogue")
    Question = apps.get_model("datarequests", "Question")
    raw = FILE.read_bytes()
    data = json.loads(raw.decode("utf-8"))
    if QuestionCatalogue.objects.filter(version=data["version"]).exists():
        return
    catalogue = QuestionCatalogue.objects.create(
        name=data["name"],
        version=data["version"],
        esrs_version=data["esrs_version"],
        file_sha256=hashlib.sha256(raw).hexdigest(),
        status="draft",
    )
    for order, q in enumerate(data["questions"], start=1):
        Question.objects.create(
            catalogue=catalogue,
            key=q["key"],
            order=order,
            level=q["level"],
            answer_type=q["answer_type"],
            unit=q.get("unit", ""),
            text_required=q.get("text_required", False),
            evidence_required=q["evidence_required"],
            always_required=q["always_required"],
            sub_topic_codes=q.get("sub_topics", []),
            esrs_references=q.get("esrs", []),
            kinds=q.get("kinds", []),
        )
    catalogue.status = "released"
    catalogue.released_at = timezone.now()
    catalogue.save()


class Migration(migrations.Migration):
    dependencies = [("datarequests", "0002_catalogue_read_only"), ("materiality", "0003_load_esrs_2026_1563_catalogue")]
    operations = [migrations.RunPython(load, migrations.RunPython.noop)]
