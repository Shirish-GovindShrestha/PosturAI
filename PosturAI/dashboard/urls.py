from django.urls import path
from . import views

urlpatterns = [
    path('', views.index, name='index'),
    path('about/', views.about, name='about'),
    path('contact/', views.contact, name='contact'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('patients/', views.patient_list, name='patient_list'),
    path('patients/<str:patient_id>/', views.patient_detail, name='patient_detail'),
    path('patients/<str:patient_id>/assign/', views.assign_task, name='assign_task'),
    path('patients/<str:patient_id>/add/', views.add_patient, name='add_patient'),
    path('exercises/', views.exercises, name='exercises'),
    path('exercises/<str:exercise_id>/perform/', views.perform_exercise, name='perform_exercise'),
    path('exercises/<str:exercise_id>/perform/<int:task_exercise_id>/', views.perform_exercise, name='perform_exercise_task'),
    path('api/task-exercise/<int:task_exercise_id>/update-reps/', views.update_task_exercise_reps, name='update_task_exercise_reps'),
    path('routines/', views.routine_list, name='routine_list'),
    path('routines/create/', views.create_custom_routine, name='create_custom_routine'),
    path('routines/<str:routine_id>/delete/', views.delete_custom_routine, name='delete_custom_routine'),
    path('api/tts/', views.tts_proxy, name='tts_proxy'),
]
