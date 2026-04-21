import mimetypes
import os
from functools import wraps

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib.auth import get_user_model
from django.contrib import messages
from django.http import FileResponse, Http404, JsonResponse, HttpResponse
from django.views.decorators.http import require_POST
from django.conf import settings
from django.urls import reverse
from django.db.models import Count, Q, Sum
from django.db import transaction
from django.utils import timezone
from datetime import timedelta
import json
import requests
from core.models import (
    AssignedTask,
    CareFeedback,
    ClassifierModelVersion,
    CustomRoutine,
    CustomRoutineExercise,
    Exercise,
    Patient,
    Report,
    SystemConfig,
    TaskExercise,
    Therapist,
    User,
)
from .forms import (
    AdminUserUpdateForm,
    CareFeedbackForm,
    ClassifierClassesConfigForm,
    ClassifierModelUploadForm,
    ExerciseAdminForm,
    ReportUploadForm,
)

User = get_user_model()

DEMO_THERAPIST_EMAIL = 'demo.therapist@posturai.com'
DEMO_PATIENT_EMAIL = 'demo.patient@posturai.com'


def admin_required(view_func):
    @wraps(view_func)
    @login_required
    def _wrapped(request, *args, **kwargs):
        if request.user.user_type != 'admin':
            messages.error(request, 'Admin access is required.')
            return redirect('dashboard')
        return view_func(request, *args, **kwargs)

    return _wrapped


def _get_or_create_patient(user):
    patient, _ = Patient.objects.get_or_create(patient_id=user)
    return patient


def _is_demo_therapist(therapist):
    return therapist.therapist_id.email == DEMO_THERAPIST_EMAIL


def _get_classifier_model_url():
    active_model = ClassifierModelVersion.objects.filter(is_active=True).order_by('-uploaded_at').first()
    if active_model and active_model.model_file:
        return f"{active_model.model_file.url}?v={active_model.version_label}", active_model.version_label
    return f"{settings.STATIC_URL}models/exercise_classifier.onnx", 'built-in'


def _safe_parse_json(value, fallback):
    if not value:
        return fallback
    try:
        return json.loads(value)
    except (json.JSONDecodeError, TypeError, ValueError):
        return fallback


def _coerce_positive_int(raw_value, default=10):
    try:
        parsed = int(raw_value)
        return parsed if parsed > 0 else default
    except (ValueError, TypeError):
        return default


def _get_classifier_classes():
    cfg = SystemConfig.objects.filter(key='classifier_classes').first()
    classes = _safe_parse_json(cfg.value if cfg else None, None)
    if isinstance(classes, list) and all(isinstance(item, str) and item.strip() for item in classes):
        return classes

    exercise_names = list(Exercise.objects.order_by('name').values_list('name', flat=True))
    return ['idle'] + exercise_names


def _record_active_model_setting(version_label, updated_by):
    config, _ = SystemConfig.objects.get_or_create(key='active_classifier_model')
    config.value = version_label
    config.updated_by = updated_by
    config.save(update_fields=['value', 'updated_by', 'updated_at'])


def _activate_model_version(target_version, updated_by, rollback_from=None):
    with transaction.atomic():
        ClassifierModelVersion.objects.filter(is_active=True).exclude(pk=target_version.pk).update(is_active=False)
        target_version.is_active = True
        if rollback_from is not None:
            target_version.rollback_from = rollback_from
        target_version.save(update_fields=['is_active', 'rollback_from'])
        _record_active_model_setting(target_version.version_label, updated_by)


def _get_assigned_patient_for_therapist(user, patient_id):
    therapist = get_object_or_404(Therapist, therapist_id=user)
    patient = get_object_or_404(
        Patient.objects.select_related('patient_id', 'therapist_id__therapist_id'),
        patient_id=patient_id,
    )
    if patient.therapist_id != therapist:
        raise Http404('Patient not found')
    if _is_demo_therapist(therapist) and patient.patient_id.email != DEMO_PATIENT_EMAIL:
        raise Http404('Patient not found')
    return therapist, patient


def _get_accessible_report(user, report_id):
    report = get_object_or_404(
        Report.objects.select_related('patient__patient_id', 'patient__therapist_id__therapist_id', 'doctor__therapist_id'),
        report_id=report_id,
    )

    if user.user_type == 'patient':
        if report.patient.patient_id_id != user.user_id:
            raise Http404('Report not found')
        return report

    if user.user_type == 'therapist':
        therapist = get_object_or_404(Therapist, therapist_id=user)
        if report.doctor_id != therapist.pk or report.patient.therapist_id_id != therapist.pk:
            raise Http404('Report not found')
        return report

    raise Http404('Report not found')


