Here are the exact updates tailored directly to **your existing codebase** (`NinjaAPI`, your `App.tsx` connection modes, your `SmsModule.kt`, and your `campaigns.html`).

---

### Summary of What We Are Adding to Your Code
1. **`utils.py`**: Smart Sri Lankan carrier detection (Dialog $\leftrightarrow$ Mobitel) + multi-variable template renderer supporting `{name}`, `{{student_name}}`, `{marks}`, `{fee}`, etc.
2. **`models.py`**: Add `scheduled_at` to `Campaign` (for "Send Later") and `custom_payload` to `SendingJob` (to store CSV test marks/fees).
3. **`api.py` (Ninja API)**: Smart Auto-Routing logic inside `claim_jobs` (assigns Dialog to SIM 1, Mobitel to SIM 2) + auto-unlocks scheduled campaigns.
4. **`views.py`**: Support for CSV upload with custom columns + "Send Later" scheduling + "Retry Failed Only" button.
5. **`campaigns.html`**: Tab for CSV upload with dynamic placeholder chips (`{marks}`, `{rank}`), Smart SIM selector, and scheduler.
6. **`App.tsx`**: AMOLED True-Black (`#000000`) screen saver + Anti-SIM-Ban hourly/daily quota safeguards with randomized jitter delays.

---

### Step 1: Update `backend/core/utils.py`

Replace `backend/core/utils.py` with this version. It supports both your old format (`{{student_name}}`) and new custom CSV column variables (`{marks}`, `{fee}`, etc.):

```python
import re
import socket
from typing import Optional, Dict, Any

def normalize_sri_lankan_phone(raw_phone: str) -> Optional[str]:
    """
    Normalizes Sri Lankan phone numbers to international standard +947XXXXXXXX.
    Supports: 07XXXXXXXX, 947XXXXXXXX, +947XXXXXXXX, 00947XXXXXXXX, 7XXXXXXXX.
    """
    if not raw_phone:
        return None
        
    cleaned = re.sub(r'[\s\-\(\)\.]', '', str(raw_phone).strip())
    
    if cleaned.startswith('+'):
        cleaned = cleaned[1:]
    elif cleaned.startswith('00'):
        cleaned = cleaned[2:]
        
    if cleaned.startswith('0') and len(cleaned) == 10:
        cleaned = '94' + cleaned[1:]
    elif cleaned.startswith('7') and len(cleaned) == 9:
        cleaned = '94' + cleaned
        
    if re.match(r'^947[0-9]{8}$', cleaned):
        return f"+{cleaned}"
        
    return None


def detect_sri_lankan_carrier(phone_e164: str) -> Dict[str, Any]:
    """
    Detects Sri Lankan telecom operator from mobile prefix.
    Maps to SIM Slot: Dialog -> SIM 1, Mobitel/Hutch/Airtel -> SIM 2.
    """
    if not phone_e164 or len(phone_e164) < 5:
        return {"code": "unknown", "name": "Unknown", "recommended_sim": 1}
        
    # Standard format +947X... -> extract prefix e.g. '77', '71'
    prefix = phone_e164[3:5] if phone_e164.startswith('+94') else phone_e164[2:4]
    
    if prefix in ['77', '76', '74']:
        return {"code": "dialog", "name": "Dialog", "recommended_sim": 1}
    elif prefix in ['71', '70']:
        return {"code": "mobitel", "name": "Mobitel", "recommended_sim": 2}
    elif prefix in ['78', '72']:
        return {"code": "hutch", "name": "Hutch", "recommended_sim": 2}
    elif prefix in ['75']:
        return {"code": "airtel", "name": "Airtel", "recommended_sim": 2}
    else:
        return {"code": "other", "name": "Other", "recommended_sim": 1}


def render_personalized_message(template_str: str, student_or_name=None, class_name: str = "", custom_payload: Optional[Dict[str, Any]] = None) -> str:
    """
    Replaces {name}, {{student_name}}, {class_name}, and any custom CSV column tags
    such as {marks}, {rank}, {fee}, {date} case-insensitively.
    """
    if not template_str:
        return ""

    replacements = {}
    
    # 1. Handle student object or raw string name
    if hasattr(student_or_name, 'full_name'):
        name = student_or_name.full_name or "Student"
        cls = student_or_name.class_name or class_name or ""
    elif isinstance(student_or_name, str) and student_or_name:
        name = student_or_name
        cls = class_name or ""
    else:
        name = "Student"
        cls = class_name or ""

    first_name = name.split()[0] if name else "Student"

    replacements['student_name'] = name
    replacements['name'] = name
    replacements['first_name'] = first_name
    replacements['class_name'] = cls
    replacements['class'] = cls

    # 2. Add custom CSV columns
    if custom_payload and isinstance(custom_payload, dict):
        for k, v in custom_payload.items():
            replacements[k.lower().strip()] = str(v).strip()

    # 3. Replace double curly {{tag}} and single curly {tag}
    result = template_str
    for k, v in replacements.items():
        result = re.sub(rf'\{{\{{\s*{re.escape(k)}\s*\}}\}}', str(v), result, flags=re.IGNORECASE)
        result = re.sub(rf'\{{\s*{re.escape(k)}\s*\}}', str(v), result, flags=re.IGNORECASE)

    return result


def get_local_lan_ip() -> str:
    """Detects active host machine LAN IP for Android pairing."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        lan_ip = s.getsockname()[0]
        s.close()
        return lan_ip
    except Exception:
        return "127.0.0.1"
```

---

### Step 2: Update `backend/core/models.py`

Update `backend/core/models.py` to add `scheduled_at` to `Campaign` and `custom_payload` + `whatsapp_url` to `SendingJob`:

```python
import uuid
import secrets
from datetime import timedelta
from django.db import models
from django.utils import timezone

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
        ('scheduled', 'Scheduled'),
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
    sim_slot = models.IntegerField(default=1)  # 1 = SIM 1, 2 = SIM 2, 0 = Smart Auto-Route
    total_recipients = models.IntegerField(default=0)
    sent_count = models.IntegerField(default=0)
    failed_count = models.IntegerField(default=0)
    scheduled_at = models.DateTimeField(null=True, blank=True, db_index=True)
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
    custom_payload = models.JSONField(default=dict, blank=True)
    assigned_sim_slot = models.IntegerField(default=1)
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

    @property
    def whatsapp_url(self) -> str:
        import urllib.parse
        clean = self.phone_number.replace('+', '').replace(' ', '')
        text = urllib.parse.quote(self.rendered_message)
        return f"https://wa.me/{clean}?text={text}"

    def __str__(self):
        return f"Job {self.phone_number} [{self.status}]"


class MessageTemplate(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(max_length=120)
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title
```

Now apply migrations in your terminal:
```bash
cd C:\student-messenger\backend
python manage.py makemigrations core
python manage.py migrate
```

---

### Step 3: Update `backend/core/api.py` (Django Ninja)

