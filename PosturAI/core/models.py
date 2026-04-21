import os
import hashlib
from django.core.validators import FileExtensionValidator
from django.db import models
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
import uuid

class UserManager(BaseUserManager):
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError('Users must have an email address')
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        return self.create_user(email, password, **extra_fields)

class User(AbstractBaseUser, PermissionsMixin):
    """Base user model for both patients and therapists"""
    USER_TYPE_CHOICES = [
        ('patient', 'Patient'),
        ('therapist', 'Therapist'),
        ('admin', 'Admin'),
    ]
    
    GENDER_CHOICES = [
        ('male', 'Male'),
        ('female', 'Female'),
        ('other', 'Other'),
        ('prefer_not_to_say', 'Prefer not to say'),
    ]
    
    user_id = models.CharField(max_length=255, primary_key=True, default=uuid.uuid4, editable=False)
    user_type = models.CharField(max_length=20, choices=USER_TYPE_CHOICES)
    name = models.CharField(max_length=255)
    email = models.EmailField(unique=True)
    # password field is provided by AbstractBaseUser
    phone_number = models.CharField(max_length=20, blank=True, null=True)
    age = models.IntegerField(blank=True, null=True)
    gender = models.CharField(max_length=20, choices=GENDER_CHOICES, blank=True, null=True)
    height = models.FloatField(blank=True, null=True, help_text="Height in cm")
    weight = models.FloatField(blank=True, null=True, help_text="Weight in kg")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    
    objects = UserManager()

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['name', 'user_type']
    
    class Meta:
        db_table = 'user'
    
    def __str__(self):
        return f"{self.name} ({self.user_type})"


class Therapist(models.Model):
    """Therapist model inheriting from User"""
    VERIFICATION_STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('verified', 'Verified'),
        ('rejected', 'Rejected'),
    ]
    
    therapist_id = models.OneToOneField(
        User, 
        on_delete=models.CASCADE, 
        primary_key=True,
        related_name='therapist_profile'
    )
    specialization = models.CharField(max_length=255, blank=True, null=True)
    experience_years = models.IntegerField(blank=True, null=True)
    portfolio = models.TextField(blank=True, null=True)
    verification_status = models.CharField(
        max_length=20, 
        choices=VERIFICATION_STATUS_CHOICES,
        default='pending'
    )
    
    class Meta:
        db_table = 'therapist'
    
    def __str__(self):
        return f"Therapist: {self.therapist_id.name}"


class Patient(models.Model):
    """Patient model inheriting from User"""
    patient_id = models.OneToOneField(
        User, 
        on_delete=models.CASCADE, 
        primary_key=True,
        related_name='patient_profile'
    )
    medical_history = models.TextField(blank=True, null=True)
    therapist_id = models.ForeignKey(
        Therapist,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='patients'
    )
    
    class Meta:
        db_table = 'patient'
    
    def __str__(self):
        return f"Patient: {self.patient_id.name}"


