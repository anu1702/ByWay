from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("trips", "0008_tripscore_pattern_note"),
    ]

    operations = [
        migrations.AddField(
            model_name="safetysession",
            name="safe_trip",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="safetysession",
            name="recording",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="safetysession",
            name="unsafe_active",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="safetysession",
            name="recording_started_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.CreateModel(
            name="TripAudio",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("stored_name", models.CharField(max_length=160)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "session",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="recordings",
                        to="trips.safetysession",
                    ),
                ),
            ],
        ),
    ]