def _get_owned_patient_report(user, report_id):
    if user.user_type != 'patient':
        raise Http404('Report not found')

    patient = _get_or_create_patient(user)
    return get_object_or_404(Report, report_id=report_id, patient=patient)


def index(request):
    """Landing page - redirects logged in users to dashboard"""
    if request.user.is_authenticated:
        return redirect('dashboard')
    return render(request, 'dashboard/index.html')


def about(request):
    """About page"""
    return render(request, 'dashboard/about.html')


def contact(request):
    """Contact page"""
    return render(request, 'dashboard/contact.html')


@login_required
def dashboard(request):
    """Main dashboard - routes to appropriate dashboard based on user type"""
    user = request.user
    
    if user.user_type == 'admin':
        return admin_dashboard(request)
    if user.user_type == 'therapist':
        return therapist_dashboard(request)
    else:
        return patient_dashboard(request)


@admin_required
def admin_dashboard(request):
    users = User.objects.all()
    latest_models = ClassifierModelVersion.objects.order_by('-uploaded_at')[:5]
    active_model = ClassifierModelVersion.objects.filter(is_active=True).order_by('-uploaded_at').first()

    context = {
        'user_count': users.count(),
        'patient_count': users.filter(user_type='patient').count(),
        'therapist_count': users.filter(user_type='therapist').count(),
        'admin_count': users.filter(user_type='admin').count(),
        'exercise_count': Exercise.objects.count(),
        'active_model': active_model,
        'latest_models': latest_models,
        'classifier_classes': _get_classifier_classes(),
    }
    return render(request, 'dashboard/admin_dashboard.html', context)


@admin_required
def admin_user_list(request):
    users = User.objects.order_by('name', 'email')
    therapist_profiles = {
        profile.therapist_id_id: profile
        for profile in Therapist.objects.filter(therapist_id__in=users).select_related('therapist_id')
    }

    managed_users = [
        {
            'user': user,
            'therapist_profile': therapist_profiles.get(user.user_id),
        }
        for user in users
    ]

    return render(
        request,
        'dashboard/admin_users.html',
        {
            'managed_users': managed_users,
            'verification_choices': Therapist.VERIFICATION_STATUS_CHOICES,
        },
    )


@admin_required
@require_POST
def admin_update_user(request, user_id):
    target_user = get_object_or_404(User, user_id=user_id)
    form = AdminUserUpdateForm(request.POST, instance=target_user)

    if not form.is_valid():
        for error_list in form.errors.values():
            for error in error_list:
                messages.error(request, error)
        return redirect('admin_user_list')

    updated_user = form.save(commit=False)

    if target_user.user_id == request.user.user_id and updated_user.user_type != 'admin':
        messages.error(request, 'You cannot remove your own admin role.')
        return redirect('admin_user_list')

    if target_user.user_id == request.user.user_id and not updated_user.is_active:
        messages.error(request, 'You cannot deactivate your own account.')
        return redirect('admin_user_list')

    updated_user.save()

    if updated_user.user_type == 'therapist':
        Therapist.objects.get_or_create(therapist_id=updated_user)
    if updated_user.user_type == 'patient':
        Patient.objects.get_or_create(patient_id=updated_user)

    messages.success(request, f'Updated user {updated_user.email}.')
    return redirect('admin_user_list')


@admin_required
@require_POST
def admin_update_therapist_verification(request, user_id):
    target_user = get_object_or_404(User, user_id=user_id)
    if target_user.user_type != 'therapist':
        messages.error(request, 'Verification can only be updated for therapist accounts.')
        return redirect('admin_user_list')

    verification_status = request.POST.get('verification_status')
    valid_statuses = {choice[0] for choice in Therapist.VERIFICATION_STATUS_CHOICES}
    if verification_status not in valid_statuses:
        messages.error(request, 'Invalid verification status selected.')
        return redirect('admin_user_list')

    therapist_profile, _ = Therapist.objects.get_or_create(therapist_id=target_user)
    therapist_profile.verification_status = verification_status
    therapist_profile.save(update_fields=['verification_status'])

    messages.success(
        request,
        f"Updated verification for {target_user.email} to {therapist_profile.get_verification_status_display()}.",
    )
    return redirect('admin_user_list')


@admin_required
def admin_system_config(request):
    current_classes = _get_classifier_classes()
    form = ClassifierClassesConfigForm(
        initial={'classifier_classes': ', '.join([name for name in current_classes if name.lower() != 'idle'])}
    )
    return render(
        request,
        'dashboard/admin_system_config.html',
        {
            'form': form,
            'classifier_classes': current_classes,
        },
    )


