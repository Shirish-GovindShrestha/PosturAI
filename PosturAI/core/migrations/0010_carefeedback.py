import uuid

from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0009_exercise_motion_rules_and_classifier_config"),
    ]

    operations = [
        migrations.CreateModel(
            name="CareFeedback",
            fields=[
                ("feedback_id", models.CharField(default=uuid.uuid4, editable=False, max_length=255, primary_key=True, serialize=False)),
                ("author_type", models.CharField(choices=[("patient", "Patient"), ("therapist", "Therapist")], max_length=20)),
                ("message", models.TextField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("patient", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="care_feedback_entries", to="core.patient")),
                ("therapist", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="care_feedback_entries", to="core.therapist")),
            ],
            options={
                "db_table": "care_feedback",
                "ordering": ["-created_at"],
            },
        ),
    ]
