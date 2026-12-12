"""Loads the question catalogue v10 from reference/ and releases it: v9 plus the pollution questions E2_1 (amount per
site of each material pollutant; kinds from the group's list) and E2_2 (primary microplastics) of ESRS E2-4 (step 30a).
Keys of v9 do not change; requests move to v10 through the normal update."""

import hashlib
import json
from pathlib import Path

from django.db import migrations
from django.utils import timezone

from datarequests.kinds import expand

FILE = Path(__file__).resolve().parents[3] / "reference" / "question-catalogue-v10.json"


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
    dependencies = [("datarequests", "0014_load_question_catalogue_v9")]
    operations = [migrations.RunPython(load, migrations.RunPython.noop)]
