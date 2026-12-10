"""Loads the question catalogue v3 from reference/ and releases it. v3 has the same questions as v2, with keys that follow
the simplified ESRS (E1_1 to E1_9; owner decision, 10 December 2026).

Every data request then moves to v3: each requested question points to the v3 question with the same previous_key.
Answers, their values and their history stay as they are; only the link to the catalogue question changes. Old
catalogues stay released and read-only."""

import hashlib
import json
from pathlib import Path

from django.db import migrations
from django.utils import timezone

FILE = Path(__file__).resolve().parents[3] / "reference" / "question-catalogue-v3.json"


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
            sub_topic_codes=q.get("sub_topics", []), esrs_references=q.get("esrs", []), kinds=q.get("kinds", []),
        )
    catalogue.status = "released"
    catalogue.released_at = timezone.now()
    catalogue.save()
    move_requests(apps, catalogue, data)


def move_requests(apps, catalogue, data):
    """Point every data request and its requested questions to the catalogue, by previous_key."""
    DataRequest = apps.get_model("datarequests", "DataRequest")
    RequestedQuestion = apps.get_model("datarequests", "RequestedQuestion")
    keys = {q["previous_key"]: q["key"] for q in data["questions"]}
    by_previous = {old: catalogue.questions.get(key=new) for old, new in keys.items()}
    for request in DataRequest.objects.exclude(catalogue=catalogue):
        for rq in RequestedQuestion.objects.filter(request=request).select_related("question"):
            new = by_previous.get(rq.question.key)
            if new is None:
                raise RuntimeError(f"Question {rq.question.key} has no successor in catalogue {data['version']}")
            rq.question = new
            rq.save(update_fields=["question"])
        request.catalogue = catalogue
        request.save(update_fields=["catalogue"])


class Migration(migrations.Migration):
    dependencies = [("datarequests", "0006_scopes")]
    operations = [migrations.RunPython(load, migrations.RunPython.noop)]
