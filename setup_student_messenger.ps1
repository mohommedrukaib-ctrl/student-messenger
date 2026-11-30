$ErrorActionPreference = "Stop"

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "  STUDENT MESSENGER - FULL AUTO-SETUP SCRIPT (WINDOWS)    " -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

function Write-ProjectFile {
    param(
        [string]$RelativePath,
        [string]$Content
    )
    $FullPath = Join-Path -Path (Get-Location) -ChildPath $RelativePath
    $Dir = Split-Path -Path $FullPath -Parent
    if (-not (Test-Path -Path $Dir)) {
        New-Item -ItemType Directory -Path $Dir -Force | Out-Null
    }
    [System.IO.File]::WriteAllText($FullPath, $Content, [System.Text.UTF8Encoding]::new($false))
    Write-Host "  [CREATED] $RelativePath" -ForegroundColor Green
}

# ---------------------------------------------------------
# 1. BACKEND CONFIGURATION FILES
# ---------------------------------------------------------

Write-ProjectFile "backend/requirements.txt" @'
Django>=5.0,<5.2
django-ninja>=1.3.0
psycopg[binary]>=3.2.0
dj-database-url>=2.2.0
python-dotenv>=1.0.1
whitenoise>=6.7.0
gunicorn>=22.0.0
'@

Write-ProjectFile "backend/.env" @'
SECRET_KEY=django-insecure-student-messenger-secret-key-2025
DEBUG=True
ALLOWED_HOSTS=*

# Database Mode: "local" (Local PostgreSQL), "supabase" (Supabase Cloud PostgreSQL), or "sqlite" (Instant Zero-Install Fallback)
DB_MODE=local

# 1. Local PostgreSQL Settings (Used when DB_MODE=local)
LOCAL_DB_NAME=student_messenger
LOCAL_DB_USER=postgres
LOCAL_DB_PASSWORD=postgres
LOCAL_DB_HOST=127.0.0.1
LOCAL_DB_PORT=5432

# 2. Supabase PostgreSQL Connection URI (Used when DB_MODE=supabase)
SUPABASE_DATABASE_URL=postgresql://postgres:your_supabase_password@db.yourproject.supabase.co:5432/postgres

# 1-Tap Android Pairing Secret
DEVICE_PAIRING_SECRET=SM-2025
'@

Write-ProjectFile "backend/.env.example" @'
SECRET_KEY=django-insecure-student-messenger-secret-key-2025
DEBUG=True
ALLOWED_HOSTS=*
DB_MODE=local
LOCAL_DB_NAME=student_messenger
LOCAL_DB_USER=postgres
LOCAL_DB_PASSWORD=postgres
LOCAL_DB_HOST=127.0.0.1
LOCAL_DB_PORT=5432
SUPABASE_DATABASE_URL=postgresql://postgres:your_supabase_password@db.yourproject.supabase.co:5432/postgres
DEVICE_PAIRING_SECRET=SM-2025
'@

Write-ProjectFile "backend/manage.py" @'
#!/usr/bin/env python
import os
import sys

def main():
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'student_messenger.settings')
    from django.core.management import execute_from_command_line
    execute_from_command_line(sys.argv)

if __name__ == '__main__':
    main()
'@

Write-ProjectFile "backend/student_messenger/__init__.py" @'
'@

Write-ProjectFile "backend/student_messenger/settings.py" @'
import os
from pathlib import Path
import dj_database_url
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.getenv('SECRET_KEY', 'dev-secret-key-change-me')
DEBUG = os.getenv('DEBUG', 'True').lower() in ('true', '1', 'yes')
ALLOWED_HOSTS = [h.strip() for h in os.getenv('ALLOWED_HOSTS', '*').split(',')]

CSRF_TRUSTED_ORIGINS = [
    'http://localhost:8000',
    'http://127.0.0.1:8000',
    'https://*.trycloudflare.com',
    'https://*.ngrok-free.app',
]

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'core',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'student_messenger.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'student_messenger.wsgi.application'

# DUAL-MODE POSTGRESQL CONFIGURATION (LOCAL POSTGRES, SUPABASE POSTGRES, OR SQLITE FALLBACK)
DB_MODE = os.getenv('DB_MODE', 'local').lower()

if DB_MODE == 'supabase':
    DATABASES = {
        'default': dj_database_url.parse(
            os.getenv('SUPABASE_DATABASE_URL', ''),
            conn_max_age=600,
            ssl_require=True,
        )
    }
elif DB_MODE == 'sqlite':
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.postgresql',
            'NAME': os.getenv('LOCAL_DB_NAME', 'student_messenger'),
            'USER': os.getenv('LOCAL_DB_USER', 'postgres'),
            'PASSWORD': os.getenv('LOCAL_DB_PASSWORD', 'postgres'),
            'HOST': os.getenv('LOCAL_DB_HOST', '127.0.0.1'),
            'PORT': os.getenv('LOCAL_DB_PORT', '5432'),
            'CONN_MAX_AGE': 60,
        }
    }

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'Asia/Colombo'
USE_I18N = True
USE_TZ = True

STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
DEVICE_PAIRING_SECRET = os.getenv('DEVICE_PAIRING_SECRET', 'SM-2025')
'@

Write-ProjectFile "backend/student_messenger/urls.py" @'
from django.contrib import admin
from django.urls import path, include
from core.api import api

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/', api.urls),
    path('', include('core.urls')),
]
'@

Write-ProjectFile "backend/student_messenger/wsgi.py" @'
import os
from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'student_messenger.settings')
application = get_wsgi_application()
'@

# ---------------------------------------------------------
# 2. CORE DJANGO APP (MODELS, UTILS, API, VIEWS, TESTS)
# ---------------------------------------------------------

Write-ProjectFile "backend/core/__init__.py" @'
'@

Write-ProjectFile "backend/core/models.py" @'
import uuid
import secrets
from django.db import models
from django.utils import timezone
from datetime import timedelta