Add Smart Carrier Routing and Scheduled Queue Unlocking inside `backend/core/api.py`:

```python
from datetime import timedelta
from typing import List, Optional
from django.conf import settings
from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone
from ninja import NinjaAPI, Schema
from ninja.errors import HttpError
from ninja.security import HttpBearer
from core.models import Device, Campaign, SendingJob
from core.utils import detect_sri_lankan_carrier

api = NinjaAPI(
    title="Student Messenger API",
    version="1.0.0",
    description="High-speed Android SIM Gateway API",
)

# Authentication
class DeviceAuth(HttpBearer):
    def authenticate(self, request, token: str) -> Optional[Device]:
        if not token:
            token = request.headers.get("X-Device-Token") or request.GET.get("token", "")
        device = Device.objects.filter(device_token=token).first()
        if device:
            device.last_seen = timezone.now()
            device.is_online = True
            device.save(update_fields=["last_seen", "is_online"])
            return device
        return None

device_auth = DeviceAuth()

# Schemas
class SimCardSchema(Schema):
    slotIndex: int
    subscriptionId: int
    carrierName: str
    number: Optional[str] = ""

class RegisterDeviceIn(Schema):
    name: str
    android_version: Optional[str] = "Android"
    pairing_secret: Optional[str] = "SM-2025"
    existing_token: Optional[str] = None
    sim_cards: List[SimCardSchema] = []

class RegisterDeviceOut(Schema):
    device_id: str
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
    batch_size: int = 1
    sim_slot: Optional[int] = None

class JobItemOut(Schema):
    job_id: str
    campaign_id: str
    student_name: str
    phone_number: str
    message: str
    sim_slot: int
    carrier: str
    send_delay_ms: int

class ClaimJobsOut(Schema):
    jobs: List[JobItemOut]

class JobResultIn(Schema):
    status: str
    error_message: Optional[str] = ""

# Endpoints
@api.post("/device/register", response=RegisterDeviceOut)
def register_device(request, payload: RegisterDeviceIn):
    if payload.existing_token:
        existing = Device.objects.filter(device_token=payload.existing_token).first()
        if existing:
            existing.name = payload.name
            existing.android_version = payload.android_version or existing.android_version
            existing.sim_cards_json = [s.dict() for s in payload.sim_cards]
            existing.last_seen = timezone.now()
            existing.is_online = True
            existing.save()
            return RegisterDeviceOut(
                device_id=str(existing.id),
                name=existing.name,
                device_token=existing.device_token,
                selected_sim_slot=existing.selected_sim_slot,
                send_delay_ms=existing.send_delay_ms,
            )

    expected_secret = getattr(settings, "DEVICE_PAIRING_SECRET", "SM-2025")
    if payload.pairing_secret and payload.pairing_secret != expected_secret:
        raise HttpError(403, "Invalid pairing secret code.")

    device = Device.objects.create(
        name=payload.name,
        android_version=payload.android_version or "Android",
        sim_cards_json=[s.dict() for s in payload.sim_cards],
        last_seen=timezone.now(),
        is_online=True,
    )
    return RegisterDeviceOut(
        device_id=str(device.id),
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

    # Automatically activate any scheduled campaigns whose time has arrived
    Campaign.objects.filter(status="scheduled", scheduled_at__lte=timezone.now()).update(status="running")

    pending_count = (
        SendingJob.objects.filter(status="pending", campaign__status="running")
        .filter(Q(campaign__device=device) | Q(campaign__device__isnull=True))
        .count()
    )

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

    # Activate scheduled campaigns
    Campaign.objects.filter(status="scheduled", scheduled_at__lte=timezone.now()).update(status="running")

    with transaction.atomic():
        if getattr(device, "auto_retry_unknown", True):
            stale_cutoff = timezone.now() - timedelta(minutes=2)
            SendingJob.objects.filter(
                status="claimed",
                claimed_at__lt=stale_cutoff,
                retry_count__lt=3,
                campaign__status="running",
            ).update(
                status="pending",
                claimed_at=None,
                retry_count=F("retry_count") + 1,
            )

        candidate_ids = list(
            SendingJob.objects.filter(
                status="pending",
                campaign__status="running",
            )
            .filter(Q(campaign__device=device) | Q(campaign__device__isnull=True))
            .order_by("created_at")
            .values_list("id", flat=True)[:batch_size]
        )

        if not candidate_ids:
            return ClaimJobsOut(jobs=[])

        claimed_jobs = list(
            SendingJob.objects.select_for_update(skip_locked=True)
            .filter(id__in=candidate_ids, status="pending")
            .select_related("student", "campaign")
        )

        now = timezone.now()
        result_items: List[JobItemOut] = []

        for job in claimed_jobs:
            job.status = "claimed"
            job.claimed_at = now

            student_name = "Recipient"
            if job.student and job.student.full_name:
                student_name = job.student.full_name

            carrier_data = detect_sri_lankan_carrier(job.phone_number)

            # Smart Carrier Auto-Routing:
            # 0 means auto-route: Dialog -> SIM 1, Mobitel -> SIM 2
            if job.campaign and job.campaign.sim_slot == 0:
                sim_slot_to_use = carrier_data["recommended_sim"]
            elif job.campaign and job.campaign.sim_slot in (1, 2):
                sim_slot_to_use = job.campaign.sim_slot
            else:
                sim_slot_to_use = device.selected_sim_slot

            job.assigned_sim_slot = sim_slot_to_use
            job.save(update_fields=["status", "claimed_at", "assigned_sim_slot"])

            result_items.append(
                JobItemOut(
                    job_id=str(job.id),
                    campaign_id=str(job.campaign_id),
                    student_name=student_name,
                    phone_number=job.phone_number,
                    message=job.rendered_message,
                    sim_slot=sim_slot_to_use,
                    carrier=carrier_data["name"],
                    send_delay_ms=device.send_delay_ms,
                )
            )

    return ClaimJobsOut(jobs=result_items)


@api.post("/device/jobs/{job_id}/result", auth=device_auth)
def report_job_result(request, job_id: str, payload: JobResultIn):
    valid_statuses = {"submitted", "delivered", "failed", "unknown"}
    if payload.status.lower() not in valid_statuses:
        raise HttpError(400, f"Invalid status: {payload.status}")

    normalized_status = payload.status.lower()

    with transaction.atomic():
        try:
            job = SendingJob.objects.select_for_update().get(id=job_id)
        except (SendingJob.DoesNotExist, ValueError):
            raise HttpError(404, "Job not found")

        previous_status = job.status
        job.status = normalized_status
        job.error_message = payload.error_message or ""
        job.completed_at = timezone.now()
        job.save(update_fields=["status", "error_message", "completed_at"])

        if job.campaign_id:
            campaign = Campaign.objects.select_for_update().get(id=job.campaign_id)
            if previous_status not in ("submitted", "delivered", "failed"):
                if normalized_status in ("submitted", "delivered"):
                    campaign.sent_count = F("sent_count") + 1
                elif normalized_status == "failed":
                    campaign.failed_count = F("failed_count") + 1
                campaign.save(update_fields=["sent_count", "failed_count"])

            has_pending = SendingJob.objects.filter(
                campaign_id=campaign.id, status__in=["pending", "claimed"]
            ).exists()

            if not has_pending and campaign.status == "running":
                campaign.status = "completed"
                campaign.save(update_fields=["status"])

    return {"ok": True, "job_id": str(job.id), "status": job.status}
```

