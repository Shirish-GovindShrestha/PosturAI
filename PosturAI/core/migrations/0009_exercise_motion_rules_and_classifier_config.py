import json

from django.db import migrations, models


JUMPING_JACK_RULES = {
    "metrics": {
        "arm_open": {"type": "avg_angle", "angles": [[23, 11, 13], [24, 12, 14]]},
        "ankle_spread": {"type": "distance", "points": [27, 28], "axis": "x", "absolute": True},
    },
    "feedback": {
        "bad_rep_threshold": 0.4,
        "classifier_grace_ms": 3000,
    },
    "rep_counter": {
        "metric": "arm_open",
        "rest_phase": "down",
        "active_phase": "up",
        "enter_active": {
            "operator": "gt",
            "threshold": 130,
        },
        "return_rest": {
            "operator": "lt",
            "threshold": 70,
        },
        "cooldown_ms": 800,
    },
    "form_checks": [
        {
            "type": "visibility_min",
            "landmarks": [25, 26, 27, 28],
            "min_visibility": 0.5,
            "message": "Please step back so your whole body is visible",
            "max_score": 0.0,
            "stop_on_fail": True,
        },
        {
            "type": "metric_between",
            "metric": "arm_open",
            "min": 40,
            "max": 90,
            "when_phases": ["idle", "down"],
            "message": "Raise your arms higher",
            "max_score": 0.3,
        },
        {
            "type": "metric_below",
            "metric": "ankle_spread",
            "threshold": 0.08,
            "if": [{"metric": "arm_open", "operator": "gt", "threshold": 120}],
            "message": "Move your feet apart when arms go up",
            "max_score": 0.3,
        },
        {
            "type": "metric_above",
            "metric": "ankle_spread",
            "threshold": 0.18,
            "if": [{"metric": "arm_open", "operator": "lt", "threshold": 60}],
            "message": "Bring your feet back together",
            "max_score": 0.5,
        },
    ],
}

PUSH_UP_RULES = {
    "metrics": {
        "elbow_bend": {"type": "avg_angle", "angles": [[11, 13, 15], [12, 14, 16]]},
        "hip_line": {"type": "avg_angle", "angles": [[11, 23, 27], [12, 24, 28]]},
    },
    "feedback": {
        "bad_rep_threshold": 0.4,
        "classifier_grace_ms": 3000,
    },
    "rep_counter": {
        "metric": "elbow_bend",
        "rest_phase": "up",
        "active_phase": "down",
        "enter_active": {
            "operator": "lt",
            "threshold": 100,
        },
        "return_rest": {
            "operator": "gt",
            "threshold": 155,
        },
        "cooldown_ms": 800,
    },
    "form_checks": [
        {
            "type": "metric_between",
            "metric": "elbow_bend",
            "min": 120,
            "max": 155,
            "when_phases": ["idle", "up"],
            "message": "Go lower. Bend your elbows more",
            "max_score": 0.3,
        },
        {
            "type": "metric_below",
            "metric": "hip_line",
            "threshold": 150,
            "message": "Keep your body straight. Do not sag",
            "max_score": 0.2,
        },
    ],
}

SQUAT_RULES = {
    "metrics": {
        "knee_bend": {"type": "avg_angle", "angles": [[23, 25, 27], [24, 26, 28]]},
        "hip_bend": {"type": "avg_angle", "angles": [[11, 23, 25], [12, 24, 26]]},
        "left_knee_over_toe": {"type": "distance", "points": [25, 27], "axis": "x", "absolute": True},
        "right_knee_over_toe": {"type": "distance", "points": [26, 28], "axis": "x", "absolute": True},
    },
    "feedback": {
        "bad_rep_threshold": 0.4,
        "classifier_grace_ms": 3000,
    },
    "rep_counter": {
        "metric": "knee_bend",
        "rest_phase": "up",
        "active_phase": "down",
        "enter_active": {
            "operator": "lt",
            "threshold": 100,
            "require_classifier_match": True,
            "gates": [
                {"metric": "hip_bend", "operator": "lt", "threshold": 130}
            ],
        },
        "return_rest": {
            "operator": "gt",
            "threshold": 155,
        },
        "cooldown_ms": 800,
    },
    "form_checks": [
        {
            "type": "visibility_min",
            "landmarks": [25, 26, 27, 28],
            "min_visibility": 0.5,
            "message": "Please step back so your whole body is visible",
            "max_score": 0.0,
            "stop_on_fail": True,
        },
        {
            "type": "metric_between",
            "metric": "knee_bend",
            "min": 140,
            "max": 165,
            "when_phases": ["down"],
            "message": "Try to squat a bit deeper",
            "max_score": 0.3,
        },
        {
            "type": "metric_above",
            "metric": "left_knee_over_toe",
            "threshold": 0.12,
            "if": [{"metric": "knee_bend", "operator": "lt", "threshold": 110}],
            "message": "Keep knees over your toes",
            "max_score": 0.3,
        },
        {
            "type": "metric_above",
            "metric": "right_knee_over_toe",
            "threshold": 0.12,
            "if": [{"metric": "knee_bend", "operator": "lt", "threshold": 110}],
            "message": "Keep knees over your toes",
            "max_score": 0.3,
        },
    ],
}


DEFAULT_CLASSIFIER_CLASSES = ["idle", "Jumping Jack", "Push Up", "Squat"]


def seed_motion_rules_and_classes(apps, schema_editor):
    Exercise = apps.get_model("core", "Exercise")
    SystemConfig = apps.get_model("core", "SystemConfig")

    profile_by_name = {
        "jumping jack": JUMPING_JACK_RULES,
        "push up": PUSH_UP_RULES,
        "squat": SQUAT_RULES,
    }

    for exercise in Exercise.objects.all():
        profile = profile_by_name.get((exercise.name or "").strip().lower())
        if profile and not exercise.motion_rules:
            exercise.motion_rules = profile
            exercise.save(update_fields=["motion_rules"])

    SystemConfig.objects.get_or_create(
        key="classifier_classes",
        defaults={"value": json.dumps(DEFAULT_CLASSIFIER_CLASSES)},
    )


def noop_reverse(apps, schema_editor):
    return


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0008_exercise_required_pose_landmarks_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="exercise",
            name="motion_rules",
            field=models.JSONField(blank=True, default=dict),
        ),
        migrations.RunPython(seed_motion_rules_and_classes, noop_reverse),
    ]
