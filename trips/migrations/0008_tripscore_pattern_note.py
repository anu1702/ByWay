from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("trips", "0007_safetysession_route_steps"),
    ]

    operations = [
        migrations.AddField(
            model_name="tripscore",
            name="pattern_note",
            field=models.CharField(blank=True, default="", max_length=160),
        ),
    ]
