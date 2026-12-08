from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("trips", "0009_safetysession_safe_trip_and_recording"),
    ]

    operations = [
        migrations.AddField(
            model_name="tripscore",
            name="explanation",
            field=models.CharField(blank=True, default="", max_length=280),
        ),
    ]