class Student(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    full_name = models.CharField(max_length=150, db_index=True)
    phone_e164 = models.CharField(max_length=20, unique=True, db_index=True)
    class_name = models.CharField(max_length=100, blank=True, default='', db_index=True)
    is_active = models.BooleanField(default=True)
    is_opted_out = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['full_name']
        indexes = [
            models.Index(fields=['is_active', 'is_opted_out']),
        ]

    def __str__(self):
        return f"{self.full_name} ({self.phone_e164})"


class Group(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True, default='')
    students = models.ManyToManyField(Student, related_name='groups', blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


def generate_device_token():
    return secrets.token_urlsafe(32)


class Device(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=120)
    device_token = models.CharField(max_length=128, unique=True, default=generate_device_token, db_index=True)
    android_version = models.CharField(max_length=50, blank=True, default='')
    selected_sim_slot = models.IntegerField(default=1)
    sim_cards_json = models.JSONField(default=list, blank=True)
    last_seen = models.DateTimeField(null=True, blank=True)
    is_online = models.BooleanField(default=False)
    send_delay_ms = models.IntegerField(default=2000)
    auto_retry_unknown = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def is_recently_active(self) -> bool:
        if not self.last_seen:
            return False
        return (timezone.now() - self.last_seen) < timedelta(seconds=30)

    def __str__(self):
        return f"{self.name} (SIM {self.selected_sim_slot})"


class Campaign(models.Model):
    STATUS_CHOICES = [
        ('draft', 'Draft'),
        ('running', 'Running'),
        ('paused', 'Paused'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(max_length=200)
    message_template = models.TextField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='running', db_index=True)
    device = models.ForeignKey(Device, on_delete=models.SET_NULL, null=True, blank=True, related_name='campaigns')
    sim_slot = models.IntegerField(default=1)
    total_recipients = models.IntegerField(default=0)
    sent_count = models.IntegerField(default=0)
    failed_count = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    @property
    def progress_percent(self) -> int:
        if self.total_recipients <= 0:
            return 0
        done = self.sent_count + self.failed_count
        return min(100, int((done / self.total_recipients) * 100))

    def __str__(self):
        return f"{self.title} [{self.status}]"


class SendingJob(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('claimed', 'Claimed'),
        ('submitted', 'Submitted'),
        ('delivered', 'Delivered'),
        ('failed', 'Failed'),
        ('unknown', 'Unknown'),
        ('cancelled', 'Cancelled'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name='jobs')
    student = models.ForeignKey(Student, on_delete=models.SET_NULL, null=True, blank=True, related_name='sms_jobs')
    phone_number = models.CharField(max_length=20, db_index=True)
    rendered_message = models.TextField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending', db_index=True)
    retry_count = models.IntegerField(default=0)
    error_message = models.TextField(blank=True, default='')
    claimed_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']
        indexes = [
            models.Index(fields=['status', 'created_at']),
            models.Index(fields=['campaign', 'status']),
        ]

    def __str__(self):
        return f"Job {self.phone_number} [{self.status}]"


class MessageTemplate(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(max_length=120)
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title
'@

Write-ProjectFile "backend/core/utils.py" @'
import re
import socket
import math
from typing import Optional, Dict

GSM7_BASIC = (
    "@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞ\x1bÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?"
    "¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ`¿abcdefghijklmnopqrstuvwxyzäöñüà"
)
GSM7_EXTENDED = "^{}\\[~]|€"

SL_MOBILE_REGEX = re.compile(r'^\+947[01245678]\d{7}$')


def normalize_sri_lankan_phone(raw_phone: str) -> Optional[str]:
    if not raw_phone:
        return None
    cleaned = re.sub(r'[^\d+]', '', str(raw_phone).strip())

    if cleaned.startswith('0094'):
        cleaned = '+94' + cleaned[4:]
    elif cleaned.startswith('94') and len(cleaned) == 11:
        cleaned = '+' + cleaned
    elif cleaned.startswith('0') and len(cleaned) == 10:
        cleaned = '+94' + cleaned[1:]
    elif len(cleaned) == 9 and cleaned.startswith('7'):
        cleaned = '+94' + cleaned

    if SL_MOBILE_REGEX.match(cleaned):
        return cleaned
    return None


def estimate_sms_segments(text: str) -> Dict[str, int | str]:
    if not text:
        return {"encoding": "GSM-7", "length": 0, "segments": 0, "per_segment": 160}

    is_gsm7 = True
    gsm_len = 0
    for ch in text:
        if ch in GSM7_BASIC:
            gsm_len += 1
        elif ch in GSM7_EXTENDED:
            gsm_len += 2
        else:
            is_gsm7 = False
            break

    if is_gsm7:
        if gsm_len <= 160:
            segments = 1
            per_seg = 160
        else:
            segments = math.ceil(gsm_len / 153)
            per_seg = 153
        return {"encoding": "GSM-7", "length": gsm_len, "segments": segments, "per_segment": per_seg}
    else:
        u_len = len(text)
        if u_len <= 70:
            segments = 1
            per_seg = 70
        else:
            segments = math.ceil(u_len / 67)
            per_seg = 67
        return {"encoding": "UNICODE", "length": u_len, "segments": segments, "per_segment": per_seg}


def render_personalized_message(template: str, student_name: str, class_name: str = "") -> str:
    msg = template.replace("{{student_name}}", student_name or "Student")
    msg = msg.replace("{{first_name}}", (student_name.split()[0] if student_name else "Student"))
    msg = msg.replace("{{class_name}}", class_name or "")
    return msg.strip()


def get_local_lan_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('8.8.8.8', 80))
        ip = s.getsockname()[0]
    except Exception:
        ip = '127.0.0.1'
    finally:
        s.close()
    return ip
'@

Write-ProjectFile "backend/core/admin.py" @'
from django.contrib import admin
from .models import Student, Group, Device, Campaign, SendingJob, MessageTemplate

@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'phone_e164', 'class_name', 'is_active', 'is_opted_out', 'created_at')
    search_fields = ('full_name', 'phone_e164', 'class_name')
    list_filter = ('class_name', 'is_active', 'is_opted_out')

@admin.register(Group)
class GroupAdmin(admin.ModelAdmin):
    list_display = ('name', 'description', 'created_at')
    filter_horizontal = ('students',)

@admin.register(Device)
class DeviceAdmin(admin.ModelAdmin):
    list_display = ('name', 'android_version', 'selected_sim_slot', 'last_seen', 'send_delay_ms', 'auto_retry_unknown')
    readonly_fields = ('device_token',)

@admin.register(Campaign)
class CampaignAdmin(admin.ModelAdmin):
    list_display = ('title', 'status', 'device', 'sim_slot', 'total_recipients', 'sent_count', 'failed_count', 'created_at')
    list_filter = ('status',)

@admin.register(SendingJob)
class SendingJobAdmin(admin.ModelAdmin):
    list_display = ('phone_number', 'campaign', 'status', 'retry_count', 'claimed_at', 'completed_at')
    list_filter = ('status', 'campaign')
    search_fields = ('phone_number', 'rendered_message')

@admin.register(MessageTemplate)
class MessageTemplateAdmin(admin.ModelAdmin):
    list_display = ('title', 'created_at')
'@

Write-ProjectFile "backend/core/api.py" @'
from typing import List, Optional
from datetime import timedelta
from uuid import UUID
from django.conf import settings
from django.db import transaction
from django.db.models import F, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from ninja import NinjaAPI, Schema
from ninja.security import HttpBearer
from ninja.errors import HttpError
from .models import Device, Campaign, SendingJob

api = NinjaAPI(title="Student Messenger API", version="1.0.0")


class DeviceAuth(HttpBearer):
    def authenticate(self, request, token: str) -> Optional[Device]:
        device = Device.objects.filter(device_token=token).first()
        if device:
            device.last_seen = timezone.now()
            device.is_online = True
            device.save(update_fields=['last_seen', 'is_online'])
            return device
        return None


device_auth = DeviceAuth()


class SimCardSchema(Schema):
    slotIndex: int
    subscriptionId: int
    carrierName: str
    number: Optional[str] = ""


class RegisterDeviceIn(Schema):
    name: str
    android_version: str
    pairing_secret: Optional[str] = "SM-2025"
    existing_token: Optional[str] = None
    sim_cards: List[SimCardSchema] = []


class RegisterDeviceOut(Schema):
    device_id: UUID
    name: str
    device_token: str
    selected_sim_slot: int
    send_delay_ms: int


class HeartbeatIn(Schema):
    selected_sim_slot: Optional[int] = None
    sim_cards: List[SimCardSchema] = []


class HeartbeatOut(Schema):
    status: str
    pending_jobs_count: int
    send_delay_ms: int
    selected_sim_slot: int


class ClaimJobsIn(Schema):
    batch_size: int = 3
    sim_slot: Optional[int] = None


class JobItemOut(Schema):
    job_id: UUID
    campaign_id: UUID
    student_name: str
    phone_number: str
    message: str
    sim_slot: int
    send_delay_ms: int


class ClaimJobsOut(Schema):
    jobs: List[JobItemOut]


class JobResultIn(Schema):
    status: str
    error_message: Optional[str] = ""


@api.post("/device/register", response=RegisterDeviceOut)
def register_device(request, payload: RegisterDeviceIn):
    if payload.existing_token:
        existing = Device.objects.filter(device_token=payload.existing_token).first()
        if existing:
            existing.name = payload.name
            existing.android_version = payload.android_version
            existing.sim_cards_json = [s.dict() for s in payload.sim_cards]
            existing.last_seen = timezone.now()
            existing.is_online = True
            existing.save()
            return RegisterDeviceOut(
                device_id=existing.id,
                name=existing.name,
                device_token=existing.device_token,
                selected_sim_slot=existing.selected_sim_slot,
                send_delay_ms=existing.send_delay_ms,
            )

    expected_secret = getattr(settings, 'DEVICE_PAIRING_SECRET', 'SM-2025')
    if payload.pairing_secret and payload.pairing_secret != expected_secret:
        raise HttpError(403, "Invalid pairing secret code.")

    device = Device.objects.create(
        name=payload.name,
        android_version=payload.android_version,
        sim_cards_json=[s.dict() for s in payload.sim_cards],
        last_seen=timezone.now(),
        is_online=True,
    )
    return RegisterDeviceOut(
        device_id=device.id,
        name=device.name,
        device_token=device.device_token,
        selected_sim_slot=device.selected_sim_slot,
        send_delay_ms=device.send_delay_ms,
    )


@api.post("/device/heartbeat", auth=device_auth, response=HeartbeatOut)
def device_heartbeat(request, payload: HeartbeatIn):
    device: Device = request.auth
    if payload.sim_cards:
        device.sim_cards_json = [s.dict() for s in payload.sim_cards]
    if payload.selected_sim_slot is not None:
        device.selected_sim_slot = payload.selected_sim_slot
    device.last_seen = timezone.now()
    device.is_online = True
    device.save()

    pending_count = SendingJob.objects.filter(
        status='pending',
        campaign__status='running'
    ).filter(
        Q(campaign__device=device) | Q(campaign__device__isnull=True)
    ).count()

    return HeartbeatOut(
        status="ok",
        pending_jobs_count=pending_count,
        send_delay_ms=device.send_delay_ms,
        selected_sim_slot=device.selected_sim_slot,
    )


@api.post("/device/jobs/claim", auth=device_auth, response=ClaimJobsOut)
def claim_jobs(request, payload: ClaimJobsIn):
    device: Device = request.auth
    batch_size = max(1, min(payload.batch_size, 5))

    with transaction.atomic():
        if device.auto_retry_unknown:
            stale_cutoff = timezone.now() - timedelta(minutes=2)
            SendingJob.objects.filter(
                status='claimed',
                claimed_at__lt=stale_cutoff,
                retry_count__lt=2,
                campaign__status='running'
            ).update(
                status='pending',
                claimed_at=None,
                retry_count=F('retry_count') + 1
            )

        jobs_qs = (
            SendingJob.objects
            .select_for_update(skip_locked=True)
            .select_related('campaign', 'student')
            .filter(
                status='pending',
                campaign__status='running',
            )
            .filter(Q(campaign__device=device) | Q(campaign__device__isnull=True))
            .order_by('created_at')[:batch_size]
        )

        claimed_jobs = list(jobs_qs)
        now = timezone.now()
        result_items: List[JobItemOut] = []

        for job in claimed_jobs:
            job.status = 'claimed'
            job.claimed_at = now
            job.save(update_fields=['status', 'claimed_at'])

            result_items.append(
                JobItemOut(
                    job_id=job.id,
                    campaign_id=job.campaign.id,
                    student_name=job.student.full_name if job.student else "Recipient",
                    phone_number=job.phone_number,
                    message=job.rendered_message,
                    sim_slot=job.campaign.sim_slot or device.selected_sim_slot,
                    send_delay_ms=device.send_delay_ms,
                )
            )

    return ClaimJobsOut(jobs=result_items)


@api.post("/device/jobs/{job_id}/result", auth=device_auth)
def report_job_result(request, job_id: UUID, payload: JobResultIn):
    valid_statuses = {'submitted', 'delivered', 'failed', 'unknown'}
    if payload.status not in valid_statuses:
        raise HttpError(400, f"Invalid status. Must be one of {valid_statuses}")

    with transaction.atomic():
        job = get_object_or_404(SendingJob.objects.select_for_update(), id=job_id)
        previous_status = job.status

        if previous_status in ('submitted', 'delivered') and payload.status == 'delivered':
            job.status = 'delivered'
            job.save(update_fields=['status'])
            return {"ok": True, "job_id": str(job.id), "status": job.status}

        job.status = payload.status
        job.error_message = payload.error_message or ""
        job.completed_at = timezone.now()
        job.save(update_fields=['status', 'error_message', 'completed_at'])

        campaign = Campaign.objects.select_for_update().get(id=job.campaign_id)
        if previous_status not in ('submitted', 'delivered', 'failed'):
            if payload.status in ('submitted', 'delivered'):
                campaign.sent_count = F('sent_count') + 1
            elif payload.status == 'failed':
                campaign.failed_count = F('failed_count') + 1
            campaign.save(update_fields=['sent_count', 'failed_count'])

        remaining = SendingJob.objects.filter(
            campaign_id=campaign.id,
            status__in=['pending', 'claimed']
        ).exists()
        if not remaining and campaign.status == 'running':
            campaign.status = 'completed'
            campaign.save(update_fields=['status'])

    return {"ok": True, "job_id": str(job.id), "status": job.status}
'@

Write-ProjectFile "backend/core/views.py" @'
import csv
import io
from django.conf import settings
from django.contrib import messages
from django.db import transaction
from django.db.models import Q, Count
from django.http import HttpResponse
from django.shortcuts import render, redirect, get_object_or_404
from .models import Student, Group, Device, Campaign, SendingJob, MessageTemplate
from .utils import (
    normalize_sri_lankan_phone,
    render_personalized_message,
    get_local_lan_ip,
)


def dashboard_view(request):
    total_students = Student.objects.filter(is_active=True, is_opted_out=False).count()
    total_groups = Group.objects.count()
    devices = Device.objects.all()
    recent_campaigns = Campaign.objects.select_related('device')[:6]
    groups = Group.objects.all()

    job_stats = SendingJob.objects.values('status').annotate(count=Count('id'))
    stats_map = {item['status']: item['count'] for item in job_stats}

    context = {
        'total_students': total_students,
        'total_groups': total_groups,
        'devices': devices,
        'groups': groups,
        'recent_campaigns': recent_campaigns,
        'sent_jobs': stats_map.get('submitted', 0) + stats_map.get('delivered', 0),
        'pending_jobs': stats_map.get('pending', 0) + stats_map.get('claimed', 0),
        'failed_jobs': stats_map.get('failed', 0),
        'local_ip': get_local_lan_ip(),
        'db_mode': getattr(settings, 'DB_MODE', 'local').upper(),
    }
    return render(request, 'core/dashboard.html', context)


def students_view(request):
    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'add_student':
            full_name = request.POST.get('full_name', '').strip()
            raw_phone = request.POST.get('phone', '').strip()
            class_name = request.POST.get('class_name', '').strip()
            group_id = request.POST.get('group_id', '')

            phone_e164 = normalize_sri_lankan_phone(raw_phone)
            if not phone_e164:
                messages.error(request, f"Invalid Sri Lankan mobile number: '{raw_phone}'. Use 07XXXXXXXX or +947XXXXXXXX.")
            else:
                student, created = Student.objects.update_or_create(
                    phone_e164=phone_e164,
                    defaults={'full_name': full_name, 'class_name': class_name, 'is_active': True}
                )
                if group_id:
                    grp = Group.objects.filter(id=group_id).first()
                    if grp:
                        grp.students.add(student)
                messages.success(request, f"Student {student.full_name} ({student.phone_e164}) {'added' if created else 'updated'}.")
            return redirect('students')

        elif action == 'toggle_opt_out':
            student = get_object_or_404(Student, id=request.POST.get('student_id'))
            student.is_opted_out = not student.is_opted_out
            student.save(update_fields=['is_opted_out'])
            messages.info(request, f"Updated opt-out status for {student.full_name}.")
            return redirect('students')

        elif action == 'delete_student':
            Student.objects.filter(id=request.POST.get('student_id')).delete()
            messages.success(request, "Student deleted.")
            return redirect('students')

    q = request.GET.get('q', '').strip()
    class_filter = request.GET.get('class_name', '').strip()
    students_qs = Student.objects.prefetch_related('groups').all()
    if q:
        students_qs = students_qs.filter(
            Q(full_name__icontains=q) | Q(phone_e164__icontains=q) | Q(class_name__icontains=q)
        )
    if class_filter:
        students_qs = students_qs.filter(class_name__iexact=class_filter)

    classes = Student.objects.exclude(class_name='').values_list('class_name', flat=True).distinct()
    groups = Group.objects.all()

    return render(request, 'core/students.html', {
        'students': students_qs[:300],
        'classes': classes,
        'groups': groups,
        'q': q,
        'class_filter': class_filter,
        'local_ip': get_local_lan_ip(),
    })


def import_students_csv(request):
    if request.method == 'POST' and request.FILES.get('csv_file'):
        csv_file = request.FILES['csv_file']
        target_group_id = request.POST.get('group_id', '')
        decoded = csv_file.read().decode('utf-8-sig', errors='ignore')
        reader = csv.DictReader(io.StringIO(decoded))

        added = 0
        skipped = 0
        target_group = Group.objects.filter(id=target_group_id).first() if target_group_id else None

        for row in reader:
            name = (row.get('full_name') or row.get('name') or row.get('Name') or row.get('student_name') or '').strip()
            raw_phone = (row.get('phone') or row.get('phone_number') or row.get('Phone') or row.get('mobile') or '').strip()
            cls_name = (row.get('class_name') or row.get('class') or row.get('Class') or '').strip()

            phone_e164 = normalize_sri_lankan_phone(raw_phone)
            if not name or not phone_e164:
                skipped += 1
                continue

            student, _ = Student.objects.update_or_create(
                phone_e164=phone_e164,
                defaults={'full_name': name, 'class_name': cls_name}
            )
            if target_group:
                target_group.students.add(student)
            if cls_name:
                cls_group, _ = Group.objects.get_or_create(name=cls_name)
                cls_group.students.add(student)
            added += 1

        messages.success(request, f"CSV Import Complete: {added} students imported/updated, {skipped} invalid rows skipped.")
    return redirect('students')


def export_students_csv(request):
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="students_export.csv"'
    writer = csv.writer(response)
    writer.writerow(['full_name', 'phone', 'class_name', 'is_active', 'is_opted_out'])
    for s in Student.objects.all():
        writer.writerow([s.full_name, s.phone_e164, s.class_name, s.is_active, s.is_opted_out])
    return response


def groups_view(request):
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'create_group':
            name = request.POST.get('name', '').strip()
            description = request.POST.get('description', '').strip()
            student_ids = request.POST.getlist('student_ids')
            if name:
                group, _ = Group.objects.get_or_create(name=name, defaults={'description': description})
                if student_ids:
                    group.students.add(*student_ids)
                messages.success(request, f"Group '{group.name}' saved.")
        elif action == 'delete_group':
            Group.objects.filter(id=request.POST.get('group_id')).delete()
            messages.success(request, "Group deleted.")
        return redirect('groups')

    groups = Group.objects.annotate(member_count=Count('students')).all()
    students = Student.objects.filter(is_active=True, is_opted_out=False)
    return render(request, 'core/groups.html', {
        'groups': groups,
        'students': students,
        'local_ip': get_local_lan_ip(),
    })


def campaigns_view(request):
    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'launch_campaign':
            title = request.POST.get('title', '').strip() or "Instant SMS Broadcast"
            message_template = request.POST.get('message_template', '').strip()
            device_id = request.POST.get('device_id') or None
            sim_slot = int(request.POST.get('sim_slot', 1))
            group_ids = request.POST.getlist('group_ids')
            student_ids = request.POST.getlist('student_ids')
            send_all = request.POST.get('send_all') == '1'

            if not message_template:
                messages.error(request, "Message content cannot be empty.")
                return redirect('campaigns')

            recipients_qs = Student.objects.filter(is_active=True, is_opted_out=False)
            if not send_all:
                q_filter = Q(pk__in=[])
                if group_ids:
                    q_filter |= Q(groups__id__in=group_ids)
                if student_ids:
                    q_filter |= Q(id__in=student_ids)
                recipients_qs = recipients_qs.filter(q_filter).distinct()

            recipients = list(recipients_qs)
            if not recipients:
                messages.error(request, "No active, non-opted-out students matched your selection.")
                return redirect('campaigns')

            device = Device.objects.filter(id=device_id).first() if device_id else Device.objects.first()

            with transaction.atomic():
                campaign = Campaign.objects.create(
                    title=title,
                    message_template=message_template,
                    status='running',
                    device=device,
                    sim_slot=sim_slot,
                    total_recipients=len(recipients),
                )
                jobs_to_create = []
                seen_phones = set()
                for student in recipients:
                    if student.phone_e164 in seen_phones:
                        continue
                    seen_phones.add(student.phone_e164)
                    rendered = render_personalized_message(
                        message_template,
                        student.full_name,
                        student.class_name,
                    )
                    jobs_to_create.append(
                        SendingJob(
                            campaign=campaign,
                            student=student,
                            phone_number=student.phone_e164,
                            rendered_message=rendered,
                            status='pending',
                        )
                    )
                SendingJob.objects.bulk_create(jobs_to_create)
                campaign.total_recipients = len(jobs_to_create)
                campaign.save(update_fields=['total_recipients'])

            messages.success(
                request,
                f"Campaign '{campaign.title}' launched with {len(jobs_to_create)} SMS jobs queued!"
            )
            return redirect('campaigns')

        elif action in ('pause', 'resume', 'cancel', 'retry_failed'):
            campaign = get_object_or_404(Campaign, id=request.POST.get('campaign_id'))
            if action == 'pause':
                campaign.status = 'paused'
                campaign.save(update_fields=['status'])
            elif action == 'resume':
                campaign.status = 'running'
                campaign.save(update_fields=['status'])
            elif action == 'cancel':
                campaign.status = 'cancelled'
                campaign.save(update_fields=['status'])
                campaign.jobs.filter(status__in=['pending', 'claimed']).update(status='cancelled')
            elif action == 'retry_failed':
                requeued = campaign.jobs.filter(status__in=['failed', 'unknown', 'claimed']).update(
                    status='pending',
                    claimed_at=None,
                )
                campaign.status = 'running'
                campaign.failed_count = 0
                campaign.save(update_fields=['status', 'failed_count'])
                messages.info(request, f"Re-queued {requeued} jobs for sending.")
            return redirect('campaigns')

    campaigns = Campaign.objects.select_related('device').prefetch_related('jobs')[:25]
    groups = Group.objects.annotate(member_count=Count('students')).all()
    students = Student.objects.filter(is_active=True, is_opted_out=False)
    devices = Device.objects.all()
    templates = MessageTemplate.objects.all()

    return render(request, 'core/campaigns.html', {
        'campaigns': campaigns,
        'groups': groups,
        'students': students,
        'devices': devices,
        'templates': templates,
        'preselected_group': request.GET.get('group_id', ''),
        'local_ip': get_local_lan_ip(),
    })


def campaign_progress_partial(request):
    campaigns = Campaign.objects.select_related('device').all()[:15]
    return render(request, 'core/partials/campaign_progress.html', {'campaigns': campaigns})


def devices_view(request):
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'update_device':
            device = get_object_or_404(Device, id=request.POST.get('device_id'))
            device.selected_sim_slot = int(request.POST.get('selected_sim_slot', 1))
            device.send_delay_ms = max(500, int(request.POST.get('send_delay_ms', 2000)))
            device.auto_retry_unknown = request.POST.get('auto_retry_unknown') == 'on'
            device.save()
            messages.success(request, f"Updated settings for '{device.name}'.")
        elif action == 'delete_device':
            Device.objects.filter(id=request.POST.get('device_id')).delete()
            messages.info(request, "Device removed.")
        return redirect('devices')

    devices = Device.objects.all()
    return render(request, 'core/devices.html', {
        'devices': devices,
        'local_ip': get_local_lan_ip(),
        'pairing_secret': getattr(settings, 'DEVICE_PAIRING_SECRET', 'SM-2025'),
    })
'@

Write-ProjectFile "backend/core/urls.py" @'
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
'@

Write-ProjectFile "backend/core/tests.py" @'
from django.test import TestCase, Client
from .models import Student, Device, Campaign, SendingJob
from .utils import normalize_sri_lankan_phone, estimate_sms_segments, render_personalized_message


class StudentMessengerTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.device = Device.objects.create(name="Test Android", selected_sim_slot=1)
        self.student = Student.objects.create(
            full_name="Kasun Perera",
            phone_e164="+94771234567",
            class_name="2026 Physics"
        )

    def test_sri_lankan_phone_normalization(self):
        self.assertEqual(normalize_sri_lankan_phone("0771234567"), "+94771234567")
        self.assertEqual(normalize_sri_lankan_phone("771234567"), "+94771234567")
        self.assertEqual(normalize_sri_lankan_phone("071-987-6543"), "+94719876543")
        self.assertEqual(normalize_sri_lankan_phone("+94701112223"), "+94701112223")
        self.assertIsNone(normalize_sri_lankan_phone("0112345678"))
        self.assertIsNone(normalize_sri_lankan_phone("invalid"))

    def test_sms_segment_calculation_gsm7_and_unicode(self):
        gsm = estimate_sms_segments("Hello Kasun, class starts at 3PM.")
        self.assertEqual(gsm["encoding"], "GSM-7")
        self.assertEqual(gsm["segments"], 1)

        sinhala = estimate_sms_segments("ආයුබෝවන් කසුන්, අද පන්තිය පැවැත්වේ.")
        self.assertEqual(sinhala["encoding"], "UNICODE")
        self.assertEqual(sinhala["segments"], 1)

    def test_atomic_job_claiming_and_result_reporting(self):
        campaign = Campaign.objects.create(
            title="Test Run",
            message_template="Hi {{student_name}}",
            status="running",
            device=self.device,
            total_recipients=1,
        )
        job = SendingJob.objects.create(
            campaign=campaign,
            student=self.student,
            phone_number=self.student.phone_e164,
            rendered_message=render_personalized_message("Hi {{student_name}}", self.student.full_name),
            status="pending",
        )

        headers = {"HTTP_AUTHORIZATION": f"Bearer {self.device.device_token}"}
        res = self.client.post(
            "/api/device/jobs/claim",
            data='{"batch_size": 2}',
            content_type="application/json",
            **headers
        )
        self.assertEqual(res.status_code, 200)
        claimed_list = res.json()["jobs"]
        self.assertEqual(len(claimed_list), 1)
        self.assertEqual(claimed_list[0]["message"], "Hi Kasun Perera")

        res2 = self.client.post(
            "/api/device/jobs/claim",
            data='{"batch_size": 2}',
            content_type="application/json",
            **headers
        )
        self.assertEqual(len(res2.json()["jobs"]), 0)

        res3 = self.client.post(
            f"/api/device/jobs/{job.id}/result",
            data='{"status": "submitted", "error_message": ""}',
            content_type="application/json",
            **headers
        )
        self.assertEqual(res3.status_code, 200)
        campaign.refresh_from_db()
        self.assertEqual(campaign.sent_count, 1)
        self.assertEqual(campaign.status, "completed")
'@

# ---------------------------------------------------------
# 3. WEB DASHBOARD TEMPLATES
# ---------------------------------------------------------

Write-ProjectFile "backend/core/templates/core/base.html" @'
<!DOCTYPE html>
<html lang="en" class="dark">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Student Messenger – Fast SMS Control Center</title>
  <script src="https://cdn.tailwindcss.com"></script>
  <script src="https://unpkg.com/htmx.org@1.9.12"></script>
  <script defer src="https://unpkg.com/alpinejs@3.x.x/dist/cdn.min.js"></script>
</head>
<body class="bg-slate-950 text-slate-100 min-h-screen flex flex-col md:flex-row">
  <aside class="w-full md:w-64 bg-slate-900 border-b md:border-b-0 md:border-r border-slate-800 p-5 flex flex-col justify-between">
    <div>
      <div class="flex items-center gap-3 mb-8">
        <div class="w-9 h-9 rounded-lg bg-emerald-500 flex items-center justify-center font-bold text-slate-950 text-lg">SM</div>
        <div>
          <h1 class="font-bold text-base leading-tight">Student Messenger</h1>
          <span class="text-xs text-emerald-400 font-mono">Rs. 0 Direct SIM Engine</span>
        </div>
      </div>

      <nav class="space-y-1.5">
        <a href="{% url 'dashboard' %}" class="flex items-center gap-3 px-3.5 py-2.5 rounded-lg text-sm font-medium {% if request.resolver_match.url_name == 'dashboard' %}bg-emerald-500/15 text-emerald-400 border border-emerald-500/30{% else %}text-slate-300 hover:bg-slate-800{% endif %}">
          <span>⚡</span> Dashboard & Quick Send
        </a>
        <a href="{% url 'students' %}" class="flex items-center gap-3 px-3.5 py-2.5 rounded-lg text-sm font-medium {% if request.resolver_match.url_name == 'students' %}bg-emerald-500/15 text-emerald-400 border border-emerald-500/30{% else %}text-slate-300 hover:bg-slate-800{% endif %}">
          <span>🎓</span> Students & CSV
        </a>
        <a href="{% url 'groups' %}" class="flex items-center gap-3 px-3.5 py-2.5 rounded-lg text-sm font-medium {% if request.resolver_match.url_name == 'groups' %}bg-emerald-500/15 text-emerald-400 border border-emerald-500/30{% else %}text-slate-300 hover:bg-slate-800{% endif %}">
          <span>👥</span> Classes / Groups
        </a>
        <a href="{% url 'campaigns' %}" class="flex items-center gap-3 px-3.5 py-2.5 rounded-lg text-sm font-medium {% if request.resolver_match.url_name == 'campaigns' %}bg-emerald-500/15 text-emerald-400 border border-emerald-500/30{% else %}text-slate-300 hover:bg-slate-800{% endif %}">
          <span>📨</span> Composer & Queue
        </a>
        <a href="{% url 'devices' %}" class="flex items-center gap-3 px-3.5 py-2.5 rounded-lg text-sm font-medium {% if request.resolver_match.url_name == 'devices' %}bg-emerald-500/15 text-emerald-400 border border-emerald-500/30{% else %}text-slate-300 hover:bg-slate-800{% endif %}">
          <span>📱</span> Android Phone Setup
        </a>
      </nav>
    </div>

    <div class="mt-8 pt-4 border-t border-slate-800 text-xs text-slate-400 space-y-1">
      <div>LAN URL: <code class="text-emerald-400">http://{{ local_ip|default:"127.0.0.1" }}:8000</code></div>
      <div>Admin Panel: <a href="/admin/" class="underline hover:text-white">/admin</a></div>
    </div>
  </aside>

  <main class="flex-1 p-6 md:p-8 overflow-y-auto">
    {% if messages %}
      <div class="mb-6 space-y-2">
        {% for message in messages %}
          <div class="px-4 py-3 rounded-lg border text-sm font-medium {% if message.tags == 'error' %}bg-red-950/60 border-red-700 text-red-200{% else %}bg-emerald-950/60 border-emerald-700 text-emerald-200{% endif %}">
            {{ message }}
          </div>
        {% endfor %}
      </div>
    {% endif %}

    {% block content %}{% endblock %}
  </main>
</body>
</html>
'@

Write-ProjectFile "backend/core/templates/core/dashboard.html" @'
{% extends "core/base.html" %}
{% block content %}
<div class="flex flex-col md:flex-row md:items-center justify-between gap-4 mb-8">
  <div>
    <h2 class="text-2xl font-bold">Control Center Dashboard</h2>
    <p class="text-slate-400 text-sm">Database Mode: <span class="text-emerald-400 font-semibold">{{ db_mode }}</span> | PC LAN IP: <code class="bg-slate-800 px-2 py-0.5 rounded text-emerald-300">http://{{ local_ip }}:8000</code></p>
  </div>
  <div class="flex gap-3">
    <a href="{% url 'students' %}" class="px-4 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-sm font-medium">+ Import CSV</a>
    <a href="{% url 'campaigns' %}" class="px-4 py-2 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-slate-950 text-sm font-bold">⚡ New Campaign</a>
  </div>
</div>

<div class="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
  <div class="bg-slate-900 border border-slate-800 rounded-xl p-5">
    <span class="text-xs uppercase tracking-wider text-slate-400">Active Students</span>
    <p class="text-3xl font-bold mt-1 text-white">{{ total_students }}</p>
  </div>
  <div class="bg-slate-900 border border-slate-800 rounded-xl p-5">
    <span class="text-xs uppercase tracking-wider text-slate-400">Sent / Delivered</span>
    <p class="text-3xl font-bold mt-1 text-emerald-400">{{ sent_jobs }}</p>
  </div>
  <div class="bg-slate-900 border border-slate-800 rounded-xl p-5">
    <span class="text-xs uppercase tracking-wider text-slate-400">In Queue (Pending)</span>
    <p class="text-3xl font-bold mt-1 text-amber-400">{{ pending_jobs }}</p>
  </div>
  <div class="bg-slate-900 border border-slate-800 rounded-xl p-5">
    <span class="text-xs uppercase tracking-wider text-slate-400">Failed SMS</span>
    <p class="text-3xl font-bold mt-1 text-rose-400">{{ failed_jobs }}</p>
  </div>
</div>

<div class="grid grid-cols-1 lg:grid-cols-3 gap-6">
  <div class="lg:col-span-2 bg-slate-900 border border-slate-800 rounded-xl p-6">
    <h3 class="text-lg font-bold mb-1">⚡ 1-Click Instant Broadcast</h3>
    <p class="text-xs text-slate-400 mb-4">Personalize with <code class="text-emerald-400">&#123;&#123;student_name&#125;&#125;</code> and <code class="text-emerald-400">&#123;&#123;class_name&#125;&#125;</code>. Sends immediately via your Android phone.</p>

    <form method="post" action="{% url 'campaigns' %}" class="space-y-4">
      {% csrf_token %}
      <input type="hidden" name="action" value="launch_campaign" />
      <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div>
          <label class="block text-xs text-slate-400 mb-1">Broadcast Title</label>
          <input type="text" name="title" placeholder="e.g. Class Reminder Today" required class="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm" />
        </div>
        <div>
          <label class="block text-xs text-slate-400 mb-1">Select Class / Group</label>
          <select name="group_ids" class="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm">
            {% for g in groups %}
              <option value="{{ g.id }}">{{ g.name }} ({{ g.students.count }} students)</option>
            {% empty %}
              <option value="">No groups yet - check "Send to ALL Students" below</option>
            {% endfor %}
          </select>
        </div>
      </div>

      <div class="flex items-center gap-2">
        <input type="checkbox" id="send_all_dash" name="send_all" value="1" class="rounded bg-slate-950 border-slate-700" />
        <label for="send_all_dash" class="text-xs text-slate-300">Send to ALL active students ({{ total_students }})</label>
      </div>

      <div>
        <label class="block text-xs text-slate-400 mb-1">Message Template (English / Sinhala / Tamil supported)</label>
        <textarea name="message_template" rows="3" required placeholder="Hi &#123;&#123;student_name&#125;&#125;, reminder that &#123;&#123;class_name&#125;&#125; starts at 3:30 PM today." class="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm"></textarea>
      </div>

      <div class="flex items-center justify-between pt-2">
        <div class="flex items-center gap-3">
          <label class="text-xs text-slate-400">SIM Slot:</label>
          <select name="sim_slot" class="bg-slate-950 border border-slate-800 rounded-lg px-3 py-1.5 text-xs">
            <option value="1">SIM 1</option>
            <option value="2">SIM 2</option>
          </select>
        </div>
        <button type="submit" class="px-5 py-2.5 bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-bold rounded-lg text-sm">
          🚀 Send Now (No Manual Approval)
        </button>
      </div>
    </form>
  </div>

  <div class="bg-slate-900 border border-slate-800 rounded-xl p-6">
    <div class="flex items-center justify-between mb-4">
      <h3 class="text-lg font-bold">📱 Android Gateways</h3>
      <a href="{% url 'devices' %}" class="text-xs text-emerald-400 hover:underline">Configure</a>
    </div>
    <div class="space-y-3">
      {% for d in devices %}
        <div class="p-3.5 rounded-lg bg-slate-950 border border-slate-800 flex items-center justify-between">
          <div>
            <p class="font-semibold text-sm">{{ d.name }}</p>
            <p class="text-xs text-slate-400">SIM {{ d.selected_sim_slot }} • Delay {{ d.send_delay_ms }}ms</p>
            <p class="text-[11px] text-slate-500">Last seen: {{ d.last_seen|default:"Never" }}</p>
          </div>
          {% if d.is_recently_active %}
            <span class="px-2.5 py-1 text-xs rounded-full bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">ONLINE</span>
          {% else %}
            <span class="px-2.5 py-1 text-xs rounded-full bg-slate-800 text-slate-400">IDLE</span>
          {% endif %}
        </div>
      {% empty %}
        <div class="text-sm text-slate-400 bg-slate-950 p-4 rounded-lg border border-slate-800">
          No Android phone paired yet. Open the Android app, enter <code class="text-emerald-400">http://{{ local_ip }}:8000</code> and tap <b>1-Tap Pair Device</b>.
        </div>
      {% endfor %}
    </div>
  </div>
</div>
{% endblock %}
'@

Write-ProjectFile "backend/core/templates/core/students.html" @'
{% extends "core/base.html" %}
{% block content %}
<div class="flex flex-col md:flex-row md:items-center justify-between gap-4 mb-6">
  <div>
    <h2 class="text-2xl font-bold">Students & Sri Lankan Phone Directory</h2>
    <p class="text-sm text-slate-400">Automatically normalizes <code class="text-emerald-400">0771234567</code> to <code class="text-emerald-400">+94771234567</code> and skips duplicates.</p>
  </div>
  <div class="flex gap-3">
    <a href="{% url 'export_students_csv' %}" class="px-4 py-2 bg-slate-800 hover:bg-slate-700 rounded-lg text-sm font-medium">⬇ Export CSV</a>
  </div>
</div>

<div class="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-8">
  <form method="post" class="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-3">
    {% csrf_token %}
    <input type="hidden" name="action" value="add_student" />
    <h3 class="font-bold text-sm text-emerald-400 uppercase tracking-wider">+ Quick Add Student</h3>
    <input type="text" name="full_name" placeholder="Student Full Name" required class="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm" />
    <input type="text" name="phone" placeholder="Phone (0771234567 or +9477...)" required class="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm" />
    <div class="grid grid-cols-2 gap-2">
      <input type="text" name="class_name" placeholder="Class (e.g. 2026 A/L)" class="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm" />
      <select name="group_id" class="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm">
        <option value="">Optional Group...</option>
        {% for g in groups %}
          <option value="{{ g.id }}">{{ g.name }}</option>
        {% endfor %}
      </select>
    </div>
    <button type="submit" class="w-full py-2 bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-bold rounded-lg text-sm">Save Student</button>
  </form>

  <form method="post" action="{% url 'import_students_csv' %}" enctype="multipart/form-data" class="lg:col-span-2 bg-slate-900 border border-slate-800 rounded-xl p-5 flex flex-col justify-between">
    {% csrf_token %}
    <div>
      <h3 class="font-bold text-sm text-emerald-400 uppercase tracking-wider mb-1">📂 1-Click CSV Bulk Import</h3>
      <p class="text-xs text-slate-400 mb-4">Upload a CSV with headers <code class="text-slate-200">full_name,phone,class_name</code>. Invalid numbers and duplicates are automatically cleaned.</p>
      <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
        <input type="file" name="csv_file" accept=".csv" required class="text-sm text-slate-300 file:mr-4 file:py-2 file:px-4 file:rounded-lg file:border-0 file:bg-slate-800 file:text-emerald-400 hover:file:bg-slate-700" />
        <select name="group_id" class="bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm">
          <option value="">Auto-assign group from class_name column</option>
          {% for g in groups %}
            <option value="{{ g.id }}">Also add all to: {{ g.name }}</option>
          {% endfor %}
        </select>
      </div>
    </div>
    <div class="mt-4 flex justify-end">
      <button type="submit" class="px-5 py-2 bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-bold rounded-lg text-sm">Upload & Normalize CSV</button>
    </div>
  </form>
</div>

<form method="get" class="flex flex-wrap gap-3 mb-4">
  <input type="text" name="q" value="{{ q }}" placeholder="Search name, +947..., or class..." class="flex-1 min-w-[240px] bg-slate-900 border border-slate-800 rounded-lg px-4 py-2 text-sm" />
  <select name="class_name" class="bg-slate-900 border border-slate-800 rounded-lg px-3 py-2 text-sm">
    <option value="">All Classes</option>
    {% for c in classes %}
      <option value="{{ c }}" {% if class_filter == c %}selected{% endif %}>{{ c }}</option>
    {% endfor %}
  </select>
  <button type="submit" class="px-4 py-2 bg-slate-800 hover:bg-slate-700 rounded-lg text-sm">Filter</button>
</form>

<div class="bg-slate-900 border border-slate-800 rounded-xl overflow-hidden">
  <table class="w-full text-left text-sm">
    <thead class="bg-slate-950 text-slate-400 text-xs uppercase">
      <tr>
        <th class="px-4 py-3">Name</th>
        <th class="px-4 py-3">Phone (E.164)</th>
        <th class="px-4 py-3">Class</th>
        <th class="px-4 py-3">Status</th>
        <th class="px-4 py-3 text-right">Actions</th>
      </tr>
    </thead>
    <tbody class="divide-y divide-slate-800">
      {% for s in students %}
        <tr class="hover:bg-slate-800/40">
          <td class="px-4 py-3 font-medium">{{ s.full_name }}</td>
          <td class="px-4 py-3 font-mono text-emerald-400">{{ s.phone_e164 }}</td>
          <td class="px-4 py-3 text-slate-300">{{ s.class_name|default:"—" }}</td>
          <td class="px-4 py-3">
            {% if s.is_opted_out %}
              <span class="px-2 py-0.5 text-xs rounded bg-rose-950 text-rose-300 border border-rose-700">Opted-Out</span>
            {% else %}
              <span class="px-2 py-0.5 text-xs rounded bg-emerald-950 text-emerald-300 border border-emerald-700">Subscribed</span>
            {% endif %}
          </td>
          <td class="px-4 py-3 text-right space-x-2">
            <form method="post" class="inline">
              {% csrf_token %}
              <input type="hidden" name="action" value="toggle_opt_out" />
              <input type="hidden" name="student_id" value="{{ s.id }}" />
              <button type="submit" class="text-xs text-amber-400 hover:underline">
                {% if s.is_opted_out %}Opt-In{% else %}Opt-Out{% endif %}
              </button>
            </form>
            <form method="post" class="inline">
              {% csrf_token %}
              <input type="hidden" name="action" value="delete_student" />
              <input type="hidden" name="student_id" value="{{ s.id }}" />
              <button type="submit" class="text-xs text-rose-400 hover:underline">Delete</button>
            </form>
          </td>
        </tr>
      {% empty %}
        <tr>
          <td colspan="5" class="px-4 py-8 text-center text-slate-500">No students found. Add one above or import a CSV file.</td>
        </tr>
      {% endfor %}
    </tbody>
  </table>
</div>
{% endblock %}
'@

Write-ProjectFile "backend/core/templates/core/groups.html" @'
{% extends "core/base.html" %}
{% block content %}
<div class="mb-6">
  <h2 class="text-2xl font-bold">Classes & Student Groups</h2>
  <p class="text-sm text-slate-400">Organize students into classes or batches for 1-click group messaging.</p>
</div>

<div class="grid grid-cols-1 lg:grid-cols-3 gap-6">
  <form method="post" class="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-4 h-fit">
    {% csrf_token %}
    <input type="hidden" name="action" value="create_group" />
    <h3 class="font-bold text-sm text-emerald-400 uppercase">Create / Update Group</h3>
    <input type="text" name="name" placeholder="Group Name (e.g. 2026 Combined Maths)" required class="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm" />
    <input type="text" name="description" placeholder="Description / Schedule" class="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm" />
    <div>
      <label class="block text-xs text-slate-400 mb-1">Add Students (Hold Ctrl/Cmd to select multiple)</label>
      <select name="student_ids" multiple class="w-full h-44 bg-slate-950 border border-slate-800 rounded-lg p-2 text-xs">
        {% for s in students %}
          <option value="{{ s.id }}">{{ s.full_name }} ({{ s.phone_e164 }})</option>
        {% endfor %}
      </select>
    </div>
    <button type="submit" class="w-full py-2.5 bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-bold rounded-lg text-sm">Save Group</button>
  </form>

  <div class="lg:col-span-2 grid grid-cols-1 md:grid-cols-2 gap-4 h-fit">
    {% for g in groups %}
      <div class="bg-slate-900 border border-slate-800 rounded-xl p-5 flex flex-col justify-between">
        <div>
          <div class="flex items-center justify-between">
            <h4 class="font-bold text-lg">{{ g.name }}</h4>
            <span class="px-2.5 py-1 text-xs rounded-full bg-emerald-500/15 text-emerald-300 font-semibold">{{ g.member_count }} students</span>
          </div>
          <p class="text-xs text-slate-400 mt-1">{{ g.description|default:"No description" }}</p>
        </div>
        <div class="mt-5 pt-3 border-t border-slate-800 flex items-center justify-between">
          <a href="{% url 'campaigns' %}?group_id={{ g.id }}" class="px-3 py-1.5 rounded-lg bg-emerald-500 text-slate-950 font-bold text-xs">📨 Message Group</a>
          <form method="post">
            {% csrf_token %}
            <input type="hidden" name="action" value="delete_group" />
            <input type="hidden" name="group_id" value="{{ g.id }}" />
            <button type="submit" class="text-xs text-rose-400 hover:underline">Delete</button>
          </form>
        </div>
      </div>
    {% empty %}
      <div class="col-span-2 bg-slate-900 border border-slate-800 rounded-xl p-8 text-center text-slate-400">
        No groups created yet.
      </div>
    {% endfor %}
  </div>
</div>
{% endblock %}
'@

Write-ProjectFile "backend/core/templates/core/campaigns.html" @'
{% extends "core/base.html" %}
{% block content %}
<div class="mb-6" x-data="{
  message: '',
  get isUnicode() {
    return /[^\u0000-\u007f]/.test(this.message);
  },
  get charCount() {
    return this.message.length;
  },
  get segmentCount() {
    if (!this.message.length) return 0;
    if (this.isUnicode) {
      return this.message.length <= 70 ? 1 : Math.ceil(this.message.length / 67);
    }
    return this.message.length <= 160 ? 1 : Math.ceil(this.message.length / 153);
  }
}">
  <h2 class="text-2xl font-bold mb-1">SMS Campaign Composer & Live Queue</h2>
  <p class="text-sm text-slate-400 mb-6">Supports Sinhala, Tamil, and English with live segment estimation and real-time Android progress tracking.</p>

  <div class="grid grid-cols-1 lg:grid-cols-12 gap-6">
    <form method="post" class="lg:col-span-5 bg-slate-900 border border-slate-800 rounded-xl p-6 space-y-4 h-fit">
      {% csrf_token %}
      <input type="hidden" name="action" value="launch_campaign" />
      <h3 class="font-bold text-base text-emerald-400">1. Compose & Launch Immediately</h3>

      <div>
        <label class="block text-xs text-slate-400 mb-1">Campaign Title</label>
        <input type="text" name="title" placeholder="e.g. Exam Results Notification" required class="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm" />
      </div>

      <div class="grid grid-cols-2 gap-3">
        <div>
          <label class="block text-xs text-slate-400 mb-1">Target Android Phone</label>
          <select name="device_id" class="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm">
            <option value="">Any Active Phone</option>
            {% for d in devices %}
              <option value="{{ d.id }}">{{ d.name }}</option>
            {% endfor %}
          </select>
        </div>
        <div>
          <label class="block text-xs text-slate-400 mb-1">SIM Card Slot</label>
          <select name="sim_slot" class="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm">
            <option value="1">SIM 1</option>
            <option value="2">SIM 2</option>
          </select>
        </div>
      </div>

      <div>
        <label class="block text-xs text-slate-400 mb-1">Select Groups (Ctrl/Cmd for multiple)</label>
        <select name="group_ids" multiple class="w-full h-28 bg-slate-950 border border-slate-800 rounded-lg p-2 text-xs">
          {% for g in groups %}
            <option value="{{ g.id }}" {% if preselected_group == g.id|stringformat:"s" %}selected{% endif %}>
              {{ g.name }} ({{ g.member_count }} students)
            </option>
          {% endfor %}
        </select>
      </div>

      <div class="flex items-center gap-2">
        <input type="checkbox" id="send_all" name="send_all" value="1" class="rounded bg-slate-950 border-slate-700" />
        <label for="send_all" class="text-xs text-slate-300">Or send to ALL active students</label>
      </div>

      <div>
        <div class="flex items-center justify-between mb-1">
          <label class="text-xs text-slate-400">Message Content</label>
          <div class="space-x-1">
            <button type="button" @click="message += ' &#123;&#123;student_name&#125;&#125;'" class="text-[11px] bg-slate-800 px-2 py-0.5 rounded text-emerald-300">+ &#123;&#123;student_name&#125;&#125;</button>
            <button type="button" @click="message += ' &#123;&#123;class_name&#125;&#125;'" class="text-[11px] bg-slate-800 px-2 py-0.5 rounded text-emerald-300">+ &#123;&#123;class_name&#125;&#125;</button>
          </div>
        </div>
        <textarea name="message_template" x-model="message" rows="4" required placeholder="Type your SMS here..." class="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm"></textarea>
        <div class="flex justify-between text-xs text-slate-400 mt-1 font-mono">
          <span>Encoding: <strong x-text="isUnicode ? 'UNICODE (Sinhala/Tamil)' : 'GSM-7 (English)'" class="text-emerald-400"></strong></span>
          <span><strong x-text="charCount"></strong> chars • <strong x-text="segmentCount" class="text-emerald-400"></strong> SMS segment(s)</span>
        </div>
      </div>

      <button type="submit" class="w-full py-3 bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-bold rounded-lg text-sm">
        🚀 Launch Campaign Immediately
      </button>
    </form>

    <div class="lg:col-span-7 bg-slate-900 border border-slate-800 rounded-xl p-6">
      <div class="flex items-center justify-between mb-4">
        <h3 class="font-bold text-base">2. Live Queue Progress (Auto-Updating)</h3>
        <span class="text-xs text-emerald-400 animate-pulse">● Live Sync Every 2s</span>
      </div>

      <div hx-get="{% url 'campaign_progress_partial' %}" hx-trigger="every 2s" hx-swap="innerHTML">
        {% include "core/partials/campaign_progress.html" %}
      </div>
    </div>
  </div>
</div>
{% endblock %}
'@

Write-ProjectFile "backend/core/templates/core/partials/campaign_progress.html" @'
<div class="space-y-4">
  {% for c in campaigns %}
    <div class="p-4 rounded-xl bg-slate-950 border border-slate-800 space-y-3">
      <div class="flex items-center justify-between">
        <div>
          <h4 class="font-bold text-sm">{{ c.title }}</h4>
          <p class="text-xs text-slate-400">SIM {{ c.sim_slot }} • Created {{ c.created_at|timesince }} ago</p>
        </div>
        <span class="px-2.5 py-1 text-xs font-bold rounded-full
          {% if c.status == 'running' %}bg-emerald-500/20 text-emerald-300 border border-emerald-500/40
          {% elif c.status == 'completed' %}bg-blue-500/20 text-blue-300
          {% elif c.status == 'paused' %}bg-amber-500/20 text-amber-300
          {% else %}bg-slate-800 text-slate-400{% endif %}">
          {{ c.status|upper }}
        </span>
      </div>

      <p class="text-xs text-slate-300 font-mono bg-slate-900 p-2.5 rounded border border-slate-800">{{ c.message_template }}</p>

      <div>
        <div class="flex justify-between text-xs mb-1">
          <span class="text-slate-400">Progress: <strong class="text-white">{{ c.sent_count }}</strong> sent / <strong class="text-rose-400">{{ c.failed_count }}</strong> failed of <strong>{{ c.total_recipients }}</strong></span>
          <span class="font-bold text-emerald-400">{{ c.progress_percent }}%</span>
        </div>
        <div class="w-full h-2.5 bg-slate-800 rounded-full overflow-hidden">
          <div class="h-full bg-emerald-500 transition-all duration-300" style="width: {{ c.progress_percent }}%"></div>
        </div>
      </div>

      <div class="flex flex-wrap gap-2 pt-1">
        {% if c.status == 'running' %}
          <form method="post" action="{% url 'campaigns' %}">
            {% csrf_token %}
            <input type="hidden" name="action" value="pause" />
            <input type="hidden" name="campaign_id" value="{{ c.id }}" />
            <button type="submit" class="px-3 py-1 bg-amber-500/20 text-amber-300 rounded text-xs">⏸ Pause</button>
          </form>
        {% elif c.status == 'paused' %}
          <form method="post" action="{% url 'campaigns' %}">
            {% csrf_token %}
            <input type="hidden" name="action" value="resume" />
            <input type="hidden" name="campaign_id" value="{{ c.id }}" />
            <button type="submit" class="px-3 py-1 bg-emerald-500/20 text-emerald-300 rounded text-xs">▶ Resume</button>
          </form>
        {% endif %}

        {% if c.failed_count > 0 or c.status != 'completed' %}
          <form method="post" action="{% url 'campaigns' %}">
            {% csrf_token %}
            <input type="hidden" name="action" value="retry_failed" />
            <input type="hidden" name="campaign_id" value="{{ c.id }}" />
            <button type="submit" class="px-3 py-1 bg-slate-800 hover:bg-slate-700 text-slate-200 rounded text-xs">🔄 Retry Failed / Stuck</button>
          </form>
        {% endif %}

        {% if c.status == 'running' or c.status == 'paused' %}
          <form method="post" action="{% url 'campaigns' %}">
            {% csrf_token %}
            <input type="hidden" name="action" value="cancel" />
            <input type="hidden" name="campaign_id" value="{{ c.id }}" />
            <button type="submit" class="px-3 py-1 bg-rose-500/20 text-rose-300 rounded text-xs">✖ Cancel</button>
          </form>
        {% endif %}
      </div>
    </div>
  {% empty %}
    <div class="text-center py-8 text-slate-500 text-sm">No campaigns launched yet.</div>
  {% endfor %}
</div>
'@

Write-ProjectFile "backend/core/templates/core/devices.html" @'
{% extends "core/base.html" %}
{% block content %}
<div class="mb-6">
  <h2 class="text-2xl font-bold">Android Companion App Connection & SIM Settings</h2>
  <p class="text-sm text-slate-400">Switch between Local Wi-Fi, USB Cable, or Remote Cloudflare Tunnel anytime in the Android App.</p>
</div>

<div class="bg-slate-900 border border-emerald-500/30 rounded-xl p-6 mb-8 grid grid-cols-1 md:grid-cols-3 gap-4">
  <div class="p-4 rounded-lg bg-slate-950 border border-slate-800">
    <span class="text-xs font-bold text-emerald-400 uppercase">Mode 1: Local Wi-Fi (Fastest)</span>
    <p class="text-xs text-slate-400 mt-1">Phone & PC on same Wi-Fi/Hotspot. Enter this Server URL in the Android app:</p>
    <code class="block mt-2 p-2 bg-slate-900 rounded text-emerald-300 text-sm font-mono">http://{{ local_ip }}:8000</code>
  </div>
  <div class="p-4 rounded-lg bg-slate-950 border border-slate-800">
    <span class="text-xs font-bold text-blue-400 uppercase">Mode 2: USB Cable (Offline)</span>
    <p class="text-xs text-slate-400 mt-1">Run <code class="text-slate-200">adb reverse tcp:8000 tcp:8000</code> on PC and select USB Mode in the app:</p>
    <code class="block mt-2 p-2 bg-slate-900 rounded text-blue-300 text-sm font-mono">http://127.0.0.1:8000</code>
  </div>
  <div class="p-4 rounded-lg bg-slate-950 border border-slate-800">
    <span class="text-xs font-bold text-purple-400 uppercase">1-Tap Pairing Code</span>
    <p class="text-xs text-slate-400 mt-1">Use this secret in the Android app to auto-register your phone in 1 tap:</p>
    <code class="block mt-2 p-2 bg-slate-900 rounded text-purple-300 text-sm font-mono">{{ pairing_secret }}</code>
  </div>
</div>

<div class="space-y-4">
  {% for d in devices %}
    <form method="post" class="bg-slate-900 border border-slate-800 rounded-xl p-5 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
      {% csrf_token %}
      <input type="hidden" name="action" value="update_device" />
      <input type="hidden" name="device_id" value="{{ d.id }}" />
      <div class="space-y-1">
        <div class="flex items-center gap-3">
          <h4 class="font-bold text-lg">{{ d.name }}</h4>
          <span class="text-xs text-slate-400">Android {{ d.android_version|default:"—" }}</span>
        </div>
        <p class="text-xs text-slate-400 font-mono">Device Token: <span class="text-emerald-400">{{ d.device_token }}</span></p>
        <p class="text-xs text-slate-500">Last Heartbeat: {{ d.last_seen|default:"Never" }}</p>
      </div>

      <div class="flex flex-wrap items-center gap-4">
        <div>
          <label class="block text-[11px] text-slate-400">Default SIM</label>
          <select name="selected_sim_slot" class="bg-slate-950 border border-slate-800 rounded px-3 py-1.5 text-sm">
            <option value="1" {% if d.selected_sim_slot == 1 %}selected{% endif %}>SIM 1</option>
            <option value="2" {% if d.selected_sim_slot == 2 %}selected{% endif %}>SIM 2</option>
          </select>
        </div>
        <div>
          <label class="block text-[11px] text-slate-400">Send Delay (ms)</label>
          <input type="number" name="send_delay_ms" value="{{ d.send_delay_ms }}" min="500" step="250" class="w-28 bg-slate-950 border border-slate-800 rounded px-3 py-1.5 text-sm" />
        </div>
        <div class="flex items-center gap-2 pt-4">
          <input type="checkbox" name="auto_retry_unknown" {% if d.auto_retry_unknown %}checked{% endif %} />
          <span class="text-xs text-slate-300">Auto-Recover Timed-Out</span>
        </div>
        <div class="pt-3">
          <button type="submit" class="px-4 py-2 bg-emerald-500 text-slate-950 font-bold rounded-lg text-xs">Save</button>
        </div>
      </div>
    </form>
  {% empty %}
    <div class="bg-slate-900 border border-slate-800 rounded-xl p-8 text-center text-slate-400">
      No devices registered yet. Open the React Native app on your phone and tap <b>1-Tap Pair Device</b>.
    </div>
  {% endfor %}
</div>
{% endblock %}
'@

# ---------------------------------------------------------
# 4. REACT NATIVE + KOTLIN ANDROID FILES & BOILERPLATE
# ---------------------------------------------------------

Write-ProjectFile "android-app/package.json" @'
{
  "name": "StudentMessenger",
  "version": "1.0.0",
  "private": true,
  "scripts": {
    "android": "react-native run-android",
    "start": "react-native start"
  },
  "dependencies": {
    "@react-native-async-storage/async-storage": "^1.23.1",
    "react": "18.2.0",
    "react-native": "0.74.5"
  },
  "devDependencies": {
    "@babel/core": "^7.20.0",
    "@babel/preset-env": "^7.20.0",
    "@babel/runtime": "^7.20.0",
    "@react-native/babel-preset": "0.74.87",
    "@react-native/metro-config": "0.74.87",
    "@react-native/typescript-config": "0.74.87",
    "@types/react": "^18.2.6",
    "typescript": "5.0.4"
  }
}
'@

Write-ProjectFile "android-app/app.json" @'
{
  "name": "StudentMessenger",
  "displayName": "Student Messenger Gateway"
}
'@

Write-ProjectFile "android-app/index.js" @'
import {AppRegistry} from 'react-native';
import App from './App';
import {name as appName} from './app.json';

AppRegistry.registerComponent(appName, () => App);
'@

Write-ProjectFile "android-app/babel.config.js" @'
module.exports = {
  presets: ['module:@react-native/babel-preset'],
};
'@

Write-ProjectFile "android-app/metro.config.js" @'
const {getDefaultConfig, mergeConfig} = require('@react-native/metro-config');
const config = {};
module.exports = mergeConfig(getDefaultConfig(__dirname), config);
'@

Write-ProjectFile "android-app/tsconfig.json" @'
{
  "extends": "@react-native/typescript-config/tsconfig.json"
}
'@

Write-ProjectFile "android-app/App.tsx" @'
import React, { useEffect, useRef, useState } from 'react';
import {
  SafeAreaView,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
  NativeModules,
  NativeEventEmitter,
  PermissionsAndroid,
  Platform,
} from 'react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';

const { SmsModule } = NativeModules;

type ServerMode = 'wifi' | 'usb' | 'remote';

interface SimCard {
  slotIndex: number;
  subscriptionId: number;
  carrierName: string;
  number?: string;
}

const sleep = (ms: number) => new Promise(res => setTimeout(res, ms));

export default function App() {
  const [serverMode, setServerMode] = useState<ServerMode>('wifi');
  const [wifiUrl, setWifiUrl] = useState('http://192.168.1.100:8000');
  const [usbUrl] = useState('http://127.0.0.1:8000');
  const [remoteUrl, setRemoteUrl] = useState('https://your-tunnel.trycloudflare.com');

  const [deviceName, setDeviceName] = useState('My Android SMS Phone');
  const [pairingSecret, setPairingSecret] = useState('SM-2025');
  const [deviceToken, setDeviceToken] = useState('');
  const [selectedSim, setSelectedSim] = useState(1);
  const [simCards, setSimCards] = useState<SimCard[]>([]);
  const [permissionsGranted, setPermissionsGranted] = useState(false);
  const [isRunning, setIsRunning] = useState(false);
  const [logs, setLogs] = useState<string[]>([]);

  const isRunningRef = useRef(false);
  const activeUrl =
    serverMode === 'wifi' ? wifiUrl : serverMode === 'usb' ? usbUrl : remoteUrl;

  const appendLog = (msg: string) => {
    const time = new Date().toLocaleTimeString();
    setLogs(prev => [`[${time}] ${msg}`, ...prev.slice(0, 79)]);
  };

  useEffect(() => {
    (async () => {
      const savedToken = await AsyncStorage.getItem('device_token');
      const savedWifi = await AsyncStorage.getItem('wifi_url');
      const savedRemote = await AsyncStorage.getItem('remote_url');
      if (savedToken) setDeviceToken(savedToken);
      if (savedWifi) setWifiUrl(savedWifi);
      if (savedRemote) setRemoteUrl(savedRemote);
      await requestSmsPermissions();
    })();

    const emitter = new NativeEventEmitter(SmsModule);
    const sub = emitter.addListener('onSmsDelivered', async (event: { jobId: string }) => {
      appendLog(`✓ Delivery report confirmed for job ${event.jobId.slice(0, 8)}`);
      if (deviceToken) {
        try {
          await fetch(`${activeUrl}/api/device/jobs/${event.jobId}/result`, {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json',
              Authorization: `Bearer ${deviceToken}`,
            },
            body: JSON.stringify({ status: 'delivered', error_message: '' }),
          });
        } catch {}
      }
    });

    return () => sub.remove();
  }, [deviceToken, activeUrl]);

  const requestSmsPermissions = async () => {
    if (Platform.OS !== 'android') return;
    try {
      const perms = [
        PermissionsAndroid.PERMISSIONS.SEND_SMS,
        PermissionsAndroid.PERMISSIONS.READ_PHONE_STATE,
      ];
      if (Platform.Version >= 33) {
        perms.push(PermissionsAndroid.PERMISSIONS.POST_NOTIFICATIONS);
      }
      const res = await PermissionsAndroid.requestMultiple(perms);
      const granted =
        res[PermissionsAndroid.PERMISSIONS.SEND_SMS] ===
          PermissionsAndroid.RESULTS.GRANTED &&
        res[PermissionsAndroid.PERMISSIONS.READ_PHONE_STATE] ===
          PermissionsAndroid.RESULTS.GRANTED;
      setPermissionsGranted(granted);

      if (granted) {
        const sims = await SmsModule.getSimCards();
        setSimCards(sims || []);
        appendLog(`Detected ${sims?.length || 0} active SIM card(s).`);
      } else {
        appendLog('⚠️ SEND_SMS or READ_PHONE_STATE permission denied.');
      }
    } catch (e: any) {
      appendLog(`Permission error: ${e.message}`);
    }
  };

  const pairDeviceWithServer = async () => {
    try {
      await AsyncStorage.setItem('wifi_url', wifiUrl);
      await AsyncStorage.setItem('remote_url', remoteUrl);

      const response = await fetch(`${activeUrl}/api/device/register`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: deviceName,
          android_version: String(Platform.Version),
          pairing_secret: pairingSecret,
          existing_token: deviceToken || null,
          sim_cards: simCards,
        }),
      });

      if (!response.ok) {
        const errText = await response.text();
        appendLog(`❌ Pairing Failed (${response.status}): ${errText}`);
        return;
      }

      const data = await response.json();
      setDeviceToken(data.device_token);
      setSelectedSim(data.selected_sim_slot || 1);
      await AsyncStorage.setItem('device_token', data.device_token);
      appendLog(`✅ Paired with ${activeUrl} as "${data.name}"!`);
    } catch (e: any) {
      appendLog(`❌ Connection error to ${activeUrl}: ${e.message}`);
    }
  };

  const toggleSenderEngine = async () => {
    if (isRunningRef.current) {
      isRunningRef.current = false;
      setIsRunning(false);
      await SmsModule.stopForegroundEngine();
      appendLog('🛑 SMS Sender Engine stopped.');
      return;
    }

    if (!deviceToken) {
      appendLog('⚠️ Please tap "1-Tap Pair Device" first.');
      return;
    }

    isRunningRef.current = true;
    setIsRunning(true);
    await SmsModule.startForegroundEngine();
    appendLog(`🚀 SMS Engine started on ${activeUrl} (SIM ${selectedSim})`);
    runPollingLoop();
  };

  const runPollingLoop = async () => {
    while (isRunningRef.current) {
      try {
        const claimRes = await fetch(`${activeUrl}/api/device/jobs/claim`, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            Authorization: `Bearer ${deviceToken}`,
          },
          body: JSON.stringify({ batch_size: 3, sim_slot: selectedSim }),
        });

        if (claimRes.ok) {
          const { jobs } = await claimRes.json();
          if (jobs && jobs.length > 0) {
            appendLog(`📥 Claimed ${jobs.length} SMS job(s) from server.`);
            for (const job of jobs) {
              if (!isRunningRef.current) break;

              const sendResult = await SmsModule.sendSms(
                job.phone_number,
                job.message,
                job.sim_slot || selectedSim,
                job.job_id,
              );

              await fetch(`${activeUrl}/api/device/jobs/${job.job_id}/result`, {
                method: 'POST',
                headers: {
                  'Content-Type': 'application/json',
                  Authorization: `Bearer ${deviceToken}`,
                },
                body: JSON.stringify({
                  status: sendResult.status,
                  error_message: sendResult.error || '',
                }),
              });

              appendLog(
                `${sendResult.status === 'submitted' ? '✅ Sent' : '❌ Failed'} -> ${
                  job.student_name
                } (${job.phone_number}) [SIM ${job.sim_slot || selectedSim}]`,
              );

              await sleep(job.send_delay_ms || 2000);
            }
          }
        }
      } catch (err: any) {
        appendLog(`⚠️ Poll warning: ${err.message}`);
      }
      await sleep(1500);
    }
  };

  return (
    <SafeAreaView style={styles.container}>
      <ScrollView contentContainerStyle={styles.content}>
        <Text style={styles.title}>Student Messenger Gateway</Text>
        <Text style={styles.subtitle}>Direct Android SIM Sender • Local & Cloud Ready</Text>

        <View style={styles.card}>
          <Text style={styles.sectionTitle}>1. Server Connection Mode</Text>
          <View style={styles.row}>
            {(['wifi', 'usb', 'remote'] as ServerMode[]).map(mode => (
              <TouchableOpacity
                key={mode}
                onPress={() => setServerMode(mode)}
                style={[styles.tabBtn, serverMode === mode && styles.tabBtnActive]}>
                <Text style={styles.tabText}>
                  {mode === 'wifi' ? 'Local Wi-Fi' : mode === 'usb' ? 'USB Cable' : 'Remote URL'}
                </Text>
              </TouchableOpacity>
            ))}
          </View>

          {serverMode === 'wifi' && (
            <TextInput
              style={styles.input}
              value={wifiUrl}
              onChangeText={setWifiUrl}
              placeholder="http://192.168.1.X:8000"
              placeholderTextColor="#64748b"
            />
          )}
          {serverMode === 'usb' && (
            <Text style={styles.helperText}>
              Using USB ADB Reverse: {usbUrl} (Run `adb reverse tcp:8000 tcp:8000` on PC)
            </Text>
          )}
          {serverMode === 'remote' && (
            <TextInput
              style={styles.input}
              value={remoteUrl}
              onChangeText={setRemoteUrl}
              placeholder="https://your-app.trycloudflare.com"
              placeholderTextColor="#64748b"
            />
          )}

          <View style={styles.row}>
            <TextInput
              style={[styles.input, { flex: 1, marginRight: 8 }]}
              value={deviceName}
              onChangeText={setDeviceName}
              placeholder="Phone Name"
              placeholderTextColor="#64748b"
            />
            <TextInput
              style={[styles.input, { width: 110 }]}
              value={pairingSecret}
              onChangeText={setPairingSecret}
              placeholder="Secret"
              placeholderTextColor="#64748b"
            />
          </View>

          <TouchableOpacity style={styles.pairBtn} onPress={pairDeviceWithServer}>
            <Text style={styles.pairBtnText}>
              {deviceToken ? '🔄 Re-Sync / Switch Server' : '🔗 1-Tap Pair Device'}
            </Text>
          </TouchableOpacity>
        </View>

        <View style={styles.card}>
          <Text style={styles.sectionTitle}>2. SIM Slot & Permissions</Text>
          <View style={styles.row}>
            <TouchableOpacity
              onPress={() => setSelectedSim(1)}
              style={[styles.simBtn, selectedSim === 1 && styles.simBtnActive]}>
              <Text style={styles.tabText}>
                SIM 1 {simCards[0] ? `(${simCards[0].carrierName})` : ''}
              </Text>
            </TouchableOpacity>
            <TouchableOpacity
              onPress={() => setSelectedSim(2)}
              style={[styles.simBtn, selectedSim === 2 && styles.simBtnActive]}>
              <Text style={styles.tabText}>
                SIM 2 {simCards[1] ? `(${simCards[1].carrierName})` : ''}
              </Text>
            </TouchableOpacity>
          </View>

          {!permissionsGranted && (
            <TouchableOpacity style={styles.permBtn} onPress={requestSmsPermissions}>
              <Text style={styles.pairBtnText}>Grant SMS & SIM Permissions</Text>
            </TouchableOpacity>
          )}
        </View>

        <TouchableOpacity
          onPress={toggleSenderEngine}
          style={[styles.engineBtn, isRunning ? styles.engineStop : styles.engineStart]}>
          <Text style={styles.engineBtnText}>
            {isRunning ? '⏹ STOP SENDER ENGINE' : '▶ START SENDER ENGINE'}
          </Text>
        </TouchableOpacity>

        <View style={styles.card}>
          <Text style={styles.sectionTitle}>Live Activity Log</Text>
          {logs.map((log, i) => (
            <Text key={i} style={styles.logLine}>
              {log}
            </Text>
          ))}
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#020617' },
  content: { padding: 16 },
  title: { fontSize: 22, fontWeight: '700', color: '#f8fafc' },
  subtitle: { fontSize: 12, color: '#10b981', marginBottom: 16 },
  card: {
    backgroundColor: '#0f172a',
    borderColor: '#1e293b',
    borderWidth: 1,
    borderRadius: 12,
    padding: 14,
    marginBottom: 14,
  },
  sectionTitle: { fontSize: 14, fontWeight: '700', color: '#e2e8f0', marginBottom: 10 },
  row: { flexDirection: 'row', alignItems: 'center', marginBottom: 10 },
  tabBtn: {
    flex: 1,
    paddingVertical: 8,
    backgroundColor: '#1e293b',
    borderRadius: 8,
    marginRight: 6,
    alignItems: 'center',
  },
  tabBtnActive: { backgroundColor: '#059669' },
  tabText: { color: '#f8fafc', fontSize: 12, fontWeight: '600' },
  input: {
    backgroundColor: '#020617',
    borderColor: '#334155',
    borderWidth: 1,
    borderRadius: 8,
    color: '#f8fafc',
    paddingHorizontal: 12,
    paddingVertical: 8,
    fontSize: 13,
    marginBottom: 10,
  },
  helperText: { color: '#94a3b8', fontSize: 12, marginBottom: 10 },
  pairBtn: {
    backgroundColor: '#3b82f6',
    paddingVertical: 11,
    borderRadius: 8,
    alignItems: 'center',
  },
  pairBtnText: { color: '#ffffff', fontWeight: '700', fontSize: 13 },
  simBtn: {
    flex: 1,
    paddingVertical: 10,
    backgroundColor: '#1e293b',
    borderRadius: 8,
    marginRight: 6,
    alignItems: 'center',
  },
  simBtnActive: { backgroundColor: '#10b981' },
  permBtn: {
    backgroundColor: '#f59e0b',
    paddingVertical: 10,
    borderRadius: 8,
    alignItems: 'center',
  },
  engineBtn: {
    paddingVertical: 16,
    borderRadius: 12,
    alignItems: 'center',
    marginBottom: 14,
  },
  engineStart: { backgroundColor: '#10b981' },
  engineStop: { backgroundColor: '#ef4444' },
  engineBtnText: { color: '#020617', fontWeight: '900', fontSize: 15 },
  logLine: { color: '#94a3b8', fontSize: 11, fontFamily: 'monospace', marginBottom: 4 },
});
'@