@admin_required
@require_POST
def admin_system_config_save(request):
    form = ClassifierClassesConfigForm(request.POST)
    if not form.is_valid():
        for error_list in form.errors.values():
            for error in error_list:
                messages.error(request, error)
        return redirect('admin_add_exercise')

    config, _ = SystemConfig.objects.get_or_create(key='classifier_classes')
    config.value = form.to_storage_value()
    config.updated_by = request.user
    config.save(update_fields=['value', 'updated_by', 'updated_at'])

    messages.success(request, 'Classifier classes updated successfully.')
    return redirect('admin_add_exercise')


@admin_required
def admin_model_manager(request):
    versions = ClassifierModelVersion.objects.select_related('uploaded_by').order_by('-uploaded_at')
    form = ClassifierModelUploadForm()
    return render(
        request,
        'dashboard/admin_model_manager.html',
        {
            'versions': versions,
            'form': form,
            'active_model': versions.filter(is_active=True).first(),
        },
    )


@admin_required
@require_POST
def admin_model_upload(request):
    form = ClassifierModelUploadForm(request.POST, request.FILES)
    if not form.is_valid():
        for error_list in form.errors.values():
            for error in error_list:
                messages.error(request, error)
        return redirect('admin_model_manager')

    new_version = form.save(commit=False)
    new_version.uploaded_by = request.user
    new_version.save()

    if not ClassifierModelVersion.objects.filter(is_active=True).exists():
        _activate_model_version(new_version, request.user)

    messages.success(request, f'Model {new_version.version_label} uploaded successfully.')
    return redirect('admin_model_manager')


@admin_required
@require_POST
def admin_model_activate(request, model_id):
    target_version = get_object_or_404(ClassifierModelVersion, model_id=model_id)
    previous_active = ClassifierModelVersion.objects.filter(is_active=True).exclude(pk=target_version.pk).first()
    _activate_model_version(target_version, request.user, rollback_from=previous_active)

    messages.success(request, f'Activated model version {target_version.version_label}.')
    return redirect('admin_model_manager')


@admin_required
@require_POST
def admin_model_rollback(request, model_id):
    target_version = get_object_or_404(ClassifierModelVersion, model_id=model_id)
    previous_active = ClassifierModelVersion.objects.filter(is_active=True).exclude(pk=target_version.pk).first()
    _activate_model_version(target_version, request.user, rollback_from=previous_active)

    messages.success(request, f'Rollback complete. Active model is now {target_version.version_label}.')
    return redirect('admin_model_manager')


@admin_required
def admin_exercise_list(request):
    exercises = Exercise.objects.order_by('name')
    return render(request, 'dashboard/admin_exercise_list.html', {'exercises': exercises})


@admin_required
def admin_exercise_create(request):
    if request.method == 'POST':
        form = ExerciseAdminForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Exercise created successfully.')
            return redirect('admin_exercise_list')
    else:
        form = ExerciseAdminForm()

    return render(request, 'dashboard/admin_exercise_form.html', {'form': form, 'page_title': 'Add Exercise'})


@admin_required
def admin_exercise_edit(request, exercise_id):
    exercise = get_object_or_404(Exercise, exercise_id=exercise_id)
    if request.method == 'POST':
        form = ExerciseAdminForm(request.POST, instance=exercise)
        if form.is_valid():
            form.save()
            messages.success(request, 'Exercise updated successfully.')
            return redirect('admin_exercise_list')
    else:
        form = ExerciseAdminForm(instance=exercise)

    return render(request, 'dashboard/admin_exercise_form.html', {'form': form, 'page_title': f'Edit {exercise.name}'})


@admin_required
@require_POST
def admin_exercise_delete(request, exercise_id):
    exercise = get_object_or_404(Exercise, exercise_id=exercise_id)
    exercise.delete()
    messages.success(request, 'Exercise deleted.')
    return redirect('admin_exercise_list')


