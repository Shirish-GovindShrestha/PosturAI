import pytest
import json
from django.urls import reverse

from core.models import AssignedTask, Exercise, Patient, Therapist, User


'''@pytest.mark.django_db
def test_int_1_login_api_endpoint_creates_session_token(client):
    """
    Test Case No.: INT-1
    Test Case Name: Login API Endpoint
    Objective: Verify login endpoint creates a valid authenticated session on success.
    """
    password = "SecurePass123!"
    user = User.objects.create_user(
        email="int1.user@example.com",
        password=password,
        name="INT1 User",
        user_type="patient",
    )

    response = client.post(
        reverse("login"),
        data={"username": user.email, "password": password},
    )

    assert response.status_code in (200, 302)

    session = client.session
    assert session.get("_auth_user_id") == str(user.pk)

    protected_response = client.get(reverse("profile"))
    assert protected_response.status_code == 200


@pytest.mark.django_db
def test_int_2_protected_route_access_rejects_unauthenticated_user(client):
    """
    Test Case No.: INT-2
    Test Case Name: Protected Route Access
    Objective: Verify protected endpoints deny unauthenticated users.
    """
    response = client.get(reverse("profile"))

    assert response.status_code in (401, 302)
    if response.status_code == 302:
        assert reverse("login") in response.url


@pytest.mark.django_db
def test_int_3_role_based_endpoint_access_blocks_patient_from_therapist_action(client):
    """
    Test Case No.: INT-3
    Test Case Name: Role-Based Endpoint Access
    Objective: Verify therapist-only endpoint denies patient users.
    """
    therapist_user = User.objects.create_user(
        email="int3.therapist@example.com",
        password="SecurePass123!",
        name="INT3 Therapist",
        user_type="therapist",
    )
    therapist = Therapist.objects.create(therapist_id=therapist_user)

    target_patient_user = User.objects.create_user(
        email="int3.targetpatient@example.com",
        password="SecurePass123!",
        name="INT3 Target Patient",
        user_type="patient",
    )
    target_patient = Patient.objects.create(patient_id=target_patient_user, therapist_id=therapist)

    unauthorized_patient_user = User.objects.create_user(
        email="int3.patient@example.com",
        password="SecurePass123!",
        name="INT3 Unauthorized Patient",
        user_type="patient",
    )

    exercise = Exercise.objects.create(name="INT3 Squat", difficulty_level="beginner", priority="medium")

    client.force_login(unauthorized_patient_user)
    response = client.post(
        reverse("assign_task", args=[target_patient.patient_id_id]),
        data={"exercises": [exercise.exercise_id], f"reps_{exercise.exercise_id}": "10"},
    )

    assert response.status_code in (302, 403)
    assert AssignedTask.objects.filter(patient_id=target_patient).count() == 0

''' 

@pytest.mark.django_db
def test_int_4_exercise_creation_rejects_incomplete_payload(client):
    """
    Test Case No.: INT-4
    Test Case Name: Exercise Creation API
    Objective: Verify exercise creation rejects incomplete payloads.
    """
    admin_user = User.objects.create_user(
        email="int4.admin@example.com",
        password="SecurePass123!",
        name="INT4 Admin",
        user_type="admin",
    )
    client.force_login(admin_user)

    response = client.post(
        reverse("admin_exercise_create"),
        # Missing required 'name' field in payload
        data={
            "description": "Missing required name field",
            "priority": "medium",
            "difficulty_level": "beginner",
        },
    )
    # Some implementations return 400; this app currently re-renders form with 200.
    assert response.status_code in (200, 400)
    assert Exercise.objects.filter(description="Missing required name field").count() == 0

    if response.status_code == 200 and hasattr(response, "context") and response.context is not None:
        form = response.context.get("form")
        assert form is not None
        assert "name" in form.errors


@pytest.mark.django_db
def test_int_5_routine_assignment_api_creates_task_records(client):
    """
    Test Case No.: INT-5
    Test Case Name: Routine Assignment API
    Objective: Verify assigning multiple exercises creates task records.
    """
    therapist_user = User.objects.create_user(
        email="int5.therapist@example.com",
        password="SecurePass123!",
        name="INT5 Therapist",
        user_type="therapist",
    )
    therapist = Therapist.objects.create(therapist_id=therapist_user)

    patient_user = User.objects.create_user(
        email="int5.patient@example.com",
        password="SecurePass123!",
        name="INT5 Patient",
        user_type="patient",
    )
    patient = Patient.objects.create(patient_id=patient_user, therapist_id=therapist)

    ex1 = Exercise.objects.create(name="INT5 Squat", difficulty_level="beginner", priority="medium")
    ex2 = Exercise.objects.create(name="INT5 Push Up", difficulty_level="beginner", priority="medium")

    client.force_login(therapist_user)
    response = client.post(
        reverse("assign_task", args=[patient.patient_id_id]),
        data={
            "exercises": [ex1.exercise_id, ex2.exercise_id],
            f"reps_{ex1.exercise_id}": "12",
            f"reps_{ex2.exercise_id}": "8",
            "notes": "INT-5 assignment",
        },
    )

    assert response.status_code in (200, 302)

    task = AssignedTask.objects.filter(patient_id=patient, notes="INT-5 assignment").first()
    assert task is not None
    assert task.status == "pending"

    task_exercises = list(task.task_exercises.order_by("exercise_id__name"))
    assert len(task_exercises) == 2

    assigned_by_exercise = {te.exercise_id_id: te.assigned_reps for te in task_exercises}
    assert assigned_by_exercise[ex1.exercise_id] == 12
    assert assigned_by_exercise[ex2.exercise_id] == 8


@pytest.mark.django_db
def test_int_6_exercise_submission_api_stores_submission_progress(client):
    """
    Test Case No.: INT-6
    Test Case Name: Exercise Submission API
    Objective: Verify submitted reps are stored and returned by the submission endpoint.
    """
    patient_user = User.objects.create_user(
        email="int6.patient@example.com",
        password="SecurePass123!",
        name="INT6 Patient",
        user_type="patient",
    )
    patient = Patient.objects.create(patient_id=patient_user)
    exercise = Exercise.objects.create(name="INT6 Lunge", difficulty_level="beginner", priority="medium")
    task = AssignedTask.objects.create(patient_id=patient, status="pending")
    task_exercise = task.task_exercises.create(exercise_id=exercise, assigned_reps=10, reps_completed=0)

    client.force_login(patient_user)
    response = client.post(
        reverse("update_task_exercise_reps", args=[task_exercise.id]),
        data=json.dumps({"reps_completed": 7}),
        content_type="application/json",
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload.get("ok") is True
    assert payload.get("reps_completed") == 7

    task_exercise.refresh_from_db()
    task.refresh_from_db()
    assert task_exercise.reps_completed == 7
    assert task.status == "in_progress"


@pytest.mark.django_db
def test_admin_can_verify_therapist_account(client):
    admin_user = User.objects.create_user(
        email="verify.admin@example.com",
        password="SecurePass123!",
        name="Verify Admin",
        user_type="admin",
    )
    therapist_user = User.objects.create_user(
        email="verify.therapist@example.com",
        password="SecurePass123!",
        name="Verify Therapist",
        user_type="therapist",
    )
    therapist_profile = Therapist.objects.create(
        therapist_id=therapist_user,
        verification_status="pending",
    )

    client.force_login(admin_user)
    response = client.post(
        reverse("admin_update_therapist_verification", args=[therapist_user.user_id]),
        data={"verification_status": "verified"},
    )

    assert response.status_code == 302
    therapist_profile.refresh_from_db()
    assert therapist_profile.verification_status == "verified"
