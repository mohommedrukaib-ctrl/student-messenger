
from django.contrib import admin
from django.urls import path
from core.api import api
from core import views

urlpatterns = [
    path('admin/', admin.site.urls),

    # Authentication
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),

    # Dashboard & Analytics
    path('', views.dashboard_view, name='dashboard'),
    path('analytics/', views.analytics_view, name='analytics'),

    # Attendance Kiosk
    path('attendance/', views.attendance_view, name='attendance'),
    path('attendance/record/', views.record_attendance, name='record_attendance'),

    # Feature 1: Exam Marks & Report Card Broadcaster
    path('exams/', views.exams_view, name='exams'),
    path('exams/sample-csv/', views.export_exam_sample_csv, name='export_exam_sample_csv'),

    # Feature 2: Monthly Fee Management & Instant Receipts
    path('fees/', views.fees_view, name='fees'),

    # Recurring Schedules
    path('schedules/', views.schedules_view, name='schedules'),

    # SMS Message Templates
    path('templates/', views.templates_view, name='templates'),

    # Inbox & Direct 1-to-1 SMS
    path('inbox/', views.inbox_view, name='inbox'),
    path('inbox/<uuid:student_id>/', views.inbox_view, name='inbox_student'),
    path('inbox/send/', views.send_direct_sms, name='send_direct_sms'),

    # Smart Auto-Reply Bot
    path('autoreply/', views.autoreply_view, name='autoreply'),

    # Students & Groups
    path('students/', views.students_view, name='students'),
    path('students/import/', views.import_students_csv, name='import_students_csv'),
    path('students/export/', views.export_students_csv, name='export_students_csv'),
    path('groups/', views.groups_view, name='groups'),

    # Campaigns & Queue
    path('campaigns/', views.campaigns_view, name='campaigns'),
    path('campaigns/progress-partial/', views.campaign_progress_partial, name='campaign_progress_partial'),
    path('campaigns/<uuid:campaign_id>/jobs/', views.campaign_jobs_modal, name='campaign_jobs_modal'),

    # Devices & Hardware
    path('devices/', views.devices_view, name='devices'),

    # Android API Gateway
    path('api/', api.urls),
]

