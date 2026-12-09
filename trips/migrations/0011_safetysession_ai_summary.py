from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("trips", "0010_tripscore_explanation"),
    ]

    operations = [
        migrations.AddField(
            model_name="safetysession",
            name="ai_summary",
            field=models.TextField(blank=True, default=""),
        ),
    ]
