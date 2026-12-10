from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("datarequests", "0003_load_question_catalogue_v1")]

    operations = [
        migrations.AlterField(model_name="answer", name="unit", field=models.CharField(blank=True, max_length=20)),
        migrations.AlterField(model_name="question", name="unit", field=models.CharField(blank=True, max_length=20)),
    ]