---

### Step 4: Update `backend/core/views.py`

Update `backend/core/views.py` so `campaigns_view` handles CSV file uploads (dynamic columns), "Send Later" scheduling, and the "Retry Failed" action:

```python
import csv
import io
import re
from datetime import datetime
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q, Count
from django.http import HttpResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from .models import Student, Group, Device, Campaign, SendingJob, MessageTemplate
from .utils import (
    normalize_sri_lankan_phone,
    render_personalized_message,
    detect_sri_lankan_carrier,
    get_local_lan_ip,
)

def login_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '').strip()
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            messages.success(request, f"Welcome back, {user.username}!")
            return redirect(request.GET.get('next') or 'dashboard')
        else:
            messages.error(request, "Invalid username or password.")
    return render(request, 'core/login.html', {'local_ip': get_local_lan_ip()})

def logout_view(request):
    logout(request)
    messages.info(request, "Logged out securely.")
    return redirect('login')

@login_required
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
    }
    return render(request, 'core/dashboard.html', context)

@login_required
def campaigns_view(request):
    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'launch_campaign':
            title = request.POST.get('title', '').strip() or "Instant SMS Broadcast"
            message_template = request.POST.get('message_template', '').strip()
            device_id = request.POST.get('device_id') or None
            sim_slot = int(request.POST.get('sim_slot', 1)) # 0 = Auto-Route, 1 = SIM 1, 2 = SIM 2
            schedule_str = request.POST.get('scheduled_at', '').strip()

            recipient_type = request.POST.get('recipient_type', 'paste')
            group_ids = request.POST.getlist('group_ids')
            student_ids = request.POST.getlist('student_ids')
            send_all = request.POST.get('send_all') == '1'
            raw_pasted_numbers = request.POST.get('raw_pasted_numbers', '').strip()
            auto_save = request.POST.get('auto_save_numbers') == '1'
            custom_class_tag = request.POST.get('custom_class_tag', '').strip()
            csv_file = request.FILES.get('csv_file')

            if not message_template:
                messages.error(request, "Message content cannot be empty.")
                return redirect('campaigns')

            # Handle "Send Later" Scheduled Time
            scheduled_at = None
            initial_status = 'running'
            if schedule_str:
                try:
                    scheduled_at = timezone.make_aware(datetime.fromisoformat(schedule_str))
                    if scheduled_at > timezone.now():
                        initial_status = 'scheduled'
                except Exception:
                    scheduled_at = None

            device = Device.objects.filter(id=device_id).first() if device_id else Device.objects.first()
            jobs_to_create = []

            with transaction.atomic():
                campaign = Campaign.objects.create(
                    title=title,
                    message_template=message_template,
                    status=initial_status,
                    device=device,
                    sim_slot=sim_slot,
                    scheduled_at=scheduled_at,
                )

                # MODE 1: Dynamic CSV Upload
                if recipient_type == 'csv' and csv_file:
                    decoded = csv_file.read().decode('utf-8-sig', errors='ignore')
                    reader = csv.DictReader(io.StringIO(decoded))
                    for row in reader:
                        phone_raw = row.get('phone') or row.get('mobile') or row.get('contact') or row.get('number') or ''
                        norm = normalize_sri_lankan_phone(phone_raw)
                        if not norm:
                            continue
                        
                        name = row.get('name') or row.get('full_name') or row.get('student_name') or 'Student'
                        cls = row.get('class') or row.get('class_name') or custom_class_tag or ''

                        student_obj = None
                        if auto_save:
                            student_obj, _ = Student.objects.update_or_create(
                                phone_e164=norm,
                                defaults={'full_name': name, 'class_name': cls, 'is_active': True}
                            )

                        rendered = render_personalized_message(message_template, student_or_name=name, class_name=cls, custom_payload=row)
                        jobs_to_create.append(
                            SendingJob(
                                campaign=campaign,
                                student=student_obj,
                                phone_number=norm,
                                rendered_message=rendered,
                                custom_payload=dict(row),
                                status='pending',
                            )
                        )

                # MODE 2: Pasted Numbers
                elif recipient_type == 'paste' and raw_pasted_numbers:
                    tokens = re.split(r'[\r\n,;\s]+', raw_pasted_numbers)
                    for token in tokens:
                        norm = normalize_sri_lankan_phone(token)
                        if norm:
                            existing_student = Student.objects.filter(phone_e164=norm).first()
                            name = existing_student.full_name if existing_student else "Student"
                            cls = existing_student.class_name if existing_student else custom_class_tag

                            student_obj = None
                            if auto_save:
                                student_obj, _ = Student.objects.update_or_create(
                                    phone_e164=norm,
                                    defaults={
                                        'full_name': (existing_student.full_name if existing_student else f"Student {norm[-4:]}"),
                                        'class_name': custom_class_tag or (existing_student.class_name if existing_student else ""),
                                        'is_active': True,
                                    }
                                )

                            rendered = render_personalized_message(message_template, student_or_name=name, class_name=cls)
                            jobs_to_create.append(
                                SendingJob(
                                    campaign=campaign,
                                    student=student_obj or existing_student,
                                    phone_number=norm,
                                    rendered_message=rendered,
                                    status='pending',
                                )
                            )

                # MODE 3: Groups / Specific Students / All
                else:
                    qs = Student.objects.filter(is_active=True, is_opted_out=False)
                    if not send_all:
                        q_filter = Q(pk__in=[])
                        if group_ids:
                            q_filter |= Q(groups__id__in=group_ids)
                        if student_ids:
                            q_filter |= Q(id__in=student_ids)
                        qs = qs.filter(q_filter).distinct()

                    for s in qs:
                        rendered = render_personalized_message(message_template, student_or_name=s)
                        jobs_to_create.append(
                            SendingJob(
                                campaign=campaign,
                                student=s,
                                phone_number=s.phone_e164,
                                rendered_message=rendered,
                                status='pending',
                            )
                        )

                if not jobs_to_create:
                    messages.error(request, "No valid phone numbers found for this broadcast.")
                    campaign.delete()
                    return redirect('campaigns')

                SendingJob.objects.bulk_create(jobs_to_create)
                campaign.total_recipients = len(jobs_to_create)
                campaign.save(update_fields=['total_recipients'])

            status_msg = f"scheduled for {scheduled_at.strftime('%b %d, %I:%M %p')}" if initial_status == 'scheduled' else "queued for immediate delivery!"
            messages.success(request, f"Campaign '{campaign.title}' created with {len(jobs_to_create)} SMS jobs {status_msg}")
            return redirect('campaigns')

        # Campaign Actions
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
                requeued = campaign.jobs.filter(status__in=['failed', 'unknown']).update(
                    status='pending',
                    claimed_at=None,
                    error_message=''
                )
                campaign.status = 'running'
                campaign.failed_count = max(0, campaign.failed_count - requeued)
                campaign.save(update_fields=['status', 'failed_count'])
                messages.success(request, f"Re-queued {requeued} failed jobs for delivery.")
            return redirect('campaigns')

    campaigns = Campaign.objects.select_related('device').all()[:25]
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

@login_required
def campaign_progress_partial(request):
    campaigns = Campaign.objects.select_related('device').all()[:15]
    return render(request, 'core/partials/campaign_progress.html', {'campaigns': campaigns})

@login_required
def students_view(request):
    # Existing students_view logic stays unchanged
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'add_student':
            full_name = request.POST.get('full_name', '').strip()
            raw_phone = request.POST.get('phone', '').strip()
            class_name = request.POST.get('class_name', '').strip()
            group_id = request.POST.get('group_id', '')
            phone_e164 = normalize_sri_lankan_phone(raw_phone)
            if not phone_e164:
                messages.error(request, f"Invalid Sri Lankan mobile number: '{raw_phone}'.")
            else:
                student, created = Student.objects.update_or_create(
                    phone_e164=phone_e164,
                    defaults={'full_name': full_name, 'class_name': class_name, 'is_active': True}
                )
                if group_id:
                    grp = Group.objects.filter(id=group_id).first()
                    if grp:
                        grp.students.add(student)
                messages.success(request, f"Student {student.full_name} saved.")
            return redirect('students')
        elif action == 'toggle_opt_out':
            student = get_object_or_404(Student, id=request.POST.get('student_id'))
            student.is_opted_out = not student.is_opted_out
            student.save(update_fields=['is_opted_out'])
            return redirect('students')
        elif action == 'delete_student':
            Student.objects.filter(id=request.POST.get('student_id')).delete()
            return redirect('students')

    q = request.GET.get('q', '').strip()
    class_filter = request.GET.get('class_name', '').strip()
    students_qs = Student.objects.prefetch_related('groups').all()
    if q:
        students_qs = students_qs.filter(Q(full_name__icontains=q) | Q(phone_e164__icontains=q) | Q(class_name__icontains=q))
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

@login_required
def import_students_csv(request):
    if request.method == 'POST' and request.FILES.get('csv_file'):
        csv_file = request.FILES['csv_file']
        target_group_id = request.POST.get('group_id', '')
        decoded = csv_file.read().decode('utf-8-sig', errors='ignore')
        reader = csv.DictReader(io.StringIO(decoded))
        added = 0
        target_group = Group.objects.filter(id=target_group_id).first() if target_group_id else None

        for row in reader:
            name = (row.get('full_name') or row.get('name') or row.get('Name') or '').strip()
            raw_phone = (row.get('phone') or row.get('phone_number') or row.get('mobile') or '').strip()
            cls_name = (row.get('class_name') or row.get('class') or '').strip()
            phone_e164 = normalize_sri_lankan_phone(raw_phone)
            if not name or not phone_e164:
                continue
            student, _ = Student.objects.update_or_create(
                phone_e164=phone_e164,
                defaults={'full_name': name, 'class_name': cls_name}
            )
            if target_group:
                target_group.students.add(student)
            added += 1
        messages.success(request, f"Imported {added} students successfully.")
    return redirect('students')

@login_required
def export_students_csv(request):
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="students_export.csv"'
    writer = csv.writer(response)
    writer.writerow(['full_name', 'phone', 'class_name', 'is_active', 'is_opted_out'])
    for s in Student.objects.all():
        writer.writerow([s.full_name, s.phone_e164, s.class_name, s.is_active, s.is_opted_out])
    return response

@login_required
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
    return render(request, 'core/groups.html', {'groups': groups, 'students': students, 'local_ip': get_local_lan_ip()})

@login_required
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
```

