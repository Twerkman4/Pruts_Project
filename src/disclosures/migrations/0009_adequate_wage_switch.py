from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("disclosures", "0008_non_employees_material")]

    operations = [
        migrations.AddField(
            model_name="disclosuresection",
            name="all_paid_adequate_wage",
            field=models.BooleanField(blank=True, null=True),
        ),
    ]