Write-ProjectFile "android-app/android/app/src/main/AndroidManifest.xml" @'
<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    package="com.studentmessenger">

    <uses-permission android:name="android.permission.INTERNET" />
    <uses-permission android:name="android.permission.SEND_SMS" />
    <uses-permission android:name="android.permission.READ_PHONE_STATE" />
    <uses-permission android:name="android.permission.POST_NOTIFICATIONS" />
    <uses-permission android:name="android.permission.FOREGROUND_SERVICE" />
    <uses-permission android:name="android.permission.FOREGROUND_SERVICE_DATA_SYNC" />
    <uses-permission android:name="android.permission.WAKE_LOCK" />

    <application
      android:name=".MainApplication"
      android:label="Student Messenger Gateway"
      android:allowBackup="false"
      android:usesCleartextTraffic="true"
      android:theme="@style/AppTheme">

      <activity
        android:name=".MainActivity"
        android:label="Student Messenger"
        android:configChanges="keyboard|keyboardHidden|orientation|screenLayout|screenSize|smallestScreenSize|uiMode"
        android:launchMode="singleTask"
        android:windowSoftInputMode="adjustResize"
        android:exported="true">
        <intent-filter>
            <action android:name="android.intent.action.MAIN" />
            <category android:name="android.intent.category.LAUNCHER" />
        </intent-filter>
      </activity>

      <service
        android:name=".SmsForegroundService"
        android:enabled="true"
        android:exported="false"
        android:foregroundServiceType="dataSync" />
    </application>