---

### Step 5: Update `backend/core/templates/core/campaigns.html`

Replace `backend/core/templates/core/campaigns.html` with this updated template. It adds:
- **CSV Upload Mode** with dynamic column preview chips (`{marks}`, `{rank}`, `{fee}`).
- **Smart Carrier Auto-Routing** (`⚡ Smart Auto-Routing: Dialog → SIM 1, Mobitel → SIM 2`).
- **Send Later Scheduler**.

```html
{% extends "core/base.html" %}
{% block content %}
<div class="mb-6" x-data="{
  recipientMode: 'paste',
  message: '',
  pastedNumbers: '',
  detectedCsvHeaders: [],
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
  },
  get detectedNumberCount() {
    if (!this.pastedNumbers.trim()) return 0;
    let parts = this.pastedNumbers.trim().split(/[\r\n,;\s]+/);
    return parts.filter(n => n.length >= 9).length;
  },
  parseCsv(event) {
    const file = event.target.files[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = (e) => {
      const firstLine = e.target.result.split('\n')[0];
      if (firstLine) {
        const headers = firstLine.split(',').map(h => h.trim().replace(/['\r\']/g, '')).filter(Boolean);
        this.detectedCsvHeaders = headers.filter(h => !['phone', 'mobile', 'contact', 'number'].includes(h.toLowerCase()));
      }
    };
    reader.readAsText(file.slice(0, 3000));
  }
}">
  <div class="flex items-center justify-between mb-2">
    <div>
      <h2 class="text-2xl font-bold tracking-tight">SMS Campaign Composer & Queue</h2>
      <p class="text-sm text-slate-400">Send personalized broadcast notices, dynamic exam marks, or scheduled reminders.</p>
    </div>
  </div>

  <div class="grid grid-cols-1 lg:grid-cols-12 gap-6 mt-6">
    <!-- Left Column: Composer Form -->
    <form method="post" enctype="multipart/form-data" class="lg:col-span-6 bg-slate-900 border border-slate-800 rounded-2xl p-6 space-y-5 h-fit shadow-xl">
      {% csrf_token %}
      <input type="hidden" name="action" value="launch_campaign" />
      <input type="hidden" name="recipient_type" :value="recipientMode" />

      <div class="flex items-center justify-between border-b border-slate-800 pb-3">
        <h3 class="font-bold text-base text-emerald-400 flex items-center gap-2">
          <i data-lucide="edit-3" class="w-4 h-4"></i> Compose Broadcast
        </h3>
        <span class="text-xs text-slate-400 font-mono">Infrastructure Cost: Rs. 0</span>
      </div>

      <!-- Title & Gateway Options -->
      <div class="space-y-3">
        <div>
          <label class="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">Campaign Title</label>
          <input type="text" name="title" placeholder="e.g. Science Term Test Results & Attendance" required class="w-full bg-slate-950 border border-slate-800 focus:border-emerald-500 focus:outline-none rounded-xl px-3.5 py-2.5 text-sm text-white" />
        </div>

        <div class="grid grid-cols-2 gap-3">
          <div>
            <label class="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">Android Gateway</label>
            <select name="device_id" class="w-full bg-slate-950 border border-slate-800 focus:border-emerald-500 focus:outline-none rounded-xl px-3 py-2 text-sm text-slate-200">
              <option value="">Any Active Phone</option>
              {% for d in devices %}
                <option value="{{ d.id }}">{{ d.name }}</option>
              {% endfor %}
            </select>
          </div>
          <div>
            <label class="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">SIM Slot Routing</label>
            <select name="sim_slot" class="w-full bg-slate-950 border border-slate-800 focus:border-emerald-500 focus:outline-none rounded-xl px-3 py-2 text-sm text-slate-200">
              <option value="0">⚡ Smart Auto-Route (Dialog: SIM 1, Mobitel: SIM 2)</option>
              <option value="1">SIM 1 Only</option>
              <option value="2">SIM 2 Only</option>
            </select>
          </div>
        </div>
      </div>

      <!-- Recipient Mode Switcher -->
      <div>
        <label class="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2">Recipient Selection</label>
        <div class="grid grid-cols-4 gap-1.5 bg-slate-950 p-1 rounded-xl border border-slate-800">
          <button type="button" @click="recipientMode = 'paste'" :class="recipientMode === 'paste' ? 'bg-emerald-500 text-slate-950 font-bold shadow' : 'text-slate-400 hover:text-white'" class="py-2 text-[11px] rounded-lg transition-all flex items-center justify-center gap-1">
            <i data-lucide="clipboard-list" class="w-3.5 h-3.5"></i> Paste
          </button>
          <button type="button" @click="recipientMode = 'csv'" :class="recipientMode === 'csv' ? 'bg-emerald-500 text-slate-950 font-bold shadow' : 'text-slate-400 hover:text-white'" class="py-2 text-[11px] rounded-lg transition-all flex items-center justify-center gap-1">
            <i data-lucide="file-spreadsheet" class="w-3.5 h-3.5"></i> Custom CSV
          </button>
          <button type="button" @click="recipientMode = 'groups'" :class="recipientMode === 'groups' ? 'bg-emerald-500 text-slate-950 font-bold shadow' : 'text-slate-400 hover:text-white'" class="py-2 text-[11px] rounded-lg transition-all flex items-center justify-center gap-1">
            <i data-lucide="folder" class="w-3.5 h-3.5"></i> Group
          </button>
          <button type="button" @click="recipientMode = 'students'" :class="recipientMode === 'students' ? 'bg-emerald-500 text-slate-950 font-bold shadow' : 'text-slate-400 hover:text-white'" class="py-2 text-[11px] rounded-lg transition-all flex items-center justify-center gap-1">
            <i data-lucide="user-check" class="w-3.5 h-3.5"></i> Pick
          </button>
        </div>
      </div>

      <!-- MODE 1: Direct Number Paste Area -->
      <div x-show="recipientMode === 'paste'" class="space-y-3 bg-slate-950/70 p-4 rounded-xl border border-slate-800/80">
        <div class="flex items-center justify-between">
          <label class="text-xs text-slate-300 font-medium">Paste Sri Lankan Mobile Numbers:</label>
          <span class="text-xs text-emerald-400 font-mono font-bold" x-text="detectedNumberCount + ' numbers detected'"></span>
        </div>
        <textarea name="raw_pasted_numbers" x-model="pastedNumbers" rows="3" placeholder="0771234567&#10;0719876543&#10;+94701122334" class="w-full bg-slate-900 border border-slate-800 focus:border-emerald-500 focus:outline-none rounded-xl p-3 text-xs font-mono text-emerald-300"></textarea>

        <div class="pt-2 border-t border-slate-800/80 space-y-2">
          <label class="flex items-center gap-2 cursor-pointer">
            <input type="checkbox" name="auto_save_numbers" value="1" checked class="rounded bg-slate-900 border-slate-700 text-emerald-500 focus:ring-0" />
            <span class="text-xs text-slate-300 font-medium">Auto-save numbers to Student Directory</span>
          </label>
          <input type="text" name="custom_class_tag" placeholder="Optional Class Tag (e.g. 2026 Batch)" class="w-full bg-slate-900 border border-slate-800 rounded-lg px-3 py-1.5 text-xs text-slate-200" />
        </div>
      </div>

      <!-- MODE 2: Custom CSV Upload Area -->
      <div x-show="recipientMode === 'csv'" class="space-y-3 bg-slate-950/70 p-4 rounded-xl border border-slate-800/80">
        <label class="block text-xs text-slate-300 font-medium">Upload CSV Sheet (Columns like phone, marks, fee, rank):</label>
        <input type="file" name="csv_file" accept=".csv" @change="parseCsv($event)" class="w-full text-xs text-slate-400 file:mr-3 file:py-1.5 file:px-3 file:rounded-lg file:border-0 file:bg-emerald-500/20 file:text-emerald-300 hover:file:bg-emerald-500/30" />
        <label class="flex items-center gap-2 cursor-pointer pt-1">
          <input type="checkbox" name="auto_save_numbers" value="1" checked class="rounded bg-slate-900 border-slate-700 text-emerald-500 focus:ring-0" />
          <span class="text-xs text-slate-300 font-medium">Save students from CSV into directory</span>
        </label>
      </div>

      <!-- MODE 3: Groups Selector -->
      <div x-show="recipientMode === 'groups'" class="space-y-3 bg-slate-950/70 p-4 rounded-xl border border-slate-800/80">
        <label class="block text-xs text-slate-300 font-medium">Select Classes/Groups (Hold Ctrl to select multiple):</label>
        <select name="group_ids" multiple class="w-full h-28 bg-slate-900 border border-slate-800 rounded-xl p-2 text-xs text-slate-200">
          {% for g in groups %}
            <option value="{{ g.id }}" {% if preselected_group == g.id|stringformat:"s" %}selected{% endif %}>
              {{ g.name }} ({{ g.member_count }} students)
            </option>
          {% empty %}
            <option disabled>No groups created yet</option>
          {% endfor %}
        </select>
        <label class="flex items-center gap-2 cursor-pointer pt-1">
          <input type="checkbox" name="send_all" value="1" class="rounded bg-slate-900 border-slate-700 text-emerald-500 focus:ring-0" />
          <span class="text-xs text-slate-300 font-semibold">Or broadcast to ALL registered students</span>
        </label>
      </div>

      <!-- MODE 4: Individual Students Selector -->
      <div x-show="recipientMode === 'students'" class="space-y-3 bg-slate-950/70 p-4 rounded-xl border border-slate-800/80">
        <label class="block text-xs text-slate-300 font-medium">Select Specific Students (Hold Ctrl):</label>
        <select name="student_ids" multiple class="w-full h-32 bg-slate-900 border border-slate-800 rounded-xl p-2 text-xs text-slate-200">
          {% for s in students %}
            <option value="{{ s.id }}">{{ s.full_name }} - {{ s.phone_e164 }} ({{ s.class_name|default:"General" }})</option>
          {% endfor %}
        </select>
      </div>

      <!-- Message Content Area -->
      <div class="space-y-2">
        <div class="flex items-center justify-between">
          <label class="text-xs font-semibold uppercase tracking-wider text-slate-400">Message Content</label>
          <div class="flex flex-wrap gap-1">
            <button type="button" @click="message += ' {name}'" class="text-[10px] bg-slate-800 hover:bg-slate-700 text-emerald-400 px-1.5 py-0.5 rounded font-mono border border-slate-700">+{name}</button>
            <button type="button" @click="message += ' {class_name}'" class="text-[10px] bg-slate-800 hover:bg-slate-700 text-emerald-400 px-1.5 py-0.5 rounded font-mono border border-slate-700">+{class_name}</button>
            <template x-for="col in detectedCsvHeaders" :key="col">
              <button type="button" @click="message += ' {' + col + '}'" class="text-[10px] bg-amber-500/10 text-amber-300 border border-amber-500/30 px-1.5 py-0.5 rounded font-mono hover:bg-amber-500/20" x-text="'+{' + col + '}'"></button>
            </template>
          </div>
        </div>

        <textarea name="message_template" x-model="message" rows="4" required placeholder="Dear Parent, {name} obtained {marks}% in Science. Rank: {rank}." class="w-full bg-slate-950 border border-slate-800 focus:border-emerald-500 focus:outline-none rounded-xl p-3.5 text-sm text-slate-100"></textarea>

        <div class="flex items-center justify-between text-xs text-slate-400 font-mono bg-slate-950/80 px-3 py-2 rounded-lg border border-slate-800">
          <span>Encoding: <strong x-text="isUnicode ? 'UNICODE' : 'GSM-7'" class="text-emerald-400"></strong></span>
          <span><strong x-text="charCount"></strong> chars | <strong x-text="segmentCount" class="text-emerald-400"></strong> SMS segment(s)</span>
        </div>
      </div>

      <!-- Schedule Broadcast (Send Later) -->
      <div class="bg-slate-950/60 p-3 rounded-xl border border-slate-800 space-y-1.5">
        <label class="block text-xs font-semibold text-slate-300 flex items-center gap-1.5">
          <i data-lucide="clock" class="w-3.5 h-3.5 text-emerald-400"></i> Schedule Broadcast (Optional)
        </label>
        <input type="datetime-local" name="scheduled_at" class="w-full bg-slate-900 border border-slate-800 focus:border-emerald-500 focus:outline-none rounded-lg px-3 py-1.5 text-xs text-slate-200" />
        <p class="text-[11px] text-slate-500">Leave blank to dispatch immediately.</p>
      </div>

      <!-- Submit Button -->
      <button type="submit" class="w-full py-3.5 bg-gradient-to-r from-emerald-500 to-teal-400 hover:from-emerald-400 hover:to-teal-300 text-slate-950 font-black rounded-xl text-sm transition-all shadow-lg shadow-emerald-500/20 flex items-center justify-center gap-2">
        <i data-lucide="send" class="w-4 h-4"></i> Launch Broadcast Now
      </button>
    </form>

    <!-- Right Column: Live Queue Progress (HTMX Auto-Updating) -->
    <div class="lg:col-span-6 bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl h-fit">
      <div class="flex items-center justify-between border-b border-slate-800 pb-3 mb-5">
        <h3 class="font-bold text-base text-slate-200 flex items-center gap-2">
          <i data-lucide="activity" class="w-4 h-4 text-emerald-400"></i> Live Queue Progress
        </h3>
        <span class="text-xs text-emerald-400 font-mono flex items-center gap-1.5">
          <span class="w-2 h-2 rounded-full bg-emerald-400 animate-ping"></span> Live 2s Sync
        </span>
      </div>

      <div hx-get="{% url 'campaign_progress_partial' %}" hx-trigger="every 2s" hx-swap="innerHTML">
        {% include "core/partials/campaign_progress.html" %}
      </div>
    </div>
  </div>
</div>
{% endblock %}
```

