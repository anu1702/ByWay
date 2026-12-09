from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("trips", "0011_safetysession_ai_summary"),
    ]

    operations = [
        migrations.AddField(
            model_name="checkin",
            name="response",
            field=models.CharField(blank=True, default="", max_length=20),
        ),
    ]