@login_required
def therapist_dashboard(request):
    """Dashboard for therapists"""
    user = request.user
    therapist, _ = Therapist.objects.get_or_create(therapist_id=user)
    patients = Patient.objects.filter(therapist_id=therapist)
    if _is_demo_therapist(therapist):
        patients = patients.filter(patient_id__email=DEMO_PATIENT_EMAIL)
    patient_count = patients.count()

    # Get all tasks for this therapist's patients
    all_tasks = AssignedTask.objects.filter(patient_id__in=patients)
    total_tasks = all_tasks.count()
    pending_tasks = all_tasks.filter(status='pending').count()
    completed_tasks = all_tasks.filter(status='completed').count()
    in_progress_tasks = all_tasks.filter(status='in_progress').count()

    completion_rate = round((completed_tasks / total_tasks) * 100) if total_tasks else 0

    today = timezone.localdate()
    recent_window_start = today - timedelta(days=29)
    active_patients_last_30d = patients.filter(
        assigned_tasks__assigned_date__date__gte=recent_window_start
    ).distinct().count()
    stale_pending_patients = patients.filter(
        assigned_tasks__status='pending',
        assigned_tasks__assigned_date__date__lte=today - timedelta(days=7),
    ).distinct().count()

    # Build a 7-day assignments trend for compact bar chart rendering.
    weekly_assignments = []
    for day_offset in range(6, -1, -1):
        day = today - timedelta(days=day_offset)
        count = all_tasks.filter(assigned_date__date=day).count()
        weekly_assignments.append(
            {
                'label': day.strftime('%a'),
                'count': count,
            }
        )
    weekly_max_count = max((item['count'] for item in weekly_assignments), default=0)

    top_exercise_rows = list(
        TaskExercise.objects.filter(task_id__patient_id__in=patients)
        .values('exercise_id__name')
        .annotate(
            assignment_count=Count('id'),
            total_assigned_reps=Sum('assigned_reps'),
            total_completed_reps=Sum('reps_completed'),
        )
        .order_by('-assignment_count', 'exercise_id__name')[:5]
    )
    top_exercise_max = max((row['assignment_count'] for row in top_exercise_rows), default=0)
    top_exercises = []
    for row in top_exercise_rows:
        total_assigned_reps = row.get('total_assigned_reps') or 0
        total_completed_reps = row.get('total_completed_reps') or 0
        rep_completion_rate = (
            round((total_completed_reps / total_assigned_reps) * 100)
            if total_assigned_reps
            else 0
        )
        top_exercises.append(
            {
                'name': row['exercise_id__name'],
                'assignment_count': row['assignment_count'],
                'bar_pct': round((row['assignment_count'] / top_exercise_max) * 100)
                if top_exercise_max
                else 0,
                'rep_completion_rate': rep_completion_rate,
            }
        )

    patient_workload = list(
        patients.annotate(
            pending_count=Count('assigned_tasks', filter=Q(assigned_tasks__status='pending')),
            in_progress_count=Count('assigned_tasks', filter=Q(assigned_tasks__status='in_progress')),
            completed_count=Count('assigned_tasks', filter=Q(assigned_tasks__status='completed')),
        )
        .order_by('-in_progress_count', '-pending_count', 'patient_id__name')[:5]
    )

    status_breakdown = [
        {'label': 'Completed', 'count': completed_tasks},
        {'label': 'In Progress', 'count': in_progress_tasks},
        {'label': 'Pending', 'count': pending_tasks},
    ]
    for item in status_breakdown:
        item['pct'] = round((item['count'] / total_tasks) * 100) if total_tasks else 0

    # Get recent tasks
    recent_tasks = all_tasks.order_by('-assigned_date')[:5]
    
    context = {
        'user': user,
        'therapist': therapist,
        'patients': patients,
        'patient_count': patient_count,
        'total_tasks': total_tasks,
        'pending_tasks': pending_tasks,
        'completed_tasks': completed_tasks,
        'in_progress_tasks': in_progress_tasks,
        'completion_rate': completion_rate,
        'active_patients_last_30d': active_patients_last_30d,
        'stale_pending_patients': stale_pending_patients,
        'weekly_assignments': weekly_assignments,
        'weekly_max_count': weekly_max_count,
        'top_exercises': top_exercises,
        'patient_workload': patient_workload,
        'status_breakdown': status_breakdown,
        'recent_tasks': recent_tasks,
    }
    return render(request, 'dashboard/therapist_dashboard.html', context)


@login_required
def patient_dashboard(request):
    """Dashboard for patients"""
    user = request.user
    patient, _ = Patient.objects.get_or_create(patient_id=user)
    therapist = patient.therapist_id

    # Get patient's tasks
    tasks = AssignedTask.objects.filter(patient_id=patient).order_by('-assigned_date')
    total_tasks = tasks.count()
    pending_tasks = tasks.filter(status='pending').count()
    in_progress_tasks = tasks.filter(status='in_progress').count()
    completed_tasks = tasks.filter(status='completed').count()
    recent_tasks = tasks[:5]
    patient_reports = Report.objects.filter(patient=patient).select_related('doctor__therapist_id')
    reports = patient_reports[:5]
    reports_count = patient_reports.count()
    feedback_thread = []
    if therapist:
        feedback_thread = list(
            CareFeedback.objects.filter(patient=patient, therapist=therapist)
            .select_related('patient__patient_id', 'therapist__therapist_id')[:8]
        )
    
    context = {
        'user': user,
        'patient': patient,
        'therapist': therapist,
        'tasks': tasks,
        'total_tasks': total_tasks,
        'pending_tasks': pending_tasks,
        'in_progress_tasks': in_progress_tasks,
        'completed_tasks': completed_tasks,
        'recent_tasks': recent_tasks,
        'reports': reports,
        'reports_count': reports_count,
        'report_upload_form': ReportUploadForm(),
        'care_feedback_form': CareFeedbackForm(),
        'feedback_thread': feedback_thread,
    }
    return render(request, 'dashboard/patient_dashboard.html', context)