---

### Step 6: Update `backend/core/templates/core/partials/campaign_progress.html`

Update `campaign_progress.html` to add the **"Retry Failed"** button directly onto any campaign card that encounters errors:

```html
<div class="space-y-4">
  {% for campaign in campaigns %}
  <div class="bg-slate-950 border border-slate-800/90 rounded-xl p-4 space-y-3">
    <div class="flex items-start justify-between">
      <div>
        <h4 class="font-bold text-sm text-white flex items-center gap-2">
          {{ campaign.title }}
          <span class="text-[10px] px-2 py-0.5 rounded-full font-semibold
            {% if campaign.status == 'completed' %}bg-emerald-950 text-emerald-400 border border-emerald-800
            {% elif campaign.status == 'running' %}bg-blue-950 text-blue-400 border border-blue-800 animate-pulse
            {% elif campaign.status == 'scheduled' %}bg-amber-950 text-amber-400 border border-amber-800
            {% else %}bg-slate-800 text-slate-300{% endif %}">
            {{ campaign.status|upper }}
          </span>
        </h4>
        <p class="text-xs text-slate-400 mt-0.5">
          SIM: {% if campaign.sim_slot == 0 %}⚡ Auto-Route{% else %}Slot {{ campaign.sim_slot }}{% endif %}
          {% if campaign.scheduled_at %} | Due: {{ campaign.scheduled_at|date:"M d, H:i" }}{% endif %}
        </p>
      </div>

      <!-- Retry Failed Only Button -->
      {% if campaign.failed_count > 0 %}
      <form method="post" action="{% url 'campaigns' %}">
        {% csrf_token %}
        <input type="hidden" name="action" value="retry_failed" />
        <input type="hidden" name="campaign_id" value="{{ campaign.id }}" />
        <button type="submit" class="px-2.5 py-1 text-[11px] font-bold text-rose-300 bg-rose-950/70 border border-rose-800 hover:bg-rose-900 rounded-lg flex items-center gap-1 transition">
          <i data-lucide="rotate-cw" class="w-3 h-3"></i> Retry ({{ campaign.failed_count }})
        </button>
      </form>
      {% endif %}
    </div>

    <!-- Progress Bar -->
    <div class="space-y-1">
      <div class="flex justify-between text-xs text-slate-400 font-mono">
        <span>Sent: <strong class="text-emerald-400">{{ campaign.sent_count }}</strong> / {{ campaign.total_recipients }}</span>
        <span>Failed: <strong class="text-rose-400">{{ campaign.failed_count }}</strong></span>
      </div>
      <div class="w-full bg-slate-900 rounded-full h-2 overflow-hidden border border-slate-800">
        <div class="bg-gradient-to-r from-emerald-500 to-teal-400 h-2 rounded-full transition-all duration-500" style="width: {{ campaign.progress_percent }}%"></div>
      </div>
    </div>
  </div>
  {% empty %}
  <div class="text-center py-8 text-slate-500 text-xs">
    No active or recent campaigns in queue.
  </div>
  {% endfor %}
</div>
```

