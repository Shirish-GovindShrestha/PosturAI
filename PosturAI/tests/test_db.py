"""import pytest
from core.models import Exercise
from django.db import IntegrityError
from core.models import User
from core.models import *

# Basic test to ensure that the Exercise model enforces required fields
@pytest.mark.django_db
def test_required_fields():
    with pytest.raises((IntegrityError, ValueError)):
        Exercise.objects.create(
            name=None
        )
        

# Test to ensure that the email field in User model is unique
@pytest.mark.django_db
def test_email_unique_constraint():
    # Create first user (should succeed)
    User.objects.create_user(
        email="test@example.com",
        password="test123",
        name="User One",
        user_type="patient"
    )

    # Try to create second user with SAME email (should fail)
    with pytest.raises(IntegrityError):
        User.objects.create_user(
            email="test@example.com",
            password="test456",
            name="User Two",
            user_type="patient"
        )


# Test to verify that we can create a CustomRoutine and link it to an Exercise through the CustomRoutineExercise junction table
@pytest.mark.django_db
def test_routine_exercise_relationship():

    # 1. Create user (patient)
    user = User.objects.create_user(
        email="patient@test.com",
        password="test123",
        name="Patient One",
        user_type="patient"
    )

    patient = Patient.objects.create(patient_id=user)

    # 2. Create custom routine
    routine = CustomRoutine.objects.create(
        patient=patient,
        name="Morning Routine",
        description="Basic rehab exercises"
    )

    # 3. Create exercise
    exercise = Exercise.objects.create(
        name="Knee Bend",
        description="Knee mobility exercise",
        motion_rules={"reps": 10}
    )

    # 4. Link exercise to routine (junction table)
    routine_exercise = CustomRoutineExercise.objects.create(
        routine=routine,
        exercise=exercise,
        sort_order=1,
        assigned_reps=15
    )

    # 5. Assertions (verification)
    assert CustomRoutineExercise.objects.filter(
        routine=routine,
        exercise=exercise
    ).exists()

    assert routine_exercise.assigned_reps == 15



from datetime import datetime, timedelta

# Test to verify that posture records (exercise submissions) are stored correctly in the database
@pytest.mark.django_db
def test_submission_data_storage():

    # 1. Create user (patient)
    user = User.objects.create_user(
        email="submit@test.com",
        password="test123",
        name="Submit User",
        user_type="patient"
    )

    patient = Patient.objects.create(patient_id=user)

    # 2. Create task
    task = AssignedTask.objects.create(
        patient_id=patient,
        status="in_progress"
    )

    # 3. Create exercise
    exercise = Exercise.objects.create(
        name="Squat",
        description="Basic squat",
        motion_rules={"reps": 10}
    )

    # 4. Link task + exercise
    TaskExercise.objects.create(
        task_id=task,
        exercise_id=exercise,
        assigned_reps=10,
        reps_completed=8
    )

    # 5. Create "submission" (PostureRecord acts as submission log)
    start_time = datetime.now()
    end_time = start_time + timedelta(seconds=60)

    record = PostureRecord.objects.create(
        task_id=task,
        session_start_time=start_time,
        session_end_time=end_time,
        repetitions_detected=8,
        ai_feedback="Good form"
    )

    # 6. Assertions (verify data storage)
    assert record.task_id == task
    assert record.repetitions_detected == 8
    assert record.duration_seconds == 60
    assert record.ai_feedback == "Good form"
    assert PostureRecord.objects.filter(task_id=task).exists()"""