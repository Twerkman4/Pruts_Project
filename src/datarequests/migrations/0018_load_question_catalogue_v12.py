"""Loads the question catalogue v12 from reference/ and releases it: v11 plus E1_10 cooling bought, E1_11 electricity made
on site from non-renewable sources and E1_12 country of the guarantees of origin (step 57). Keys of v11 do not change;
requests move to v12 through the normal update, and answers stay."""

import hashlib
import json
from pathlib import Path

from django.db import migrations
from django.utils import timezone

from datarequests.kinds import expand

FILE = Path(__file__).resolve().parents[3] / "reference" / "question-catalogue-v12.json"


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
    dependencies = [("datarequests", "0017_question_responsible")]
    operations = [migrations.RunPython(load, migrations.RunPython.noop)]