class Exercise(models.Model):
    """Exercise catalog"""
    DIFFICULTY_CHOICES = [
        ('beginner', 'Beginner'),
        ('intermediate', 'Intermediate'),
        ('advanced', 'Advanced'),
    ]
    
    PRIORITY_CHOICES = [
        ('low', 'Low'),
        ('medium', 'Medium'),
        ('high', 'High'),
    ]
    
    exercise_id = models.CharField(max_length=255, primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    video_url = models.URLField(blank=True, null=True)
    image_url = models.URLField(blank=True, null=True)
    priority = models.CharField(max_length=20, choices=PRIORITY_CHOICES, default='medium')
    difficulty_level = models.CharField(max_length=20, choices=DIFFICULTY_CHOICES, default='beginner')
    target_muscle_groups = models.JSONField(default=list, blank=True)
    required_pose_landmarks = models.JSONField(default=list, blank=True)
    motion_rules = models.JSONField(default=dict, blank=True)
    
    class Meta:
        db_table = 'exercise'
    
    def __str__(self):
        return f"{self.name} ({self.difficulty_level})"


class AssignedTask(models.Model):
    """Tasks assigned to patients"""
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('in_progress', 'In Progress'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
    ]
    
    task_id = models.CharField(max_length=255, primary_key=True, default=uuid.uuid4, editable=False)
    patient_id = models.ForeignKey(
        Patient,
        on_delete=models.CASCADE,
        related_name='assigned_tasks'
    )
    assigned_date = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    notes = models.TextField(blank=True, null=True)
    
    class Meta:
        db_table = 'assigned_task'
        ordering = ['-assigned_date']
    
    def __str__(self):
        return f"Task {self.task_id} - {self.patient_id.patient_id.name} ({self.status})"


class TaskExercise(models.Model):
    """Many-to-many relationship between tasks and exercises"""
    task_id = models.ForeignKey(
        AssignedTask,
        on_delete=models.CASCADE,
        related_name='task_exercises'
    )
    exercise_id = models.ForeignKey(
        Exercise,
        on_delete=models.CASCADE,
        related_name='task_exercises'
    )
    assigned_reps = models.PositiveIntegerField(default=10, help_text="Number of reps assigned by the therapist")
    reps_completed = models.PositiveIntegerField(default=0, help_text="Reps the patient has completed")
    
    class Meta:
        db_table = 'task_exercise'
        unique_together = ('task_id', 'exercise_id')
    
    def __str__(self):
        return f"{self.task_id.task_id} - {self.exercise_id.name} ({self.reps_completed}/{self.assigned_reps})"


class CustomRoutine(models.Model):
    """Custom exercise routines created by patients"""
    routine_id = models.CharField(max_length=255, primary_key=True, default=uuid.uuid4, editable=False)
    patient = models.ForeignKey(
        Patient,
        on_delete=models.CASCADE,
        related_name='custom_routines'
    )
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'custom_routine'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.name} — {self.patient.patient_id.name}"

    @property
    def first_routine_exercise(self):
        return self.routine_exercises.select_related('exercise').first()

    @property
    def total_assigned_reps(self):
        return sum(item.assigned_reps for item in self.routine_exercises.all())


class CustomRoutineExercise(models.Model):
    """Ordered exercises within a patient's custom routine"""
    routine = models.ForeignKey(
        CustomRoutine,
        on_delete=models.CASCADE,
        related_name='routine_exercises'
    )
    exercise = models.ForeignKey(
        Exercise,
        on_delete=models.CASCADE,
        related_name='custom_routine_entries'
    )
    sort_order = models.PositiveIntegerField(default=1)
    assigned_reps = models.PositiveIntegerField(default=10)

    class Meta:
        db_table = 'custom_routine_exercise'
        ordering = ['sort_order', 'id']
        unique_together = (
            ('routine', 'sort_order'),
            ('routine', 'exercise'),
        )

    def __str__(self):
        return f"{self.routine.name} - {self.sort_order}. {self.exercise.name} ({self.assigned_reps} reps)"


def report_upload_path(instance, filename):
    extension = os.path.splitext(filename)[1].lower()
    return f"reports/{instance.patient.patient_id_id}/{instance.report_id}{extension}"


class Report(models.Model):
    """Medical reports shared between a patient and their assigned therapist"""
    report_id = models.CharField(max_length=255, primary_key=True, default=uuid.uuid4, editable=False)
    patient = models.ForeignKey(
        Patient,
        on_delete=models.CASCADE,
        related_name='reports'
    )
    doctor = models.ForeignKey(
        Therapist,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='shared_reports'
    )
    report_file = models.FileField(
        upload_to=report_upload_path,
        validators=[FileExtensionValidator(allowed_extensions=['pdf', 'jpg', 'jpeg', 'png'])]
    )
    original_filename = models.CharField(max_length=255)
    file_type = models.CharField(max_length=100)
    description = models.TextField(blank=True, null=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'report'
        ordering = ['-uploaded_at']

    def __str__(self):
        return f"Report {self.original_filename} - {self.patient.patient_id.name}"

    @property
    def file_path(self):
        return self.report_file.name

    @property
    def is_pdf(self):
        return self.file_type == 'application/pdf'

    @property
    def is_image(self):
        return self.file_type in {'image/jpeg', 'image/jpg', 'image/png'}


def classifier_model_upload_path(instance, filename):
    extension = os.path.splitext(filename)[1].lower() or '.onnx'
    return f"models/versions/{instance.version_label}{extension}"


class ClassifierModelVersion(models.Model):
    """Versioned ONNX classifier models managed by admins"""
    model_id = models.CharField(max_length=255, primary_key=True, default=uuid.uuid4, editable=False)
    version_label = models.CharField(max_length=64, unique=True)
    model_file = models.FileField(
        upload_to=classifier_model_upload_path,
        validators=[FileExtensionValidator(allowed_extensions=['onnx'])],
    )
    checksum_sha256 = models.CharField(max_length=64, blank=True)
    uploaded_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='uploaded_classifier_models',
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)
    notes = models.TextField(blank=True, null=True)
    is_active = models.BooleanField(default=False)
    rollback_from = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='rollback_children',
    )

    class Meta:
        db_table = 'classifier_model_version'
        ordering = ['-uploaded_at']

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if self.model_file and not self.checksum_sha256:
            hasher = hashlib.sha256()
            self.model_file.open('rb')
            try:
                for chunk in self.model_file.chunks():
                    hasher.update(chunk)
            finally:
                self.model_file.close()
            self.checksum_sha256 = hasher.hexdigest()
            super().save(update_fields=['checksum_sha256'])

    def __str__(self):
        status = 'active' if self.is_active else 'inactive'
        return f"{self.version_label} ({status})"