@login_required
@require_POST
def submit_patient_feedback(request):
    """Allow a patient to send feedback to their assigned therapist"""
    if request.user.user_type != 'patient':
        return redirect('dashboard')

    patient = _get_or_create_patient(request.user)
    therapist = patient.therapist_id
    if not therapist:
        messages.error(request, 'You need an assigned therapist before sending feedback.')
        return redirect('dashboard')

    form = CareFeedbackForm(request.POST)
    if not form.is_valid():
        for error in form.errors.get('message', []):
            messages.error(request, error)
        return redirect('dashboard')

    CareFeedback.objects.create(
        patient=patient,
        therapist=therapist,
        author_type='patient',
        message=form.cleaned_data['message'],
    )
    messages.success(request, 'Feedback sent to your therapist.')
    return redirect('dashboard')


@login_required
@require_POST
def upload_report(request):
    """Upload a medical report for the logged-in patient"""
    if request.user.user_type != 'patient':
        return redirect('dashboard')

    patient = _get_or_create_patient(request.user)
    if not patient.therapist_id:
        messages.error(request, 'You need an assigned therapist before sharing reports.')
        return redirect('dashboard')

    form = ReportUploadForm(request.POST, request.FILES)
    if not form.is_valid():
        for error_list in form.errors.values():
            for error in error_list:
                messages.error(request, error)
        return redirect('dashboard')

    uploaded_file = form.cleaned_data['report_file']
    report = form.save(commit=False)
    report.patient = patient
    report.doctor = patient.therapist_id
    report.original_filename = os.path.basename(uploaded_file.name)
    report.file_type = (uploaded_file.content_type or mimetypes.guess_type(uploaded_file.name)[0] or 'application/octet-stream').lower()
    report.save()

    messages.success(request, 'Report uploaded successfully.')
    return redirect('dashboard')


@login_required
@require_POST
def delete_report(request, report_id):
    """Delete a report owned by the logged-in patient"""
    report = _get_owned_patient_report(request.user, report_id)

    if report.report_file:
        report.report_file.delete(save=False)
    report.delete()

    messages.success(request, 'Report deleted successfully.')
    return redirect('dashboard')


@login_required
@require_POST
def replace_report(request, report_id):
    """Replace an existing report file owned by the logged-in patient"""
    report = _get_owned_patient_report(request.user, report_id)
    form = ReportUploadForm(request.POST, request.FILES, instance=report)

    if not form.is_valid():
        for error_list in form.errors.values():
            for error in error_list:
                messages.error(request, error)
        return redirect('dashboard')

    uploaded_file = form.cleaned_data['report_file']
    if report.report_file:
        report.report_file.delete(save=False)

    updated_report = form.save(commit=False)
    updated_report.original_filename = os.path.basename(uploaded_file.name)
    updated_report.file_type = (uploaded_file.content_type or mimetypes.guess_type(uploaded_file.name)[0] or 'application/octet-stream').lower()

    patient = _get_or_create_patient(request.user)
    if patient.therapist_id:
        updated_report.doctor = patient.therapist_id

    updated_report.save()
    messages.success(request, 'Report replaced successfully.')
    return redirect('dashboard')


@login_required
def patient_list(request):
    """List all patients for a therapist"""
    if request.user.user_type != 'therapist':
        return redirect('dashboard')
    
    therapist, _ = Therapist.objects.get_or_create(therapist_id=request.user)
    
    # Get patients assigned to this therapist
    my_patients = Patient.objects.filter(therapist_id=therapist).select_related('patient_id').annotate(
        pending_task_count=Count('assigned_tasks', filter=Q(assigned_tasks__status='pending')),
        in_progress_task_count=Count('assigned_tasks', filter=Q(assigned_tasks__status='in_progress')),
    )
    if _is_demo_therapist(therapist):
        my_patients = my_patients.filter(patient_id__email=DEMO_PATIENT_EMAIL)
    
    # Get unassigned patients for therapist to claim
    unassigned_patients = Patient.objects.filter(therapist_id__isnull=True)
    if _is_demo_therapist(therapist):
        unassigned_patients = unassigned_patients.filter(patient_id__email=DEMO_PATIENT_EMAIL)
    
    # Prioritize patients who currently need follow-up
    care_queue = my_patients.filter(
        Q(pending_task_count__gt=0) | Q(in_progress_task_count__gt=0)
    ).order_by('-in_progress_task_count', '-pending_task_count', 'patient_id__name')
    
    context = {
        'patients': my_patients,
        'unassigned_patients': unassigned_patients,
        'care_queue': care_queue,
        'therapist': therapist,
    }
    return render(request, 'dashboard/patient_list.html', context)


