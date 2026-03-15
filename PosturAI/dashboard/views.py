from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib.auth import get_user_model
from django.contrib import messages
from django.http import JsonResponse, HttpResponse
from django.views.decorators.http import require_POST
from django.conf import settings
from django.urls import reverse
import json
import requests
from core.models import Patient, Therapist, AssignedTask, Exercise, TaskExercise, CustomRoutine, CustomRoutineExercise

User = get_user_model()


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
    
    if user.user_type == 'therapist':
        return therapist_dashboard(request)
    else:
        return patient_dashboard(request)


@login_required
def therapist_dashboard(request):
    """Dashboard for therapists"""
    user = request.user
    
    try:
        therapist = Therapist.objects.get(therapist_id=user)
        patients = Patient.objects.filter(therapist_id=therapist)
        patient_count = patients.count()
        
        # Get all tasks for this therapist's patients
        all_tasks = AssignedTask.objects.filter(patient_id__in=patients)
        total_tasks = all_tasks.count()
        pending_tasks = all_tasks.filter(status='pending').count()
        completed_tasks = all_tasks.filter(status='completed').count()
        in_progress_tasks = all_tasks.filter(status='in_progress').count()
        
        # Get recent tasks
        recent_tasks = all_tasks.order_by('-assigned_date')[:5]
        
    except Therapist.DoesNotExist:
        # Create therapist profile if it doesn't exist
        therapist = Therapist.objects.create(therapist_id=user)
        patients = []
        patient_count = 0
        total_tasks = 0
        pending_tasks = 0
        completed_tasks = 0
        in_progress_tasks = 0
        recent_tasks = []
    
    context = {
        'user': user,
        'therapist': therapist,
        'patients': patients,
        'patient_count': patient_count,
        'total_tasks': total_tasks,
        'pending_tasks': pending_tasks,
        'completed_tasks': completed_tasks,
        'in_progress_tasks': in_progress_tasks,
        'recent_tasks': recent_tasks,
    }
    return render(request, 'dashboard/therapist_dashboard.html', context)


@login_required
def patient_dashboard(request):
    """Dashboard for patients"""
    user = request.user
    
    try:
        patient = Patient.objects.get(patient_id=user)
        therapist = patient.therapist_id
        
        # Get patient's tasks
        tasks = AssignedTask.objects.filter(patient_id=patient).order_by('-assigned_date')
        total_tasks = tasks.count()
        pending_tasks = tasks.filter(status='pending').count()
        in_progress_tasks = tasks.filter(status='in_progress').count()
        completed_tasks = tasks.filter(status='completed').count()
        recent_tasks = tasks[:5]
        
    except Patient.DoesNotExist:
        # Create patient profile if it doesn't exist
        patient = Patient.objects.create(patient_id=user)
        therapist = None
        tasks = []
        total_tasks = 0
        pending_tasks = 0
        in_progress_tasks = 0
        completed_tasks = 0
        recent_tasks = []
    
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
    }
    return render(request, 'dashboard/patient_dashboard.html', context)


@login_required
def patient_list(request):
    """List all patients for a therapist"""
    if request.user.user_type != 'therapist':
        return redirect('dashboard')
    
    try:
        therapist = Therapist.objects.get(therapist_id=request.user)
    except Therapist.DoesNotExist:
        # Create therapist profile if it doesn't exist
        therapist = Therapist.objects.create(therapist_id=request.user)
    
    # Get patients assigned to this therapist
    my_patients = Patient.objects.filter(therapist_id=therapist)
    
    # Get unassigned patients for therapist to claim
    unassigned_patients = Patient.objects.filter(therapist_id__isnull=True)
    
    # Get all other patients (assigned to other therapists) for visibility
    other_patients = Patient.objects.exclude(therapist_id=therapist).exclude(therapist_id__isnull=True)
    
    context = {
        'patients': my_patients,
        'unassigned_patients': unassigned_patients,
        'other_patients': other_patients,
        'therapist': therapist,
    }
    return render(request, 'dashboard/patient_list.html', context)


@login_required
def patient_detail(request, patient_id):
    """View patient details and assign tasks"""
    if request.user.user_type != 'therapist':
        return redirect('dashboard')
    
    patient = get_object_or_404(Patient, patient_id=patient_id)
    therapist = get_object_or_404(Therapist, therapist_id=request.user)
    
    # Get patient's tasks
    tasks = AssignedTask.objects.filter(patient_id=patient).order_by('-assigned_date')
    exercises = Exercise.objects.all()
    
    context = {
        'patient': patient,
        'tasks': tasks,
        'exercises': exercises,
    }
    return render(request, 'dashboard/patient_detail.html', context)


@login_required
def assign_task(request, patient_id):
    """Assign exercises to a patient"""
    if request.user.user_type != 'therapist':
        return redirect('dashboard')
    
    if request.method != 'POST':
        return redirect('patient_detail', patient_id=patient_id)
    
    patient = get_object_or_404(Patient, patient_id=patient_id)
    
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
        reps = request.POST.get(f'reps_{exercise_id}', 10)
        try:
            reps = int(reps)
            if reps < 1:
                reps = 10
        except (ValueError, TypeError):
            reps = 10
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
    
    patient.therapist_id = therapist
    patient.save()
    
    messages.success(request, f'{patient.patient_id.name} has been added to your patients.')
    return redirect('patient_list')


@login_required
def routine_list(request):
    """View all routines/tasks for a patient"""
    if request.user.user_type != 'patient':
        return redirect('dashboard')

    try:
        patient = Patient.objects.get(patient_id=request.user)
        tasks = AssignedTask.objects.filter(patient_id=patient).order_by('-assigned_date')
    except Patient.DoesNotExist:
        patient = Patient.objects.create(patient_id=request.user)
        tasks = []

    # Compute counts
    pending = tasks.filter(status='pending').count() if tasks else 0
    in_progress = tasks.filter(status='in_progress').count() if tasks else 0
    completed = tasks.filter(status='completed').count() if tasks else 0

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

    patient = get_object_or_404(Patient, patient_id=request.user)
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
        for sort_order, eid in enumerate(selected_exercises, start=1):
            try:
                exercise = Exercise.objects.get(exercise_id=eid)
                reps = request.POST.get(f'reps_{eid}', 10)
                try:
                    reps = int(reps)
                    if reps < 1:
                        reps = 10
                except (ValueError, TypeError):
                    reps = 10

                CustomRoutineExercise.objects.create(
                    routine=routine,
                    exercise=exercise,
                    assigned_reps=reps,
                    sort_order=sort_order,
                )
            except Exercise.DoesNotExist:
                pass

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
    context = {
        'exercises': exercises,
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
    try:
        patient = Patient.objects.get(patient_id=request.user)
        if te.task_id.patient_id != patient:
            return JsonResponse({'error': 'Forbidden'}, status=403)
    except Patient.DoesNotExist:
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
