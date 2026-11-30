from django.urls import path
from . import views

urlpatterns = [
    path('', views.dashboard_view, name='dashboard'),
    path('students/', views.students_view, name='students'),
    path('students/import/', views.import_students_csv, name='import_students_csv'),
    path('students/export/', views.export_students_csv, name='export_students_csv'),
    path('groups/', views.groups_view, name='groups'),
    path('campaigns/', views.campaigns_view, name='campaigns'),
    path('campaigns/progress-partial/', views.campaign_progress_partial, name='campaign_progress_partial'),
    path('devices/', views.devices_view, name='devices'),
]