@login_required
def patient_detail(request, patient_id):
    """View patient details and assign tasks"""
    if request.user.user_type != 'therapist':
        return redirect('dashboard')
    
    therapist, patient = _get_assigned_patient_for_therapist(request.user, patient_id)
    
    # Get patient's tasks
    tasks = AssignedTask.objects.filter(patient_id=patient).order_by('-assigned_date')
    exercises = Exercise.objects.all()
    reports = Report.objects.filter(patient=patient, doctor=therapist).select_related('patient__patient_id', 'doctor__therapist_id')
    feedback_thread = list(
        CareFeedback.objects.filter(patient=patient, therapist=therapist)
        .select_related('patient__patient_id', 'therapist__therapist_id')[:12]
    )
    
    context = {
        'patient': patient,
        'tasks': tasks,
        'exercises': exercises,
        'reports': reports,
        'feedback_thread': feedback_thread,
        'care_feedback_form': CareFeedbackForm(),
    }
    return render(request, 'dashboard/patient_detail.html', context)


@login_required
@require_POST
def submit_therapist_feedback(request, patient_id):
    """Allow an assigned therapist to send feedback to a patient"""
    if request.user.user_type != 'therapist':
        return redirect('dashboard')

    therapist, patient = _get_assigned_patient_for_therapist(request.user, patient_id)
    form = CareFeedbackForm(request.POST)
    if not form.is_valid():
        for error in form.errors.get('message', []):
            messages.error(request, error)
        return redirect('patient_detail', patient_id=patient_id)

    CareFeedback.objects.create(
        patient=patient,
        therapist=therapist,
        author_type='therapist',
        message=form.cleaned_data['message'],
    )
    messages.success(request, f'Feedback sent to {patient.patient_id.name}.')
    return redirect('patient_detail', patient_id=patient_id)


@login_required
def assign_task(request, patient_id):
    """Assign exercises to a patient"""
    if request.user.user_type != 'therapist':
        return redirect('dashboard')
    
    if request.method != 'POST':
        return redirect('patient_detail', patient_id=patient_id)
    
    _, patient = _get_assigned_patient_for_therapist(request.user, patient_id)
    
    # Get selected exercises
    selected_exercises = request.POST.getlist('exercises')
    notes = request.POST.get('notes', '')
    
    if not selected_exercises:
        messages.error(request, 'Please select at least one exercise.')
        return redirect('patient_detail', patient_id=patient_id)
    
    # Create the task
    task = AssignedTask.objects.create(
        patient_id=patient,
        notes=notes,
        status='pending'
    )
    
    # Add exercises to the task
    for exercise_id in selected_exercises:
        exercise = get_object_or_404(Exercise, exercise_id=exercise_id)
        reps = _coerce_positive_int(request.POST.get(f'reps_{exercise_id}'), default=10)
        TaskExercise.objects.create(task_id=task, exercise_id=exercise, assigned_reps=reps)
    
    messages.success(request, f'Task assigned successfully with {len(selected_exercises)} exercise(s).')
    return redirect('patient_detail', patient_id=patient_id)


@login_required
def add_patient(request, patient_id):
    """Add a patient to therapist's list"""
    if request.user.user_type != 'therapist':
        return redirect('dashboard')
    
    patient = get_object_or_404(Patient, patient_id=patient_id)
    therapist = get_object_or_404(Therapist, therapist_id=request.user)

    # Demo therapist is limited to the demo patient account only.
    if therapist.therapist_id.email == DEMO_THERAPIST_EMAIL and patient.patient_id.email != DEMO_PATIENT_EMAIL:
        messages.error(request, 'Demo therapist can only add the demo patient account.')
        return redirect('patient_list')

    if patient.therapist_id and patient.therapist_id != therapist:
        messages.error(request, 'This patient is already assigned to another therapist.')
        return redirect('patient_list')
    
    patient.therapist_id = therapist
    patient.save()
    
    messages.success(request, f'{patient.patient_id.name} has been added to your patients.')
    return redirect('patient_list')


@login_required
@require_POST
def remove_patient(request, patient_id):
    """Remove a patient from the logged-in therapist's care"""
    if request.user.user_type != 'therapist':
        return redirect('dashboard')

    therapist = get_object_or_404(Therapist, therapist_id=request.user)
    patient = get_object_or_404(Patient.objects.select_related('patient_id', 'therapist_id'), patient_id=patient_id)

    if patient.therapist_id != therapist:
        messages.error(request, 'You can only remove patients assigned to your care.')
        return redirect('patient_list')

    patient.therapist_id = None
    patient.save(update_fields=['therapist_id'])

    messages.success(request, f'{patient.patient_id.name} has been removed from your care.')
    return redirect('patient_list')


