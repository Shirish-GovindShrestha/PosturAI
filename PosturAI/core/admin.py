from django.contrib import admin
from .models import (
    User, Patient, Therapist, Exercise, 
    AssignedTask, TaskExercise, TherapistFeedback, 
    PostureRecord, CustomRoutine, CustomRoutineExercise, Report
)


class CustomRoutineExerciseInline(admin.TabularInline):
    model = CustomRoutineExercise
    extra = 1
    fields = ('sort_order', 'exercise', 'assigned_reps')
    ordering = ('sort_order',)

@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ('user_id', 'name', 'email', 'user_type', 'created_at')
    list_filter = ('user_type', 'gender')
    search_fields = ('name', 'email')

@admin.register(Patient)
class PatientAdmin(admin.ModelAdmin):
    list_display = ('patient_id', 'get_name', 'therapist_id')
    search_fields = ('patient_id__name', 'patient_id__email')
    
    def get_name(self, obj):
        return obj.patient_id.name
    get_name.short_description = 'Name'

@admin.register(Therapist)
class TherapistAdmin(admin.ModelAdmin):
    list_display = ('therapist_id', 'get_name', 'specialization', 'verification_status')
    list_filter = ('verification_status',)
    search_fields = ('therapist_id__name', 'specialization')
    
    def get_name(self, obj):
        return obj.therapist_id.name
    get_name.short_description = 'Name'

@admin.register(Exercise)
class ExerciseAdmin(admin.ModelAdmin):
    list_display = ('name', 'difficulty_level', 'priority')
    list_filter = ('difficulty_level', 'priority')
    search_fields = ('name', 'description')

@admin.register(AssignedTask)
class AssignedTaskAdmin(admin.ModelAdmin):
    list_display = ('task_id', 'patient_id', 'assigned_date', 'status')
    list_filter = ('status', 'assigned_date')
    search_fields = ('task_id', 'patient_id__patient_id__name')

@admin.register(TaskExercise)
class TaskExerciseAdmin(admin.ModelAdmin):
    list_display = ('task_id', 'exercise_id')

@admin.register(TherapistFeedback)
class TherapistFeedbackAdmin(admin.ModelAdmin):
    list_display = ('feedback_id', 'task_id', 'rating', 'created_at')
    list_filter = ('rating', 'created_at')

@admin.register(PostureRecord)
class PostureRecordAdmin(admin.ModelAdmin):
    list_display = ('record_id', 'task_id', 'overall_posture_score', 'repetitions_detected', 'recorded_at')
    list_filter = ('recorded_at',)
    search_fields = ('record_id', 'task_id__task_id')

@admin.register(CustomRoutine)
class CustomRoutineAdmin(admin.ModelAdmin):
    list_display = ('routine_id', 'name', 'patient', 'created_at')
    search_fields = ('name', 'patient__patient_id__name')
    inlines = (CustomRoutineExerciseInline,)


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = ('original_filename', 'patient', 'doctor', 'file_type', 'uploaded_at')
    list_filter = ('file_type', 'uploaded_at')
    search_fields = ('original_filename', 'patient__patient_id__name', 'doctor__therapist_id__name')