</manifest>
'@

Write-ProjectFile "android-app/android/app/src/main/java/com/studentmessenger/MainActivity.kt" @'
package com.studentmessenger

import com.facebook.react.ReactActivity
import com.facebook.react.ReactActivityDelegate
import com.facebook.react.defaults.DefaultNewArchitectureEntryPoint.fabricEnabled
import com.facebook.react.defaults.DefaultReactActivityDelegate

class MainActivity : ReactActivity() {
  override fun getMainComponentName(): String = "StudentMessenger"

  override fun createReactActivityDelegate(): ReactActivityDelegate =
      DefaultReactActivityDelegate(this, mainComponentName, fabricEnabled)
}
'@

Write-ProjectFile "android-app/android/app/src/main/java/com/studentmessenger/MainApplication.kt" @'
package com.studentmessenger

import android.app.Application
import com.facebook.react.PackageList
import com.facebook.react.ReactApplication
import com.facebook.react.ReactNativeHost
import com.facebook.react.ReactPackage
import com.facebook.react.defaults.DefaultReactNativeHost
import com.facebook.soloader.SoLoader

class MainApplication : Application(), ReactApplication {
    override val reactNativeHost: ReactNativeHost = object : DefaultReactNativeHost(this) {
        override fun getPackages(): List<ReactPackage> =
            PackageList(this).packages.apply {
                add(SmsPackage())
            }

        override fun getJSMainModuleName(): String = "index"
        override fun getUseDeveloperSupport(): Boolean = BuildConfig.DEBUG
    }

