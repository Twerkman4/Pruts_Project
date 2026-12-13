from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0003_user_number_format"),
    ]

    operations = [
        migrations.AddField(
            model_name="user",
            name="tour_done_at",
            field=models.DateTimeField(
                blank=True,
                help_text="When the user finished or skipped the tour for new users (SPEC 8)",
                null=True,
            ),
        ),
    ]
