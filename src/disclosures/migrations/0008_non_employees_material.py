from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("disclosures", "0007_circular_principles_switch")]

    operations = [
        migrations.AddField(
            model_name="disclosuresection",
            name="non_employees_material",
            field=models.BooleanField(blank=True, null=True),
        ),
    ]