    override fun onCreate() {
        super.onCreate()
        SoLoader.init(this, false)
    }
}
'@

Write-ProjectFile "android-app/android/app/src/main/java/com/studentmessenger/SmsForegroundService.kt" @'
package com.studentmessenger

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.IBinder
import android.os.PowerManager
import androidx.core.app.NotificationCompat

class SmsForegroundService : Service() {

    private var wakeLock: PowerManager.WakeLock? = null

    override fun onCreate() {
        super.onCreate()
        val powerManager = getSystemService(Context.POWER_SERVICE) as PowerManager
        wakeLock = powerManager.newWakeLock(
            PowerManager.PARTIAL_WAKE_LOCK,
            "StudentMessenger::SmsQueueWakeLock"
        ).apply {
            acquire(60 * 60 * 1000L)
        }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val channelId = "student_messenger_engine"
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val channel = NotificationChannel(
                channelId,
                "Student Messenger Queue Engine",
                NotificationManager.IMPORTANCE_LOW
            )
            val manager = getSystemService(NotificationManager::class.java)
            manager.createNotificationChannel(channel)
        }

        val notification: Notification = NotificationCompat.Builder(this, channelId)
            .setContentTitle("Student Messenger Active")
            .setContentText("Listening for queued SMS jobs from your dashboard...")
            .setSmallIcon(android.R.drawable.sym_action_email)
            .setOngoing(true)
            .build()