---

### Step 7: Update `android-app/App.tsx`

Replace `android-app/App.tsx`. It retains all your connection modes (`wifi`, `usb`, `remote`), your `SmsModule` native calls, and adds:
1. **AMOLED Screen Saver Mode** (`#000000` true pitch black screen with faint running stats; tap anywhere to wake up).
2. **Anti-SIM-Ban Quota Safeguard** (maximum 150/hour cap so carrier filters never freeze your SIM).
3. **Randomized Delay Jitter** (sends between 2.2s and 4.0s to simulate natural human transmission).

```tsx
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
  StatusBar,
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
  const [wifiUrl, setWifiUrl] = useState('http://192.168.1.80:8000');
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

  // Anti-SIM-Ban Quota Counters
  const [sentThisHour, setSentThisHour] = useState(0);
  const [hourlyCap, setHourlyCap] = useState(150);
  const [sentToday, setSentToday] = useState(0);

  // AMOLED Screen Saver
  const [isOledMode, setIsOledMode] = useState(false);

  const isRunningRef = useRef(false);
  const activeUrl =
    serverMode === 'wifi' ? wifiUrl : serverMode === 'usb' ? usbUrl : remoteUrl;

  const appendLog = (msg: string) => {
    const time = new Date().toLocaleTimeString();
    setLogs(prev => [`[${time}] ${msg}`, ...prev.slice(0, 79)]);
  };

  // Reset hourly cap window every 60 minutes
  useEffect(() => {
    const timer = setInterval(() => {
      setSentThisHour(0);
      appendLog('⏰ Hourly quota window reset to 0');
    }, 3600000);
    return () => clearInterval(timer);
  }, []);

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
      appendLog(`[Delivered] Confirmed delivery for job ${event.jobId.slice(0, 8)}`);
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
        res[PermissionsAndroid.PERMISSIONS.SEND_SMS] === PermissionsAndroid.RESULTS.GRANTED &&
        res[PermissionsAndroid.PERMISSIONS.READ_PHONE_STATE] === PermissionsAndroid.RESULTS.GRANTED;
      setPermissionsGranted(granted);

      if (granted) {
        const sims = await SmsModule.getSimCards();
        setSimCards(sims || []);
        appendLog(`Detected ${sims?.length || 0} active SIM card(s).`);
      } else {
        appendLog('[!] SEND_SMS or READ_PHONE_STATE permission denied.');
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
        appendLog(`[Error] Pairing Failed (${response.status}): ${errText}`);
        return;
      }

      const data = await response.json();
      setDeviceToken(data.device_token);
      setSelectedSim(data.selected_sim_slot || 1);
      await AsyncStorage.setItem('device_token', data.device_token);
      appendLog(`[OK] Paired with ${activeUrl} as "${data.name}"!`);
    } catch (e: any) {
      appendLog(`[Connection Error] Cannot reach ${activeUrl}: ${e.message}`);
    }
  };

  const toggleSenderEngine = async () => {
    if (isRunningRef.current) {
      isRunningRef.current = false;
      setIsRunning(false);
      await SmsModule.stopForegroundEngine();
      appendLog('[Stopped] SMS Sender Engine stopped.');
      return;
    }

    if (!deviceToken) {
      appendLog('[!] Please tap "1-Tap Pair Device" first.');
      return;
    }

    isRunningRef.current = true;
    setIsRunning(true);
    await SmsModule.startForegroundEngine();
    appendLog(`[Started] Engine listening on ${activeUrl} with Anti-Ban Protection`);
    runPollingLoop();
  };

  const runPollingLoop = async () => {
    while (isRunningRef.current) {
      try {
        // Anti-Ban Hourly Guard
        if (sentThisHour >= hourlyCap) {
          appendLog(`⚠️ Hourly limit (${hourlyCap}) reached. Pausing 60s for SIM safety...`);
          await sleep(60000);
          continue;
        }

        const claimRes = await fetch(`${activeUrl}/api/device/jobs/claim`, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            Authorization: `Bearer ${deviceToken}`,
          },
          body: JSON.stringify({ batch_size: 1, sim_slot: selectedSim }),
        });

        if (claimRes.ok) {
          const { jobs } = await claimRes.json();
          if (jobs && jobs.length > 0) {
            for (const job of jobs) {
              if (!isRunningRef.current) break;

              const activeSim = job.sim_slot || selectedSim;
              const sendResult = await SmsModule.sendSms(
                job.phone_number,
                job.message,
                activeSim,
                job.job_id,
              );

              const isSuccess = sendResult.status === 'submitted';

              await fetch(`${activeUrl}/api/device/jobs/${job.job_id}/result`, {
                method: 'POST',
                headers: {
                  'Content-Type': 'application/json',
                  Authorization: `Bearer ${deviceToken}`,
                },
                body: JSON.stringify({
                  status: isSuccess ? 'delivered' : 'failed',
                  error_message: sendResult.error || '',
                }),
              });

              if (isSuccess) {
                setSentThisHour(h => h + 1);
                setSentToday(t => t + 1);
                appendLog(`[Sent] -> ${job.student_name} (${job.phone_number}) [SIM ${activeSim} - ${job.carrier}]`);
              } else {
                appendLog(`[Failed] -> ${job.phone_number}: ${sendResult.error || 'Radio error'}`);
              }

              // Anti-Ban Jitter Delay (+/- 800ms)
              const baseDelay = job.send_delay_ms || 2500;
              const jitter = Math.floor(Math.random() * 1600) - 800;
              await sleep(Math.max(1800, baseDelay + jitter));
            }
          }
        }
      } catch (err: any) {
        appendLog(`Poll warning: ${err.message}`);
      }
      await sleep(1500);
    }
  };

  // True Black OLED Screen Saver View
  if (isOledMode) {
    return (
      <TouchableOpacity
        activeOpacity={1}
        onPress={() => setIsOledMode(false)}
        style={styles.oledContainer}>
        <StatusBar hidden />
        <View style={styles.oledBox}>
          <Text style={styles.oledTitle}>⚡ AMOLED RUN MODE</Text>
          <Text style={styles.oledStat}>Engine: {isRunning ? 'DISPATCHING' : 'IDLE'}</Text>
          <Text style={styles.oledStat}>Sent Today: {sentToday}</Text>
          <Text style={styles.oledStat}>This Hour: {sentThisHour} / {hourlyCap}</Text>
          <Text style={styles.oledSub}>Tap screen to wake</Text>
        </View>
      </TouchableOpacity>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      <StatusBar barStyle="light-content" backgroundColor="#020617" />
      <ScrollView contentContainerStyle={styles.content}>
        <View style={styles.headerRow}>
          <View>
            <Text style={styles.title}>Student Messenger Gateway</Text>
            <Text style={styles.subtitle}>Direct Android SIM Sender | Sri Lanka</Text>
          </View>
          <TouchableOpacity onPress={() => setIsOledMode(true)} style={styles.oledBtn}>
            <Text style={styles.oledBtnText}>🌙 AMOLED</Text>
          </TouchableOpacity>
        </View>

        {/* Quota Stats Box */}
        <View style={styles.quotaRow}>
          <View style={styles.quotaBox}>
            <Text style={styles.quotaNum}>{sentToday}</Text>
            <Text style={styles.quotaLabel}>Sent Today</Text>
          </View>
          <View style={styles.quotaBox}>
            <Text style={styles.quotaNum}>{sentThisHour} / {hourlyCap}</Text>
            <Text style={styles.quotaLabel}>Hourly Cap</Text>
          </View>
        </View>

        <View style={styles.card}>
          <Text style={styles.sectionTitle}>1. Server Connection Mode</Text>
          <View style={styles.row}>
            {(['wifi', 'usb', 'remote'] as ServerMode[]).map(mode => (
              <TouchableOpacity
                key={mode}
                onPress={() => setServerMode(mode)}
                style={[styles.tabBtn, serverMode === mode && styles.tabBtnActive]}>
                <Text style={styles.tabText}>
                  {mode === 'wifi' ? 'Wi-Fi' : mode === 'usb' ? 'USB' : 'Cloud'}
                </Text>
              </TouchableOpacity>
            ))}
          </View>

          {serverMode === 'wifi' && (
            <TextInput
              style={styles.input}
              value={wifiUrl}
              onChangeText={setWifiUrl}
              placeholder="http://192.168.1.80:8000"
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
              placeholder="https://your-tunnel.trycloudflare.com"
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
              style={[styles.input, { width: 100 }]}
              value={pairingSecret}
              onChangeText={setPairingSecret}
              placeholder="Secret"
              placeholderTextColor="#64748b"
            />
          </View>

          <TouchableOpacity style={styles.pairBtn} onPress={pairDeviceWithServer}>
            <Text style={styles.pairBtnText}>
              {deviceToken ? '🔄 Re-Sync Device' : '⚡ 1-Tap Pair Device'}
            </Text>
          </TouchableOpacity>
        </View>

        <View style={styles.card}>
          <Text style={styles.sectionTitle}>2. SIM Cards Detected</Text>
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
            {isRunning ? '🛑 STOP SENDER ENGINE' : '🚀 START SENDER ENGINE'}
          </Text>
        </TouchableOpacity>

        <View style={styles.card}>
          <Text style={styles.sectionTitle}>Live Activity Log</Text>
          {logs.map((log, i) => (
            <Text key={i} style={styles.logLine}>{log}</Text>
          ))}
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#020617' },
  content: { padding: 16 },
  headerRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 },
  title: { fontSize: 18, fontWeight: '700', color: '#f8fafc' },
  subtitle: { fontSize: 11, color: '#10b981' },
  oledBtn: { backgroundColor: '#1e293b', paddingHorizontal: 10, paddingVertical: 6, borderRadius: 8 },
  oledBtnText: { color: '#94a3b8', fontSize: 11, fontWeight: 'bold' },
  quotaRow: { flexDirection: 'row', gap: 10, marginBottom: 12 },
  quotaBox: { flex: 1, backgroundColor: '#0f172a', padding: 10, borderRadius: 10, alignItems: 'center', borderWidth: 1, borderColor: '#1e293b' },
  quotaNum: { color: '#10b981', fontSize: 16, fontWeight: 'bold' },
  quotaLabel: { color: '#64748b', fontSize: 10, marginTop: 2 },
  card: { backgroundColor: '#0f172a', borderColor: '#1e293b', borderWidth: 1, borderRadius: 12, padding: 14, marginBottom: 12 },
  sectionTitle: { fontSize: 13, fontWeight: '700', color: '#e2e8f0', marginBottom: 8 },
  row: { flexDirection: 'row', alignItems: 'center', marginBottom: 8 },
  tabBtn: { flex: 1, paddingVertical: 8, backgroundColor: '#1e293b', borderRadius: 8, marginRight: 6, alignItems: 'center' },
  tabBtnActive: { backgroundColor: '#059669' },
  tabText: { color: '#f8fafc', fontSize: 11, fontWeight: '600' },
  input: { backgroundColor: '#020617', borderColor: '#334155', borderWidth: 1, borderRadius: 8, color: '#f8fafc', paddingHorizontal: 10, paddingVertical: 6, fontSize: 12, marginBottom: 8 },
  helperText: { color: '#94a3b8', fontSize: 11, marginBottom: 8 },
  pairBtn: { backgroundColor: '#3b82f6', paddingVertical: 10, borderRadius: 8, alignItems: 'center' },
  pairBtnText: { color: '#ffffff', fontWeight: '700', fontSize: 12 },
  simBtn: { flex: 1, paddingVertical: 9, backgroundColor: '#1e293b', borderRadius: 8, marginRight: 6, alignItems: 'center' },
  simBtnActive: { backgroundColor: '#10b981' },
  permBtn: { backgroundColor: '#f59e0b', paddingVertical: 9, borderRadius: 8, alignItems: 'center' },
  engineBtn: { paddingVertical: 14, borderRadius: 12, alignItems: 'center', marginBottom: 12 },
  engineStart: { backgroundColor: '#10b981' },
  engineStop: { backgroundColor: '#ef4444' },
  engineBtnText: { color: '#020617', fontWeight: '900', fontSize: 14 },
  logLine: { color: '#94a3b8', fontSize: 11, fontFamily: 'monospace', marginBottom: 3 },
  oledContainer: { flex: 1, backgroundColor: '#000000', justifyContent: 'center', alignItems: 'center' },
  oledBox: { alignItems: 'center', opacity: 0.5 },
  oledTitle: { color: '#ffffff', fontSize: 12, fontWeight: 'bold', marginBottom: 8 },
  oledStat: { color: '#94a3b8', fontSize: 13, marginVertical: 2 },
  oledSub: { color: '#475569', fontSize: 10, marginTop: 12 },
});
```

---

### Step 8: Test & Verify

1. Run migrations to ensure `scheduled_at` and `custom_payload` are active:
   ```bash
   python manage.py makemigrations core
   python manage.py migrate
   ```
2. Start server:
   ```bash
   python manage.py runserver 0.0.0.0:8000
   ```
3. Open `http://localhost:8000/campaigns/`:
   - Try the **Custom CSV** tab with test data (e.g. columns `name,phone,marks,fee`).
   - Notice the clickable dynamic buttons (`+{marks}`, `+{fee}`).
   - Leave SIM Slot on **⚡ Smart Auto-Route**: it will automatically use SIM 1 for `077/076/074` numbers and SIM 2 for `071/070` numbers!