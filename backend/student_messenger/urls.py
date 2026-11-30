from django.contrib import admin
from django.urls import path
from core.api import api
from core import views

urlpatterns = [
    path('admin/', admin.site.urls),
    
    # Authentication
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    
    # Dashboard & Pages
    path('', views.dashboard_view, name='dashboard'),
    path('students/', views.students_view, name='students'),
    path('students/import/', views.import_students_csv, name='import_students_csv'),
    path('students/export/', views.export_students_csv, name='export_students_csv'),
    path('groups/', views.groups_view, name='groups'),
    path('campaigns/', views.campaigns_view, name='campaigns'),
    path('campaigns/progress-partial/', views.campaign_progress_partial, name='campaign_progress_partial'),
    path('devices/', views.devices_view, name='devices'),

    # Android API Gateway
    path('api/', api.urls),
]