        startForeground(1001, notification)
        return START_STICKY
    }

    override fun onDestroy() {
        wakeLock?.let {
            if (it.isHeld) it.release()
        }
        super.onDestroy()
    }

    override fun onBind(intent: Intent?): IBinder? = null
}
'@

Write-ProjectFile "android-app/android/app/src/main/java/com/studentmessenger/SmsModule.kt" @'
package com.studentmessenger

import android.annotation.SuppressLint
import android.app.Activity
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.Build
import android.telephony.SmsManager
import android.telephony.SubscriptionManager
import com.facebook.react.bridge.*
import com.facebook.react.modules.core.DeviceEventManagerModule

class SmsModule(private val reactContext: ReactApplicationContext) :
    ReactContextBaseJavaModule(reactContext) {

    override fun getName(): String = "SmsModule"

    @ReactMethod
    fun startForegroundEngine(promise: Promise) {
        try {
            val intent = Intent(reactContext, SmsForegroundService::class.java)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                reactContext.startForegroundService(intent)
            } else {
                reactContext.startService(intent)
            }
            promise.resolve(true)
        } catch (e: Exception) {
            promise.reject("SERVICE_ERR", e.message, e)
        }
    }

    @ReactMethod
    fun stopForegroundEngine(promise: Promise) {
        try {
            val intent = Intent(reactContext, SmsForegroundService::class.java)
            reactContext.stopService(intent)
            promise.resolve(true)
        } catch (e: Exception) {
            promise.reject("SERVICE_ERR", e.message, e)
        }
    }

    @SuppressLint("MissingPermission")
    @ReactMethod
    fun getSimCards(promise: Promise) {
        try {
            val subManager = reactContext.getSystemService(Context.TELEPHONY_SUBSCRIPTION_SERVICE) as SubscriptionManager
            val infoList = subManager.activeSubscriptionInfoList ?: emptyList()
            val result = Arguments.createArray()

            for (info in infoList) {
                val map = Arguments.createMap()
                map.putInt("slotIndex", info.simSlotIndex + 1)
                map.putInt("subscriptionId", info.subscriptionId)
                map.putString("carrierName", info.carrierName?.toString() ?: "Carrier")
                map.putString("number", info.number ?: "")
                result.pushMap(map)
            }
            promise.resolve(result)
        } catch (e: Exception) {
            promise.reject("SIM_READ_ERROR", e.message, e)
        }
    }

    @SuppressLint("MissingPermission")
    @ReactMethod
    fun sendSms(
        phoneNumber: String,
        message: String,
        simSlot: Int,
        jobId: String,
        promise: Promise
    ) {
        try {
            val subManager = reactContext.getSystemService(Context.TELEPHONY_SUBSCRIPTION_SERVICE) as SubscriptionManager
            val activeSims = subManager.activeSubscriptionInfoList ?: emptyList()
            val matchedSim = activeSims.find { (it.simSlotIndex + 1) == simSlot } ?: activeSims.firstOrNull()

            val smsManager: SmsManager = if (matchedSim != null) {
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                    reactContext.getSystemService(SmsManager::class.java)
                        .createForSubscriptionId(matchedSim.subscriptionId)
                } else {
                    @Suppress("DEPRECATION")
                    SmsManager.getSmsManagerForSubscriptionId(matchedSim.subscriptionId)
                }
            } else {
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                    reactContext.getSystemService(SmsManager::class.java)
                } else {
                    @Suppress("DEPRECATION")
                    SmsManager.getDefault()
                }
            }

            val sentAction = "SMS_SENT_$jobId"
            val deliveredAction = "SMS_DELIVERED_$jobId"
            val flags = PendingIntent.FLAG_ONE_SHOT or PendingIntent.FLAG_IMMUTABLE

            var isPromiseSettled = false

            val sentReceiver = object : BroadcastReceiver() {
                override fun onReceive(context: Context?, intent: Intent?) {
                    try {
                        reactContext.unregisterReceiver(this)
                    } catch (_: Exception) {}

                    if (isPromiseSettled) return
                    isPromiseSettled = true

                    when (resultCode) {
                        Activity.RESULT_OK -> {
                            val map = Arguments.createMap()
                            map.putString("status", "submitted")
                            map.putString("jobId", jobId)
                            promise.resolve(map)
                        }
                        else -> {
                            val map = Arguments.createMap()
                            map.putString("status", "failed")
                            map.putString("error", "SmsManager error code: $resultCode")
                            map.putString("jobId", jobId)
                            promise.resolve(map)
                        }
                    }
                }
            }

            val deliveredReceiver = object : BroadcastReceiver() {
                override fun onReceive(context: Context?, intent: Intent?) {
                    try {
                        reactContext.unregisterReceiver(this)
                    } catch (_: Exception) {}

                    if (resultCode == Activity.RESULT_OK) {
                        val eventData = Arguments.createMap()
                        eventData.putString("jobId", jobId)
                        eventData.putString("status", "delivered")
                        reactContext
                            .getJSModule(DeviceEventManagerModule.RCTDeviceEventEmitter::class.java)
                            .emit("onSmsDelivered", eventData)
                    }
                }
            }

            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                reactContext.registerReceiver(sentReceiver, IntentFilter(sentAction), Context.RECEIVER_NOT_EXPORTED)
                reactContext.registerReceiver(deliveredReceiver, IntentFilter(deliveredAction), Context.RECEIVER_NOT_EXPORTED)
            } else {
                reactContext.registerReceiver(sentReceiver, IntentFilter(sentAction))
                reactContext.registerReceiver(deliveredReceiver, IntentFilter(deliveredAction))
            }

            val parts = smsManager.divideMessage(message)
            if (parts.size > 1) {
                val sentIntents = ArrayList<PendingIntent>()
                val deliveredIntents = ArrayList<PendingIntent>()
                for (i in parts.indices) {
                    sentIntents.add(PendingIntent.getBroadcast(reactContext, i, Intent(sentAction), flags))
                    deliveredIntents.add(PendingIntent.getBroadcast(reactContext, i, Intent(deliveredAction), flags))
                }
                smsManager.sendMultipartTextMessage(phoneNumber, null, parts, sentIntents, deliveredIntents)
            } else {
                val sentPI = PendingIntent.getBroadcast(reactContext, 0, Intent(sentAction), flags)
                val deliveredPI = PendingIntent.getBroadcast(reactContext, 0, Intent(deliveredAction), flags)
                smsManager.sendTextMessage(phoneNumber, null, message, sentPI, deliveredPI)
            }
        } catch (e: Exception) {
            val map = Arguments.createMap()
            map.putString("status", "failed")
            map.putString("error", e.message ?: "Unknown native SMS exception")
            map.putString("jobId", jobId)
            promise.resolve(map)
        }
    }
}
'@

