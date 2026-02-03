from django.shortcuts import render, redirect
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import CreateView
from django.urls import reverse_lazy
from django.contrib import messages
from .forms import CustomUserCreationForm, ProfileUpdateForm, PasswordChangeForm
from core.models import User, Therapist, Patient, Exercise, AssignedTask, TaskExercise


# Demo/Trial account credentials
DEMO_THERAPIST_EMAIL = "demo.therapist@posturai.com"
DEMO_PATIENT_EMAIL = "demo.patient@posturai.com"
DEMO_PASSWORD = "PosturAI_Demo_2024!"


def get_or_create_demo_therapist():
    """Get or create a demo therapist account for trial purposes."""
    try:
        user = User.objects.get(email=DEMO_THERAPIST_EMAIL)
    except User.DoesNotExist:
        user = User.objects.create_user(
            email=DEMO_THERAPIST_EMAIL,
            password=DEMO_PASSWORD,
            name="Dr. Demo Therapist",
            user_type="therapist",
            phone_number="+1 (555) 123-4567",
            age=35,
            gender="prefer_not_to_say",
        )
    
    # Always ensure therapist profile exists
    Therapist.objects.get_or_create(
        therapist_id=user,
        defaults={
            'specialization': 'Physical Therapy',
            'experience_years': 10,
            'portfolio': 'Demo therapist account for trial purposes.',
            'verification_status': 'verified',
        }
    )
    return user


def get_or_create_demo_patient():
    """Get or create a demo patient account for trial purposes."""
    # First ensure demo therapist exists
    demo_therapist_user = get_or_create_demo_therapist()
    demo_therapist = Therapist.objects.get(therapist_id=demo_therapist_user)
    
    try:
        user = User.objects.get(email=DEMO_PATIENT_EMAIL)
    except User.DoesNotExist:
        user = User.objects.create_user(
            email=DEMO_PATIENT_EMAIL,
            password=DEMO_PASSWORD,
            name="Demo Patient",
            user_type="patient",
            phone_number="+1 (555) 987-6543",
            age=30,
            gender="prefer_not_to_say",
            height=170,
            weight=70,
        )
    
    # Always ensure patient profile exists and is linked to demo therapist
    patient, created = Patient.objects.get_or_create(
        patient_id=user,
        defaults={
            'therapist_id': demo_therapist,
            'medical_history': 'This is a demo patient account for trial purposes. Feel free to explore!',
        }
    )
    
    # If patient already exists but has no therapist, link them
    if not created and patient.therapist_id is None:
        patient.therapist_id = demo_therapist
        patient.save()
    
    # Create a demo task with exercises if the patient has no tasks
    if not AssignedTask.objects.filter(patient_id=patient).exists():
        exercises = Exercise.objects.all()[:3]  # Get up to 3 exercises
        if exercises:
            task = AssignedTask.objects.create(
                patient_id=patient,
                notes="Welcome to PosturAI! Try these exercises to get started.",
                status='pending'
            )
            for exercise in exercises:
                TaskExercise.objects.create(task_id=task, exercise_id=exercise)
    
    return user


def trial_therapist(request):
    """Log in as a demo therapist for trial purposes."""
    user = get_or_create_demo_therapist()
    login(request, user)
    messages.info(request, "👋 Welcome! You're logged in as a demo therapist. Feel free to explore!")
    return redirect('dashboard')


def trial_patient(request):
    """Log in as a demo patient for trial purposes."""
    user = get_or_create_demo_patient()
    login(request, user)
    messages.info(request, "👋 Welcome! You're logged in as a demo patient. Try performing some exercises!")
    return redirect('dashboard')


class RegisterView(CreateView):
    form_class = CustomUserCreationForm
    template_name = 'accounts/register.html'
    success_url = reverse_lazy('login')

    def form_valid(self, form):
        # Optional: Auto-login after registration
        # user = form.save()
        # login(self.request, user)
        # return redirect(self.success_url)
        return super().form_valid(form)


@login_required
def profile_view(request):
    """View for displaying and editing user profile"""
    user = request.user
    
    if request.method == 'POST':
        if 'update_profile' in request.POST:
            form = ProfileUpdateForm(request.POST, instance=user)
            password_form = PasswordChangeForm()
            
            if form.is_valid():
                form.save()
                messages.success(request, 'Your profile has been updated successfully!')
                return redirect('profile')
            else:
                messages.error(request, 'Please correct the errors below.')
                
        elif 'change_password' in request.POST:
            form = ProfileUpdateForm(instance=user)
            password_form = PasswordChangeForm(request.POST)
            
            if password_form.is_valid():
                if not user.check_password(password_form.cleaned_data['current_password']):
                    messages.error(request, 'Current password is incorrect.')
                else:
                    user.set_password(password_form.cleaned_data['new_password'])
                    user.save()
                    messages.success(request, 'Your password has been changed successfully! Please log in again.')
                    return redirect('login')
            else:
                messages.error(request, 'Please correct the errors below.')
        else:
            form = ProfileUpdateForm(instance=user)
            password_form = PasswordChangeForm()
    else:
        form = ProfileUpdateForm(instance=user)
        password_form = PasswordChangeForm()
    
    context = {
        'form': form,
        'password_form': password_form,
    }
    
    return render(request, 'accounts/profile.html', context)