class SystemConfig(models.Model):
    """Editable key/value settings managed by admins"""
    key = models.CharField(max_length=128, primary_key=True)
    value = models.TextField(blank=True, null=True)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='updated_system_configs',
    )

    class Meta:
        db_table = 'system_config'
        ordering = ['key']

    def __str__(self):
        return self.key


class TherapistFeedback(models.Model):
    """Feedback from therapists on completed tasks"""
    feedback_id = models.CharField(max_length=255, primary_key=True, default=uuid.uuid4, editable=False)
    task_id = models.OneToOneField(
        AssignedTask,
        on_delete=models.CASCADE,
        related_name='therapist_feedback'
    )
    comment = models.TextField(blank=True, null=True)
    rating = models.IntegerField(
        blank=True, 
        null=True,
        help_text="Rating from 1-10"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = 'therapist_feedback'
    
    def __str__(self):
        return f"Feedback for Task {self.task_id.task_id}"


class CareFeedback(models.Model):
    """Direct feedback exchanged between a patient and assigned therapist"""
    AUTHOR_TYPE_CHOICES = [
        ('patient', 'Patient'),
        ('therapist', 'Therapist'),
    ]

    feedback_id = models.CharField(max_length=255, primary_key=True, default=uuid.uuid4, editable=False)
    patient = models.ForeignKey(
        Patient,
        on_delete=models.CASCADE,
        related_name='care_feedback_entries',
    )
    therapist = models.ForeignKey(
        Therapist,
        on_delete=models.CASCADE,
        related_name='care_feedback_entries',
    )
    author_type = models.CharField(max_length=20, choices=AUTHOR_TYPE_CHOICES)
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'care_feedback'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.author_type.title()} feedback for {self.patient.patient_id.name}"


class PostureRecord(models.Model):
    """Records of posture evaluation sessions"""
    record_id = models.CharField(max_length=255, primary_key=True, default=uuid.uuid4, editable=False)
    task_id = models.ForeignKey(
        AssignedTask,
        on_delete=models.CASCADE,
        related_name='posture_records'
    )
    session_start_time = models.DateTimeField()
    session_end_time = models.DateTimeField(blank=True, null=True)
    duration_seconds = models.IntegerField(blank=True, null=True)
    overall_posture_score = models.FloatField(blank=True, null=True)
    repetitions_detected = models.IntegerField(default=0)
    recorded_at = models.DateTimeField(auto_now_add=True)
    ai_feedback = models.TextField(blank=True, null=True)
    
    class Meta:
        db_table = 'posture_record'
        ordering = ['-recorded_at']
    
    def save(self, *args, **kwargs):
        """Calculate duration if both start and end times are present"""
        if self.session_start_time and self.session_end_time:
            delta = self.session_end_time - self.session_start_time
            self.duration_seconds = int(delta.total_seconds())
        super().save(*args, **kwargs)
    
    def __str__(self):
        return f"Record {self.record_id} - Task {self.task_id.task_id}"