@login_required
def preview_report(request, report_id):
    """Preview a report inline for the owning patient or assigned therapist"""
    report = _get_accessible_report(request.user, report_id)
    try:
        response = FileResponse(
            report.report_file.open('rb'),
            content_type=report.file_type,
            filename=report.original_filename,
            as_attachment=False,
        )
    except FileNotFoundError as exc:
        raise Http404('Report file not found') from exc

    response['Content-Disposition'] = f'inline; filename="{report.original_filename}"'
    response['X-Frame-Options'] = 'SAMEORIGIN'
    return response


@login_required
def download_report(request, report_id):
    """Download a report for the owning patient or assigned therapist"""
    report = _get_accessible_report(request.user, report_id)
    try:
        return FileResponse(
            report.report_file.open('rb'),
            content_type=report.file_type,
            filename=report.original_filename,
            as_attachment=True,
        )
    except FileNotFoundError as exc:
        raise Http404('Report file not found') from exc


@login_required
def routine_list(request):
    """View all routines/tasks for a patient"""
    if request.user.user_type != 'patient':
        return redirect('dashboard')

    patient = _get_or_create_patient(request.user)
    tasks = AssignedTask.objects.filter(patient_id=patient).order_by('-assigned_date')

    # Compute counts
    pending = tasks.filter(status='pending').count()
    in_progress = tasks.filter(status='in_progress').count()
    completed = tasks.filter(status='completed').count()

    # Custom routines
    custom_routines = CustomRoutine.objects.filter(patient=patient).prefetch_related('routine_exercises__exercise')

    context = {
        'tasks': tasks,
        'pending': pending,
        'in_progress': in_progress,
        'completed': completed,
        'custom_routines': custom_routines,
    }
    return render(request, 'dashboard/routine_list.html', context)


@login_required
def create_custom_routine(request):
    """Create a custom exercise routine"""
    if request.user.user_type != 'patient':
        return redirect('dashboard')

    patient = _get_or_create_patient(request.user)
    all_exercises = Exercise.objects.all()

    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        description = request.POST.get('description', '').strip()
        selected_exercises = request.POST.getlist('exercises')

        if not name:
            messages.error(request, 'Please enter a routine name.')
            return render(request, 'dashboard/create_custom_routine.html', {'exercises': all_exercises})

        if not selected_exercises:
            messages.error(request, 'Please select at least one exercise.')
            return render(request, 'dashboard/create_custom_routine.html', {'exercises': all_exercises})

        routine = CustomRoutine.objects.create(
            patient=patient,
            name=name,
            description=description,
        )
        exercise_map = {
            ex.exercise_id: ex
            for ex in Exercise.objects.filter(exercise_id__in=selected_exercises)
        }
        for sort_order, eid in enumerate(selected_exercises, start=1):
            exercise = exercise_map.get(eid)
            if not exercise:
                continue

            reps = _coerce_positive_int(request.POST.get(f'reps_{eid}'), default=10)

            CustomRoutineExercise.objects.create(
                routine=routine,
                exercise=exercise,
                assigned_reps=reps,
                sort_order=sort_order,
            )

        messages.success(request, f'Routine "{name}" created successfully!')
        return redirect('routine_list')

    return render(request, 'dashboard/create_custom_routine.html', {'exercises': all_exercises})


@login_required
def delete_custom_routine(request, routine_id):
    """Delete a custom routine"""
    if request.user.user_type != 'patient':
        return redirect('dashboard')

    routine = get_object_or_404(CustomRoutine, routine_id=routine_id, patient__patient_id=request.user)

    if request.method == 'POST':
        routine.delete()
        messages.success(request, 'Routine deleted.')

    return redirect('routine_list')


@login_required
def exercises(request):
    """View all exercises"""
    exercises = Exercise.objects.all()
    model_url, model_version = _get_classifier_model_url()
    classifier_classes = _get_classifier_classes()
    context = {
        'exercises': exercises,
        'classifier_model_url': model_url,
        'classifier_model_version': model_version,
        'classifier_classes': classifier_classes,
    }
    return render(request, 'dashboard/exercises.html', context)


