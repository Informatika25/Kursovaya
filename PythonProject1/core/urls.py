from django.urls import path
from django.contrib.auth import views as auth_views
from . import views

urlpatterns = [
    path('', views.home, name='home'),

    # Авторизация и регистрация
    path('register/', views.register, name='register'),
    path('login/', auth_views.LoginView.as_view(template_name='core/login.html'), name='login'),
    path('logout/', auth_views.LogoutView.as_view(next_page='login'), name='logout'),

    # Предметы и заметки
    path('subject/create/', views.create_subject, name='create_subject'),
    path('subject/<int:subject_id>/delete/', views.delete_subject, name='delete_subject'),
    path('subject/<int:subject_id>/', views.subject_detail, name='subject_detail'),
    path('subject/<int:subject_id>/note/create/', views.create_note, name='create_note'),
    path('note/<int:note_id>/', views.note_detail, name='note_detail'),
    path('note/<int:note_id>/delete/', views.delete_note, name='delete_note'),
    path('schedule/', views.schedule_view, name='schedule'),
    path('note/<int:note_id>/edit/', views.edit_note, name='edit_note'),
    path('profile/', views.profile_view, name='profile'),
    path('subjects/import/', views.import_subjects, name='import_subjects'),
    path('note/<int:note_id>/download/', views.download_note_md, name='download_note_md'),
    path('exams/', views.exams_view, name='exams'),

]