"""Step 32: one submission per entity, period and theme. Existing submissions were for all questions at once, so a
submitted entity gets a submitted record for every theme of its period's data request. Nothing is lost."""

from django.db import migrations, models

PROFILE = "ESRS2"


def _topic(question):
    refs = question.esrs_references or []
    if not refs:
        return PROFILE
    first = refs[0].replace(" ", "")
    return PROFILE if first.startswith("ESRS2") else first.split("-")[0]


def copy_to_themes(apps, schema_editor):
    EntitySubmission = apps.get_model("submissions", "EntitySubmission")
    DataRequest = apps.get_model("datarequests", "DataRequest")
    for submission in EntitySubmission.objects.all():
        request = DataRequest.objects.filter(period_id=submission.period_id).first()
        if request is None:
            continue
        themes = {_topic(rq.question) for rq in request.requested_questions.select_related("question")} - {PROFILE, "E1"}
        for theme in sorted(themes):
            EntitySubmission.objects.get_or_create(
                entity_id=submission.entity_id, period_id=submission.period_id, theme=theme,
                defaults={"status": submission.status, "submitted_by_id": submission.submitted_by_id,
                          "submitted_at": submission.submitted_at, "reopened_by_id": submission.reopened_by_id,
                          "reopened_at": submission.reopened_at, "reopen_reason": submission.reopen_reason},
            )


class Migration(migrations.Migration):
    dependencies = [
        ("submissions", "0002_delete_entitynote"),
        ("datarequests", "0016_load_question_catalogue_v11"),
    ]

    operations = [
        migrations.AddField(model_name="entitysubmission", name="theme", field=models.CharField(default="E1", max_length=10),
                            preserve_default=False),
        migrations.RemoveConstraint(model_name="entitysubmission", name="one_submission_per_entity_period"),
        migrations.AddConstraint(
            model_name="entitysubmission",
            constraint=models.UniqueConstraint(fields=("entity", "period", "theme"), name="one_submission_per_entity_period_theme"),
        ),
        migrations.RunPython(copy_to_themes, migrations.RunPython.noop),
    ]