@login_required
def perform_exercise(request, exercise_id, task_exercise_id=None):
    """Perform an exercise with AI pose detection"""
    exercise = get_object_or_404(Exercise, exercise_id=exercise_id)
    assigned_reps = 10  # default
    task_exercise = None
    routine = None
    routine_items = []
    current_step = None
    total_steps = 0
    next_exercise_url = ''
    return_url = reverse('exercises')
    try_again_url = request.get_full_path()

    routine_id = request.GET.get('routine')
    if routine_id and not task_exercise_id:
        patient = get_object_or_404(Patient, patient_id=request.user)
        routine = get_object_or_404(
            CustomRoutine.objects.filter(patient=patient).prefetch_related('routine_exercises__exercise'),
            routine_id=routine_id,
        )
        routine_items = list(routine.routine_exercises.select_related('exercise').all())
        total_steps = len(routine_items)

        if not routine_items:
            messages.error(request, 'This routine has no exercises yet.')
            return redirect('routine_list')

        try:
            requested_step = int(request.GET.get('step', '1'))
        except ValueError:
            requested_step = 1

        current_step = max(1, min(requested_step, total_steps))
        current_item = routine_items[current_step - 1]
        if current_item.exercise.exercise_id != exercise_id:
            return redirect(
                f"{reverse('perform_exercise', args=[current_item.exercise.exercise_id])}?routine={routine.routine_id}&step={current_step}"
            )

        exercise = current_item.exercise
        assigned_reps = current_item.assigned_reps
        return_url = reverse('routine_list')
        try_again_url = f"{reverse('perform_exercise', args=[exercise.exercise_id])}?routine={routine.routine_id}&step={current_step}"
        if current_step < total_steps:
            next_item = routine_items[current_step]
            next_exercise_url = (
                f"{reverse('perform_exercise', args=[next_item.exercise.exercise_id])}"
                f"?routine={routine.routine_id}&step={current_step + 1}"
            )

    if task_exercise_id:
        task_exercise = TaskExercise.objects.filter(id=task_exercise_id, exercise_id=exercise).first()
        if task_exercise:
            assigned_reps = task_exercise.assigned_reps

    model_url, model_version = _get_classifier_model_url()
    classifier_classes = _get_classifier_classes()

    context = {
        'exercise': exercise,
        'assigned_reps': assigned_reps,
        'task_exercise_id': task_exercise_id,
        'is_custom_routine': routine is not None,
        'routine': routine,
        'routine_items': routine_items,
        'current_step': current_step,
        'total_steps': total_steps,
        'next_exercise_url': next_exercise_url,
        'return_url': return_url,
        'try_again_url': try_again_url,
        'classifier_model_url': model_url,
        'classifier_model_version': model_version,
        'classifier_classes': classifier_classes,
        'exercise_motion_rules': exercise.motion_rules or {},
    }
    return render(request, 'dashboard/perform_exercise.html', context)


@login_required
@require_POST
def update_task_exercise_reps(request, task_exercise_id):
    """API endpoint to save completed reps for a task exercise"""
    try:
        data = json.loads(request.body)
        reps_completed = int(data.get('reps_completed', 0))
    except (json.JSONDecodeError, ValueError, TypeError):
        return JsonResponse({'error': 'Invalid data'}, status=400)

    te = get_object_or_404(TaskExercise, id=task_exercise_id)

    # Verify ownership
    patient = Patient.objects.filter(patient_id=request.user).first()
    if not patient or te.task_id.patient_id != patient:
        return JsonResponse({'error': 'Forbidden'}, status=403)

    te.reps_completed = min(reps_completed, te.assigned_reps)
    te.save()

    # Check if all exercises in the task are done
    task = te.task_id
    all_done = all(
        t.reps_completed >= t.assigned_reps
        for t in task.task_exercises.all()
    )
    if all_done:
        task.status = 'completed'
        task.save()
    elif task.status == 'pending':
        task.status = 'in_progress'
        task.save()

    return JsonResponse({'ok': True, 'reps_completed': te.reps_completed})


@require_POST
def tts_proxy(request):
    """Proxy ElevenLabs TTS requests to keep API key server-side"""
    api_key = settings.ELEVENLABS_API_KEY
    voice_id = settings.ELEVENLABS_VOICE_ID

    if not api_key:
        return JsonResponse({'error': 'TTS not configured'}, status=503)

    try:
        data = json.loads(request.body)
        text = data.get('text', '').strip()[:500]  # limit length
        if not text:
            return JsonResponse({'error': 'No text provided'}, status=400)
    except (json.JSONDecodeError, ValueError):
        return JsonResponse({'error': 'Invalid JSON'}, status=400)

    try:
        resp = requests.post(
            f'https://api.elevenlabs.io/v1/text-to-speech/{voice_id}?output_format=mp3_44100_128',
            headers={
                'Content-Type': 'application/json',
                'xi-api-key': api_key,
            },
            json={
                'text': text,
                'model_id': 'eleven_multilingual_v2',
                'voice_settings': {
                    'stability': 0.6,
                    'similarity_boost': 0.75,
                },
            },
            timeout=10,
        )

        if resp.status_code != 200:
            return JsonResponse({'error': f'ElevenLabs error {resp.status_code}'}, status=502)

        return HttpResponse(resp.content, content_type='audio/mpeg')
    except requests.RequestException as e:
        return JsonResponse({'error': str(e)}, status=502)
