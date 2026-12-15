"""Loads the question catalogue v14 from reference/ and releases it (step 64): v13 plus a required source and version
with the supplier factor E1_9, and E1_13, the part of E1_6 sold or fed into the grid. Keys of v13 do not change."""

import hashlib
import json
from pathlib import Path

from django.db import migrations
from django.utils import timezone

from datarequests.kinds import expand

FILE = Path(__file__).resolve().parents[3] / "reference" / "question-catalogue-v14.json"


def load(apps, schema_editor):
    QuestionCatalogue = apps.get_model("datarequests", "QuestionCatalogue")
    Question = apps.get_model("datarequests", "Question")
    raw = FILE.read_bytes()
    data = json.loads(raw.decode("utf-8"))
    if QuestionCatalogue.objects.filter(version=data["version"]).exists():
        return
    catalogue = QuestionCatalogue.objects.create(
        name=data["name"], version=data["version"], esrs_version=data["esrs_version"],
        file_sha256=hashlib.sha256(raw).hexdigest(), status="draft",
    )
    for order, q in enumerate(data["questions"], start=1):
        Question.objects.create(
            catalogue=catalogue, key=q["key"], order=order, level=q["level"], answer_type=q["answer_type"],
            unit=q.get("unit", ""), text_required=q.get("text_required", False),
            evidence_required=q["evidence_required"], always_required=q["always_required"],
            sub_topic_codes=q.get("sub_topics", []), esrs_references=q.get("esrs", []), kinds=expand(q),
        )
    catalogue.status = "released"
    catalogue.released_at = timezone.now()
    catalogue.save()


class Migration(migrations.Migration):
    dependencies = [("datarequests", "0019_load_question_catalogue_v13")]
    operations = [migrations.RunPython(load, migrations.RunPython.noop)]