Write-ProjectFile "android-app/android/app/src/main/java/com/studentmessenger/SmsPackage.kt" @'
package com.studentmessenger

import com.facebook.react.ReactPackage
import com.facebook.react.bridge.NativeModule
import com.facebook.react.bridge.ReactApplicationContext
import com.facebook.react.uimanager.ViewManager

class SmsPackage : ReactPackage {
    override fun createNativeModules(reactContext: ReactApplicationContext): List<NativeModule> {
        return listOf(SmsModule(reactContext))
    }

    override fun createViewManagers(reactContext: ReactApplicationContext): List<ViewManager<*, *>> {
        return emptyList()
    }
}
'@

# ---------------------------------------------------------
# 5. ONE-CLICK LAUNCHERS (BACKEND + ANDROID GRADLE INIT)
# ---------------------------------------------------------

Write-ProjectFile "start_backend.bat" @'
@echo off
cd /d "%~dp0backend"
if not exist "venv" (
    echo Creating Python virtual environment...
    python -m venv venv
)
call venv\Scripts\activate
echo Installing requirements...
pip install -r requirements.txt
echo Running migrations...
python manage.py makemigrations core
python manage.py migrate
echo Starting Student Messenger Server on 0.0.0.0:8000...
python manage.py runserver 0.0.0.0:8000
pause
'@

Write-ProjectFile "init_android_gradle.ps1" @'
$ErrorActionPreference = "Stop"
Write-Host "Initializing full React Native 0.74 Android Gradle project and injecting custom Kotlin SMS Bridge..." -ForegroundColor Cyan
npx @react-native-community/cli@latest init StudentMessengerTemp --version 0.74.5 --package-name com.studentmessenger --skip-install

Copy-Item -Path "StudentMessengerTemp\android\*" -Destination "android-app\android\" -Recurse -Force
Remove-Item -Path "StudentMessengerTemp" -Recurse -Force

# Re-run setup_student_messenger.ps1 to ensure custom Kotlin & Manifest files overwrite defaults
powershell -ExecutionPolicy Bypass -File .\setup_student_messenger.ps1

Set-Location "android-app"
npm install
Write-Host "✅ Android Gradle wrapper & Kotlin SMS Engine ready! Run 'npx react-native run-android' inside android-app/" -ForegroundColor Green
'@

Write-Host ""
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "  ✅ ALL FILES GENERATED SUCCESSFULLY!                    " -ForegroundColor Green
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "Next Steps:" -ForegroundColor Yellow
Write-Host "  1. Double-click 'start_backend.bat' (or run it in terminal) to launch Django."
Write-Host "     (Tip: In backend/.env, set DB_MODE=local for PostgreSQL, DB_MODE=supabase for Supabase, or DB_MODE=sqlite for instant testing)."
Write-Host "  2. To generate the Android Gradle wrapper & install RN dependencies, run:"
Write-Host "     powershell -ExecutionPolicy Bypass -File .\init_android_gradle.ps1"
