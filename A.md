We will deliver all 4 features systematically:

1. **Quick Attendance / Student ID Barcode Kiosk & Instant SMS Alert** 🪪
2. **Recurring Automated Fee / Broadcast Scheduler Engine** (triggers automatically via Heartbeat with zero-cost background polling) 📅
3. **Visual Analytics & Sri Lankan Carrier Heatmap Dashboard** (Chart.js) 📊
4. **Canned SMS Templates & Quick-Insert Manager** 📝

---

### Step 1: Update `backend/core/models.py`

In `models.py`, we add:
* `index_number` to `Student` for barcode scanner / student ID card lookups.
* `AttendanceRecord` to log arrival/departure timestamps and link to the instant dispatched SMS job.
* `RecurringSchedule` for automated daily/weekly/monthly broadcasts (e.g. fee reminders).

Replace your **`backend/core/models.py`** with the complete code below:

```python
import uuid
import secrets
from datetime import timedelta
from django.db import models
from django.utils import timezone


class Student(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    index_number = models.CharField(max_length=50, blank=True, default='', db_index=True, help_text="Barcode / Student ID Card Number")
    full_name = models.CharField(max_length=150, db_index=True)
    phone_e164 = models.CharField(max_length=20, unique=True, db_index=True)
    class_name = models.CharField(max_length=100, blank=True, default='', db_index=True)
    is_active = models.BooleanField(default=True)
    is_opted_out = models.BooleanField(default=False)
    opted_out_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['full_name']
        indexes = [
            models.Index(fields=['is_active', 'is_opted_out']),
            models.Index(fields=['index_number']),
        ]

    def __str__(self):
        idx_str = f" [{self.index_number}]" if self.index_number else ""
        return f"{self.full_name}{idx_str} ({self.phone_e164})"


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

    # Telemetry
    battery_level = models.IntegerField(default=100)
    battery_temp = models.FloatField(default=25.0)
    is_charging = models.BooleanField(default=False)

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
    sim_slot = models.IntegerField(default=0)  # 0 = Smart Auto-Route, 1 = SIM 1, 2 = SIM 2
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
    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name='jobs', null=True, blank=True)
    student = models.ForeignKey(Student, on_delete=models.SET_NULL, null=True, blank=True, related_name='sms_jobs')
    phone_number = models.CharField(max_length=20, db_index=True)
    rendered_message = models.TextField()
    custom_payload = models.JSONField(default=dict, blank=True)
    assigned_sim_slot = models.IntegerField(default=1)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending', db_index=True)
    priority = models.IntegerField(default=10, db_index=True)  # 1 = Instant/Attendance/AutoReply, 5 = Direct SMS, 10 = Broadcast
    retry_count = models.IntegerField(default=0)
    error_message = models.TextField(blank=True, default='')
    claimed_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['priority', 'created_at']
        indexes = [
            models.Index(fields=['status', 'priority', 'created_at']),
            models.Index(fields=['campaign', 'status']),
            models.Index(fields=['phone_number']),
        ]

    @property
    def whatsapp_url(self) -> str:
        import urllib.parse
        clean = self.phone_number.replace('+', '').replace(' ', '')
        text = urllib.parse.quote(self.rendered_message)
        return f"https://wa.me/{clean}?text={text}"

    def __str__(self):
        return f"Job {self.phone_number} [{self.status}] (P{self.priority})"


class AutoReplyRule(models.Model):
    MATCH_CHOICES = [
        ('exact', 'Exact Keyword Match'),
        ('contains', 'Message Contains Keyword'),
        ('starts_with', 'Message Starts With Keyword'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    keyword = models.CharField(max_length=60, db_index=True)
    match_type = models.CharField(max_length=20, choices=MATCH_CHOICES, default='exact')
    response_template = models.TextField()
    is_active = models.BooleanField(default=True, db_index=True)
    cooldown_minutes = models.IntegerField(default=15)
    trigger_count = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['keyword']

    def __str__(self):
        return f"AutoReply [{self.keyword}] ({self.match_type})"


class InboundMessage(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    device = models.ForeignKey(Device, on_delete=models.SET_NULL, null=True, blank=True, related_name='inbound_messages')
    student = models.ForeignKey(Student, on_delete=models.SET_NULL, null=True, blank=True, related_name='inbound_messages')
    sender_phone = models.CharField(max_length=20, db_index=True)
    message_body = models.TextField()
    received_at = models.DateTimeField(default=timezone.now, db_index=True)
    is_read = models.BooleanField(default=False)
    is_opt_out = models.BooleanField(default=False)
    auto_replied = models.BooleanField(default=False)
    reply_job = models.ForeignKey(SendingJob, on_delete=models.SET_NULL, null=True, blank=True, related_name='inbound_trigger')

    class Meta:
        ordering = ['-received_at']

    def __str__(self):
        return f"From {self.sender_phone}: {self.message_body[:30]}"


class MessageTemplate(models.Model):
    CATEGORY_CHOICES = [
        ('general', 'General Announcement'),
        ('fees', 'Fee / Payment Reminder'),
        ('attendance', 'Attendance & Absence'),
        ('exam', 'Exam / Test Results'),
        ('holiday', 'Holiday / Cancellation'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(max_length=120)
    category = models.CharField(max_length=30, choices=CATEGORY_CHOICES, default='general')
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['title']

    def __str__(self):
        return f"{self.title} ({self.category})"


class AttendanceRecord(models.Model):
    STATUS_CHOICES = [
        ('present', 'Present / Arrived'),
        ('departed', 'Departed / Left'),
        ('late', 'Late Arrival'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='attendance_records')
    scanned_at = models.DateTimeField(default=timezone.now, db_index=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='present')
    sms_job = models.ForeignKey(SendingJob, on_delete=models.SET_NULL, null=True, blank=True, related_name='attendance_entry')

    class Meta:
        ordering = ['-scanned_at']

    def __str__(self):
        return f"{self.student.full_name} - {self.status} at {self.scanned_at.strftime('%H:%M')}"


class RecurringSchedule(models.Model):
    FREQ_CHOICES = [
        ('daily', 'Daily'),
        ('weekly', 'Weekly (Specific Day)'),
        ('monthly', 'Monthly (Specific Date)'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(max_length=150)
    frequency = models.CharField(max_length=20, choices=FREQ_CHOICES, default='monthly')
    day_of_month = models.IntegerField(default=1, help_text="1 to 28 for monthly schedules")
    day_of_week = models.IntegerField(default=0, help_text="0=Monday, 6=Sunday for weekly")
    time_of_day = models.TimeField(help_text="Time to send SMS, e.g. 09:00:00")
    
    target_group = models.ForeignKey(Group, on_delete=models.CASCADE, null=True, blank=True, help_text="Leave blank to target ALL students")
    message_template = models.TextField(help_text="Variables: {name}, {class_name}, {phone}")
    sim_slot = models.IntegerField(default=0)  # 0 = Smart Auto-Route
    is_active = models.BooleanField(default=True, db_index=True)
    last_run = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['title']

    def __str__(self):
        return f"{self.title} [{self.frequency}]"
```

---

### Step 2: Update `backend/core/api.py`

In `api.py`, we enhance the heartbeat endpoint so every 10-second ping from the Android phone checks for scheduled broadcasts AND evaluates **Recurring Schedules** (triggering automated monthly fee reminders or class broadcasts automatically with **zero paid cron services**).

Replace your **`backend/core/api.py`** with this updated code:

```python
import uuid
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta

from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from ninja import NinjaAPI, Schema
from ninja.security import HttpBearer

from .models import (
    Device,
    Campaign,
    SendingJob,
    Student,
    InboundMessage,
    AutoReplyRule,
    RecurringSchedule,
)
from .utils import (
    detect_sri_lankan_carrier,
    normalize_sri_lankan_phone,
    render_personalized_message,
)


api = NinjaAPI(
    title="Student Messenger Gateway API",
    version="2.3.0",
    description="High-performance, zero-cost Android SMS Companion Gateway API",
)


# ---------------------------------------------------------------------------
# Security / Bearer Authentication
# ---------------------------------------------------------------------------
class DeviceBearer(HttpBearer):
    def authenticate(self, request, token):
        if not token:
            return None
        device = Device.objects.filter(device_token=token).first()
        if device:
            device.last_seen = timezone.now()
            device.is_online = True
            device.save(update_fields=["last_seen", "is_online"])
            return device
        return None


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------
class SimCardSchema(Schema):
    slotIndex: int
    subscriptionId: int
    carrierName: str
    number: Optional[str] = ""


class DeviceRegisterSchema(Schema):
    name: str
    android_version: Optional[str] = "Android"
    phone_model: Optional[str] = ""
    pairing_secret: str
    existing_token: Optional[str] = None
    sim_cards: Optional[List[SimCardSchema]] = []


class DeviceRegisterResponse(Schema):
    status: str
    device_token: str
    name: str
    selected_sim_slot: int
    send_delay_ms: int


class HeartbeatSchema(Schema):
    battery_level: Optional[int] = 100
    battery_temp: Optional[float] = 25.0
    is_charging: Optional[bool] = False
    sim_slots_active: Optional[int] = None


class HeartbeatResponse(Schema):
    status: str
    active_campaigns: int
    pending_jobs_count: int


class JobClaimPayload(Schema):
    batch_size: Optional[int] = 1
    sim_slot: Optional[int] = 1


class ClaimedJobItem(Schema):
    job_id: str
    phone_number: str
    student_name: str
    message: str
    sim_slot: int
    carrier: str
    send_delay_ms: int


class JobClaimResponse(Schema):
    jobs: List[ClaimedJobItem]


class JobResultPayload(Schema):
    status: str
    error_message: Optional[str] = ""


class InboundSmsPayload(Schema):
    sender: str
    message: str
    timestamp: Optional[int] = None


class GenericStatusResponse(Schema):
    status: str
    message: Optional[str] = ""


# ---------------------------------------------------------------------------
# Recurring Schedule Processor (Runs on Heartbeat with 0 Cost)
# ---------------------------------------------------------------------------
def process_recurring_schedules(now: datetime):
    today = now.date()
    current_time = now.time()

    active_schedules = RecurringSchedule.objects.filter(is_active=True)
    for sched in active_schedules:
        should_run = False

        if sched.last_run and sched.last_run.date() == today:
            continue

        if current_time >= sched.time_of_day:
            if sched.frequency == 'daily':
                should_run = True
            elif sched.frequency == 'weekly' and today.weekday() == sched.day_of_week:
                should_run = True
            elif sched.frequency == 'monthly' and today.day == sched.day_of_month:
                should_run = True

        if should_run:
            with transaction.atomic():
                campaign = Campaign.objects.create(
                    title=f"[Auto] {sched.title} - {today.strftime('%b %d')}",
                    message_template=sched.message_template,
                    status="running",
                    device=None,  # Pooled across all online phones
                    sim_slot=sched.sim_slot,
                )

                students = sched.target_group.students.filter(is_active=True, is_opted_out=False) if sched.target_group else Student.objects.filter(is_active=True, is_opted_out=False)
                jobs = []
                for s in students:
                    rendered = render_personalized_message(sched.message_template, student_or_name=s)
                    jobs.append(
                        SendingJob(
                            campaign=campaign,
                            student=s,
                            phone_number=s.phone_e164,
                            rendered_message=rendered,
                            status="pending",
                            priority=10,
                        )
                    )

                if jobs:
                    SendingJob.objects.bulk_create(jobs)
                    campaign.total_recipients = len(jobs)
                    campaign.save(update_fields=["total_recipients"])

                sched.last_run = now
                sched.save(update_fields=["last_run"])


# ---------------------------------------------------------------------------
# 1. Device Registration / Pairing
# ---------------------------------------------------------------------------
@api.post("/device/register", response=DeviceRegisterResponse)
def register_device(request, payload: DeviceRegisterSchema):
    if payload.pairing_secret != "SM-2025":
        return api.create_response(
            request,
            {"detail": "Invalid pairing secret. Enter SM-2025 in the app."},
            status=401,
        )

    device = None
    if payload.existing_token:
        device = Device.objects.filter(device_token=payload.existing_token).first()

    sim_data = [s.dict() for s in (payload.sim_cards or [])]

    if not device:
        token = "dev_" + uuid.uuid4().hex[:28]
        device = Device.objects.create(
            name=payload.name or payload.phone_model or "Android SMS Gateway",
            android_version=payload.android_version or "Android",
            device_token=token,
            sim_cards_json=sim_data,
            last_seen=timezone.now(),
            is_online=True,
        )
    else:
        if payload.name:
            device.name = payload.name
        device.android_version = payload.android_version or device.android_version
        device.sim_cards_json = sim_data
        device.last_seen = timezone.now()
        device.is_online = True
        device.save()

    return {
        "status": "paired",
        "device_token": device.device_token,
        "name": device.name,
        "selected_sim_slot": device.selected_sim_slot,
        "send_delay_ms": getattr(device, "send_delay_ms", 2000),
    }


# ---------------------------------------------------------------------------
# 2. Heartbeat & Live Telemetry Keepalive
# ---------------------------------------------------------------------------
@api.post("/device/heartbeat", response=HeartbeatResponse, auth=DeviceBearer())
def device_heartbeat(request, payload: HeartbeatSchema):
    device = request.auth
    now = timezone.now()

    if payload.battery_level is not None:
        device.battery_level = payload.battery_level
    if payload.battery_temp is not None:
        device.battery_temp = payload.battery_temp
    if payload.is_charging is not None:
        device.is_charging = payload.is_charging
    device.last_seen = now
    device.save(update_fields=["battery_level", "battery_temp", "is_charging", "last_seen"])

    # Unlock scheduled broadcasts
    Campaign.objects.filter(
        status="scheduled",
        scheduled_at__isnull=False,
        scheduled_at__lte=now,
    ).update(status="running")

    # Process Recurring Auto Schedules
    try:
        process_recurring_schedules(now)
    except Exception:
        pass

    active_campaigns = Campaign.objects.filter(status="running").count()
    pending_jobs = SendingJob.objects.filter(
        status="pending"
    ).filter(Q(campaign__status="running") | Q(campaign__isnull=True)).count()

    return {
        "status": "healthy",
        "active_campaigns": active_campaigns,
        "pending_jobs_count": pending_jobs,
    }


# ---------------------------------------------------------------------------
# 3. Two-Phase Atomic Multi-Device Job Claiming
# ---------------------------------------------------------------------------
@api.post("/device/jobs/claim", response=JobClaimResponse, auth=DeviceBearer())
def claim_jobs(request, payload: JobClaimPayload):
    device = request.auth
    now = timezone.now()
    batch_size = max(1, min(payload.batch_size or 1, 10))

    with transaction.atomic():
        Campaign.objects.filter(
            status="scheduled",
            scheduled_at__isnull=False,
            scheduled_at__lte=now,
        ).update(status="running")

        candidate_ids = list(
            SendingJob.objects.filter(status="pending")
            .filter(Q(campaign__status="running") | Q(campaign__isnull=True))
            .filter(Q(campaign__device__isnull=True) | Q(campaign__device=device))
            .order_by("priority", "created_at")
            .values_list("id", flat=True)[:batch_size]
        )

        if not candidate_ids:
            return {"jobs": []}

        claimed_jobs = list(
            SendingJob.objects.select_for_update(of=("self",), skip_locked=True)
            .filter(id__in=candidate_ids, status="pending")
            .select_related("campaign")
        )

        if not claimed_jobs:
            return {"jobs": []}

        response_items: List[ClaimedJobItem] = []

        for job in claimed_jobs:
            job.status = "claimed"
            job.claimed_at = now

            carrier_info = detect_sri_lankan_carrier(job.phone_number)
            carrier_name = carrier_info.get("name", "Cellular")

            camp_sim = job.campaign.sim_slot if job.campaign else 0
            if camp_sim == 0:
                assigned_sim = carrier_info.get("recommended_sim", 1)
            elif camp_sim in (1, 2):
                assigned_sim = camp_sim
            else:
                assigned_sim = device.selected_sim_slot or 1

            job.assigned_sim_slot = assigned_sim
            job.save(update_fields=["status", "claimed_at", "assigned_sim_slot"])

            student_name = "Student"
            if job.student_id:
                student_obj = Student.objects.filter(id=job.student_id).first()
                if student_obj and student_obj.full_name:
                    student_name = student_obj.full_name
            elif isinstance(job.custom_payload, dict):
                student_name = (
                    job.custom_payload.get("name")
                    or job.custom_payload.get("full_name")
                    or job.custom_payload.get("student_name")
                    or "Student"
                )

            response_items.append(
                ClaimedJobItem(
                    job_id=str(job.id),
                    phone_number=job.phone_number,
                    student_name=student_name,
                    message=job.rendered_message,
                    sim_slot=assigned_sim,
                    carrier=carrier_name,
                    send_delay_ms=getattr(device, "send_delay_ms", 2000),
                )
            )

        return {"jobs": response_items}


# ---------------------------------------------------------------------------
# 4. Delivery Result Reporting
# ---------------------------------------------------------------------------
@api.post("/device/jobs/{job_id}/result", response=GenericStatusResponse, auth=DeviceBearer())
def report_job_result(request, job_id: str, payload: JobResultPayload):
    job = get_object_or_404(SendingJob, id=job_id)

    status_val = payload.status.lower()
    update_fields = ["status", "error_message", "completed_at"]

    if status_val in ("delivered", "submitted"):
        job.status = "delivered"
        job.error_message = ""
    else:
        job.status = "failed"
        job.error_message = payload.error_message or "Radio dispatch failure"

    job.completed_at = timezone.now()
    job.save(update_fields=update_fields)

    if job.campaign:
        campaign = job.campaign
        delivered = campaign.jobs.filter(status__in=["delivered", "submitted"]).count()
        failed = campaign.jobs.filter(status="failed").count()
        pending = campaign.jobs.filter(status__in=["pending", "claimed"]).count()

        campaign.sent_count = delivered
        campaign.failed_count = failed

        if pending == 0 and campaign.status == "running":
            campaign.status = "completed"

        campaign.save(update_fields=["sent_count", "failed_count", "status"])

    return {"status": "ok", "message": f"Job {job_id} updated to {job.status}"}


# ---------------------------------------------------------------------------
# 5. Inbound SMS Sync + Smart Auto-Reply Engine
# ---------------------------------------------------------------------------
@api.post("/device/inbox/sync", response=GenericStatusResponse, auth=DeviceBearer())
def sync_inbound_sms(request, payload: InboundSmsPayload):
    device = request.auth
    raw_body = payload.message.strip()
    body_upper = raw_body.upper()
    norm_phone = normalize_sri_lankan_phone(payload.sender) or payload.sender
    student = Student.objects.filter(phone_e164=norm_phone).first()

    is_stop = body_upper in ("STOP", "UNSUBSCRIBE", "OPT OUT", "OPTOUT", "BLOCK")
    if is_stop and student:
        student.is_opted_out = True
        student.opted_out_at = timezone.now()
        student.save(update_fields=["is_opted_out", "opted_out_at"])

    inbound_record = InboundMessage.objects.create(
        device=device,
        student=student,
        sender_phone=norm_phone,
        message_body=raw_body,
        is_opt_out=is_stop,
    )

    if is_stop:
        return {"status": "ok", "message": "Opt-out recorded"}

    active_rules = AutoReplyRule.objects.filter(is_active=True)
    matched_rule = None

    for rule in active_rules:
        kw = rule.keyword.strip().upper()
        if not kw:
            continue
        if rule.match_type == "exact" and body_upper == kw:
            matched_rule = rule
            break
        elif rule.match_type == "starts_with" and body_upper.startswith(kw):
            matched_rule = rule
            break
        elif rule.match_type == "contains" and kw in body_upper:
            matched_rule = rule
            break

    if matched_rule:
        now = timezone.now()
        cooldown_cutoff = now - timedelta(minutes=matched_rule.cooldown_minutes)

        recent_reply = SendingJob.objects.filter(
            phone_number=norm_phone,
            created_at__gte=cooldown_cutoff,
            inbound_trigger__isnull=False,
        ).exists()

        if not recent_reply:
            student_context = {
                "name": student.full_name.split()[0] if student and student.full_name else "Student/Parent",
                "full_name": student.full_name if student else "Parent",
                "phone": norm_phone,
                "class_name": student.class_name if student else "General",
            }
            reply_text = render_personalized_message(matched_rule.response_template, student_context)

            carrier_info = detect_sri_lankan_carrier(norm_phone)
            assigned_sim = carrier_info.get("recommended_sim", 1)

            reply_job = SendingJob.objects.create(
                campaign=None,
                student=student,
                phone_number=norm_phone,
                rendered_message=reply_text,
                assigned_sim_slot=assigned_sim,
                status="pending",
                priority=1,  # Top priority
            )

            inbound_record.auto_replied = True
            inbound_record.reply_job = reply_job
            inbound_record.save(update_fields=["auto_replied", "reply_job"])

            matched_rule.trigger_count += 1
            matched_rule.save(update_fields=["trigger_count"])

    return {"status": "ok", "message": "Inbound SMS processed"}
```

---

### Step 3: Run Database Migrations

Run in PowerShell:

```powershell
cd C:\student-messenger\backend
venv\Scripts\python.exe manage.py makemigrations
venv\Scripts\python.exe manage.py migrate
```

---

### Step 4: Update `backend/core/views.py`

In `views.py`, we implement:
* `attendance_view` & `record_attendance`: Kiosk attendance check-in that fires an immediate Priority 1 SMS.
* `analytics_view`: Aggregates carrier split (Dialog vs Mobitel vs Airtel vs Hutch), hourly delivery volume, device telemetry health, and keyword triggers.
* `schedules_view`: Manage automated recurring broadcasts (daily/weekly/monthly).
* `templates_view`: Manage reusable SMS templates.

Replace your **`backend/core/views.py`** with this updated code:

```python
import csv
import io
import re
from datetime import datetime, timedelta
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q, Count, Max
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone

from .models import (
    Student,
    Group,
    Device,
    Campaign,
    SendingJob,
    InboundMessage,
    MessageTemplate,
    AutoReplyRule,
    AttendanceRecord,
    RecurringSchedule,
)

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
    devices = Device.objects.all().order_by('-last_seen')
    primary_device = devices.first()
    recent_campaigns = Campaign.objects.select_related('device')[:6]
    groups = Group.objects.all()

    job_stats = SendingJob.objects.values('status').annotate(count=Count('id'))
    stats_map = {item['status']: item['count'] for item in job_stats}

    unread_inbox_count = InboundMessage.objects.filter(is_read=False).count()
    active_autoreplies_count = AutoReplyRule.objects.filter(is_active=True).count()
    today_attendance_count = AttendanceRecord.objects.filter(scanned_at__date=timezone.now().date()).count()

    context = {
        'total_students': total_students,
        'total_groups': total_groups,
        'devices': devices,
        'primary_device': primary_device,
        'groups': groups,
        'recent_campaigns': recent_campaigns,
        'sent_jobs': stats_map.get('submitted', 0) + stats_map.get('delivered', 0),
        'pending_jobs': stats_map.get('pending', 0) + stats_map.get('claimed', 0),
        'failed_jobs': stats_map.get('failed', 0),
        'unread_inbox_count': unread_inbox_count,
        'active_autoreplies_count': active_autoreplies_count,
        'today_attendance_count': today_attendance_count,
        'local_ip': get_local_lan_ip(),
    }
    return render(request, 'core/dashboard.html', context)


# ---------------------------------------------------------------------------
# Visual Analytics & Carrier Heatmap Dashboard
# ---------------------------------------------------------------------------
@login_required
def analytics_view(request):
    all_students = Student.objects.filter(is_active=True)
    carrier_counts = {'Dialog': 0, 'Mobitel': 0, 'Airtel': 0, 'Hutch': 0, 'Other': 0}
    for s in all_students:
        c = detect_sri_lankan_carrier(s.phone_e164).get('name', 'Other')
        carrier_counts[c] = carrier_counts.get(c, 0) + 1

    # Hourly Throughput past 24 hours
    now = timezone.now()
    since_24h = now - timedelta(hours=24)
    recent_jobs = SendingJob.objects.filter(created_at__gte=since_24h)

    delivered_count = recent_jobs.filter(status__in=['delivered', 'submitted']).count()
    failed_count = recent_jobs.filter(status='failed').count()
    pending_count = recent_jobs.filter(status__in=['pending', 'claimed']).count()

    top_keywords = AutoReplyRule.objects.order_by('-trigger_count')[:5]
    devices = Device.objects.all()

    return render(request, 'core/analytics.html', {
        'carrier_counts': carrier_counts,
        'delivered_count': delivered_count,
        'failed_count': failed_count,
        'pending_count': pending_count,
        'top_keywords': top_keywords,
        'devices': devices,
        'local_ip': get_local_lan_ip(),
    })


# ---------------------------------------------------------------------------
# Attendance Kiosk & Instant Parent Arrival SMS Alert
# ---------------------------------------------------------------------------
@login_required
def attendance_view(request):
    today = timezone.now().date()
    records = AttendanceRecord.objects.select_related('student', 'sms_job').filter(scanned_at__date=today).order_by('-scanned_at')
    return render(request, 'core/attendance.html', {
        'records': records,
        'today': today,
        'local_ip': get_local_lan_ip(),
    })


@login_required
def record_attendance(request):
    if request.method == 'POST':
        scan_input = request.POST.get('scan_input', '').strip()
        status_type = request.POST.get('status', 'present')
        send_sms_flag = request.POST.get('send_sms', '1') == '1'
        custom_message = request.POST.get('custom_message', '').strip()

        if not scan_input:
            return JsonResponse({'status': 'error', 'message': 'No student ID or phone entered.'}, status=400)

        norm_phone = normalize_sri_lankan_phone(scan_input)
        student = Student.objects.filter(
            Q(index_number__iexact=scan_input) |
            Q(phone_e164=norm_phone if norm_phone else 'none') |
            Q(full_name__iexact=scan_input)
        ).first()

        if not student:
            return JsonResponse({'status': 'error', 'message': f"Student not found for '{scan_input}'."}, status=404)

        now = timezone.now()
        record = AttendanceRecord.objects.create(
            student=student,
            scanned_at=now,
            status=status_type,
        )

        sms_job = None
        if send_sms_flag and student.phone_e164 and not student.is_opted_out:
            default_template = custom_message or (
                "Dear Parent, your child {name} has safely arrived at class at {time}."
                if status_type == 'present' else
                "Dear Parent, your child {name} has departed from class at {time}."
            )
            time_str = now.strftime("%I:%M %p")
            text = render_personalized_message(default_template, student_or_name=student, custom_payload={'time': time_str})

            carrier_info = detect_sri_lankan_carrier(student.phone_e164)
            sms_job = SendingJob.objects.create(
                campaign=None,
                student=student,
                phone_number=student.phone_e164,
                rendered_message=text,
                assigned_sim_slot=carrier_info.get('recommended_sim', 1),
                status='pending',
                priority=1,  # Attendance top priority
            )
            record.sms_job = sms_job
            record.save(update_fields=['sms_job'])

        return JsonResponse({
            'status': 'success',
            'student_name': student.full_name,
            'index_number': student.index_number or 'N/A',
            'phone': student.phone_e164,
            'time': now.strftime("%I:%M:%S %p"),
            'status_type': record.get_status_display(),
            'sms_dispatched': bool(sms_job),
        })
    return redirect('attendance')


# ---------------------------------------------------------------------------
# Recurring Scheduled Automated Fee / Class Reminders
# ---------------------------------------------------------------------------
@login_required
def schedules_view(request):
    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'create_schedule':
            title = request.POST.get('title', '').strip()
            frequency = request.POST.get('frequency', 'monthly')
            day_of_month = int(request.POST.get('day_of_month', 1))
            day_of_week = int(request.POST.get('day_of_week', 0))
            time_str = request.POST.get('time_of_day', '09:00')
            group_id = request.POST.get('group_id')
            template_text = request.POST.get('message_template', '').strip()

            if title and template_text:
                time_obj = datetime.strptime(time_str, "%H:%M").time()
                group = Group.objects.filter(id=group_id).first() if group_id else None
                RecurringSchedule.objects.create(
                    title=title,
                    frequency=frequency,
                    day_of_month=day_of_month,
                    day_of_week=day_of_week,
                    time_of_day=time_obj,
                    target_group=group,
                    message_template=template_text,
                )
                messages.success(request, f"Recurring schedule '{title}' created successfully!")

        elif action == 'toggle_schedule':
            sched = get_object_or_404(RecurringSchedule, id=request.POST.get('schedule_id'))
            sched.is_active = not sched.is_active
            sched.save(update_fields=['is_active'])
            messages.success(request, f"Schedule '{sched.title}' updated.")

        elif action == 'delete_schedule':
            RecurringSchedule.objects.filter(id=request.POST.get('schedule_id')).delete()
            messages.success(request, "Schedule deleted.")

        return redirect('schedules')

    schedules = RecurringSchedule.objects.select_related('target_group').all()
    groups = Group.objects.all()
    return render(request, 'core/schedules.html', {
        'schedules': schedules,
        'groups': groups,
        'local_ip': get_local_lan_ip(),
    })


# ---------------------------------------------------------------------------
# SMS Message Templates & Canned Responses
# ---------------------------------------------------------------------------
@login_required
def templates_view(request):
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'create_template':
            title = request.POST.get('title', '').strip()
            category = request.POST.get('category', 'general')
            content = request.POST.get('content', '').strip()
            if title and content:
                MessageTemplate.objects.create(title=title, category=category, content=content)
                messages.success(request, f"Template '{title}' created.")
        elif action == 'delete_template':
            MessageTemplate.objects.filter(id=request.POST.get('template_id')).delete()
            messages.success(request, "Template removed.")
        return redirect('templates')

    templates = MessageTemplate.objects.all()
    return render(request, 'core/templates_list.html', {
        'templates': templates,
        'local_ip': get_local_lan_ip(),
    })


# ---------------------------------------------------------------------------
# Direct 1-to-1 Chat & Inbound SMS Inbox
# ---------------------------------------------------------------------------
@login_required
def inbox_view(request, student_id=None):
    students = Student.objects.annotate(
        last_outbound=Max('sms_jobs__created_at'),
        last_inbound=Max('inbound_messages__received_at')
    ).filter(
        Q(sms_jobs__isnull=False) | Q(inbound_messages__isnull=False)
    ).distinct().order_by('-last_inbound', '-last_outbound')

    selected_student = None
    conversation = []

    if student_id:
        selected_student = get_object_or_404(Student, id=student_id)
    elif students.exists():
        selected_student = students.first()

    if selected_student:
        InboundMessage.objects.filter(student=selected_student, is_read=False).update(is_read=True)

        outbound = list(selected_student.sms_jobs.all().order_by('created_at'))
        inbound = list(selected_student.inbound_messages.all().order_by('received_at'))

        for msg in outbound:
            conversation.append({
                'type': 'outbound',
                'body': msg.rendered_message,
                'status': msg.status,
                'timestamp': msg.created_at,
                'sim_slot': msg.assigned_sim_slot,
                'whatsapp_url': msg.whatsapp_url,
            })

        for msg in inbound:
            conversation.append({
                'type': 'inbound',
                'body': msg.message_body,
                'status': 'received',
                'timestamp': msg.received_at,
                'is_opt_out': msg.is_opt_out,
                'auto_replied': msg.auto_replied,
            })

        conversation.sort(key=lambda x: x['timestamp'])

    devices = Device.objects.all()
    primary_device = devices.first()
    canned_templates = MessageTemplate.objects.all()

    return render(request, 'core/inbox.html', {
        'students': students[:100],
        'selected_student': selected_student,
        'conversation': conversation,
        'devices': devices,
        'primary_device': primary_device,
        'canned_templates': canned_templates,
        'local_ip': get_local_lan_ip(),
    })


@login_required
def send_direct_sms(request):
    if request.method == 'POST':
        student_id = request.POST.get('student_id')
        raw_phone = request.POST.get('phone_number', '').strip()
        message_text = request.POST.get('message', '').strip()
        sim_slot = int(request.POST.get('sim_slot', 1))

        if not message_text:
            messages.error(request, "Message cannot be empty.")
            return redirect('inbox')

        student = None
        phone_e164 = None

        if student_id:
            student = get_object_or_404(Student, id=student_id)
            phone_e164 = student.phone_e164
        elif raw_phone:
            phone_e164 = normalize_sri_lankan_phone(raw_phone)

        if not phone_e164:
            messages.error(request, "Invalid recipient phone number.")
            return redirect('inbox')

        SendingJob.objects.create(
            campaign=None,
            student=student,
            phone_number=phone_e164,
            rendered_message=message_text,
            assigned_sim_slot=sim_slot,
            status='pending',
            priority=5,
        )

        messages.success(request, f"Direct SMS queued for {phone_e164}.")
        if student:
            return redirect('inbox_student', student_id=student.id)
    return redirect('inbox')


# ---------------------------------------------------------------------------
# Smart Auto-Reply Bot
# ---------------------------------------------------------------------------
@login_required
def autoreply_view(request):
    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'create_rule':
            keyword = request.POST.get('keyword', '').strip().upper()
            match_type = request.POST.get('match_type', 'exact')
            response_template = request.POST.get('response_template', '').strip()
            cooldown_minutes = int(request.POST.get('cooldown_minutes', 15))

            if not keyword or not response_template:
                messages.error(request, "Keyword and response message cannot be empty.")
            else:
                AutoReplyRule.objects.create(
                    keyword=keyword,
                    match_type=match_type,
                    response_template=response_template,
                    cooldown_minutes=cooldown_minutes,
                )
                messages.success(request, f"Auto-Reply rule for '{keyword}' created successfully!")

        elif action == 'toggle_rule':
            rule = get_object_or_404(AutoReplyRule, id=request.POST.get('rule_id'))
            rule.is_active = not rule.is_active
            rule.save(update_fields=['is_active'])
            status_text = "activated" if rule.is_active else "paused"
            messages.success(request, f"Rule '{rule.keyword}' has been {status_text}.")

        elif action == 'delete_rule':
            rule = get_object_or_404(AutoReplyRule, id=request.POST.get('rule_id'))
            keyword = rule.keyword
            rule.delete()
            messages.success(request, f"Rule '{keyword}' has been deleted.")

        return redirect('autoreply')

    rules = AutoReplyRule.objects.all()
    return render(request, 'core/autoreply.html', {
        'rules': rules,
        'local_ip': get_local_lan_ip(),
    })


# ---------------------------------------------------------------------------
# Campaigns & Broadcast Queue
# ---------------------------------------------------------------------------
@login_required
def campaigns_view(request):
    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'launch_campaign':
            title = request.POST.get('title', '').strip() or "Instant SMS Broadcast"
            message_template = request.POST.get('message_template', '').strip()
            device_id = request.POST.get('device_id', '').strip()
            sim_slot = int(request.POST.get('sim_slot', 0))
            schedule_str = request.POST.get('scheduled_at', '').strip()

            recipient_type = request.POST.get('recipient_type', 'paste')
            group_ids = request.POST.getlist('group_ids')
            student_ids = request.POST.getlist('student_ids')
            send_all = request.POST.get('send_all') == '1'
            raw_pasted_numbers = request.POST.get('raw_pasted_numbers', '').strip()
            auto_save = request.POST.get('auto_save_numbers') == '1'
            custom_class_tag = request.POST.get('custom_class_tag', '').strip()
            sheet_file = request.FILES.get('csv_file')

            if not message_template:
                messages.error(request, "Message content cannot be empty.")
                return redirect('campaigns')

            scheduled_at = None
            initial_status = 'running'
            if schedule_str:
                try:
                    scheduled_at = timezone.make_aware(datetime.fromisoformat(schedule_str))
                    if scheduled_at > timezone.now():
                        initial_status = 'scheduled'
                except Exception:
                    scheduled_at = None

            device = Device.objects.filter(id=device_id).first() if device_id else None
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

                if recipient_type == 'csv' and sheet_file:
                    rows = parse_tabular_file(sheet_file)
                    for row in rows:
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
                                priority=10,
                            )
                        )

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
                                    priority=10,
                                )
                            )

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
                                priority=10,
                            )
                        )

                if not jobs_to_create:
                    messages.error(request, "No valid phone numbers found for this broadcast.")
                    campaign.delete()
                    return redirect('campaigns')

                SendingJob.objects.bulk_create(jobs_to_create)
                campaign.total_recipients = len(jobs_to_create)
                campaign.save(update_fields=['total_recipients'])

            gateway_name = device.name if device else "Dynamic Device Pool"
            status_msg = f"scheduled for {scheduled_at.strftime('%b %d, %I:%M %p')}" if initial_status == 'scheduled' else "queued for immediate delivery!"
            messages.success(request, f"Campaign '{campaign.title}' created with {len(jobs_to_create)} SMS jobs [{gateway_name}] {status_msg}")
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
def campaign_jobs_modal(request, campaign_id):
    campaign = get_object_or_404(Campaign, id=campaign_id)
    jobs = campaign.jobs.select_related('student').all().order_by('created_at')
    return render(request, 'core/partials/campaign_jobs_modal.html', {
        'campaign': campaign,
        'jobs': jobs,
    })


# ---------------------------------------------------------------------------
# Students & Excel/CSV Importer
# ---------------------------------------------------------------------------
def parse_tabular_file(uploaded_file):
    filename = uploaded_file.name.lower()
    rows = []

    if filename.endswith('.xlsx'):
        try:
            import openpyxl
            wb = openpyxl.load_workbook(uploaded_file, data_only=True)
            sheet = wb.active
            headers = [str(cell.value or '').strip() for cell in sheet[1]]
            for r in sheet.iter_rows(min_row=2, values_only=True):
                row_dict = {}
                for idx, val in enumerate(r):
                    if idx < len(headers) and headers[idx]:
                        row_dict[headers[idx]] = str(val or '').strip()
                if any(row_dict.values()):
                    rows.append(row_dict)
            return rows
        except Exception:
            pass

    decoded = uploaded_file.read().decode('utf-8-sig', errors='ignore')
    reader = csv.DictReader(io.StringIO(decoded))
    for row in reader:
        rows.append({k.strip(): str(v or '').strip() for k, v in row.items() if k})
    return rows


@login_required
def students_view(request):
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'add_student':
            full_name = request.POST.get('full_name', '').strip()
            index_number = request.POST.get('index_number', '').strip()
            raw_phone = request.POST.get('phone', '').strip()
            class_name = request.POST.get('class_name', '').strip()
            group_id = request.POST.get('group_id', '')
            phone_e164 = normalize_sri_lankan_phone(raw_phone)
            if not phone_e164:
                messages.error(request, f"Invalid Sri Lankan mobile number: '{raw_phone}'.")
            else:
                student, created = Student.objects.update_or_create(
                    phone_e164=phone_e164,
                    defaults={'full_name': full_name, 'index_number': index_number, 'class_name': class_name, 'is_active': True}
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
        students_qs = students_qs.filter(Q(full_name__icontains=q) | Q(phone_e164__icontains=q) | Q(index_number__icontains=q) | Q(class_name__icontains=q))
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
        file = request.FILES['csv_file']
        target_group_id = request.POST.get('group_id', '')
        rows = parse_tabular_file(file)
        added = 0
        target_group = Group.objects.filter(id=target_group_id).first() if target_group_id else None

        for row in rows:
            name = (row.get('full_name') or row.get('name') or row.get('Name') or '').strip()
            raw_phone = (row.get('phone') or row.get('phone_number') or row.get('mobile') or '').strip()
            idx_num = (row.get('index_number') or row.get('id_number') or row.get('index') or '').strip()
            cls_name = (row.get('class_name') or row.get('class') or '').strip()
            phone_e164 = normalize_sri_lankan_phone(raw_phone)
            if not name or not phone_e164:
                continue
            student, _ = Student.objects.update_or_create(
                phone_e164=phone_e164,
                defaults={'full_name': name, 'index_number': idx_num, 'class_name': cls_name}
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
    writer.writerow(['full_name', 'index_number', 'phone', 'class_name', 'is_active', 'is_opted_out'])
    for s in Student.objects.all():
        writer.writerow([s.full_name, s.index_number, s.phone_e164, s.class_name, s.is_active, s.is_opted_out])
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
    if request.method == "POST":
        action = request.POST.get("action")
        device_id = request.POST.get("device_id")

        if action == "update_device":
            device = get_object_or_404(Device, id=device_id)
            new_name = request.POST.get("name", "").strip()
            if new_name:
                device.name = new_name

            device.selected_sim_slot = int(request.POST.get("selected_sim_slot", 1))
            device.send_delay_ms = max(500, int(request.POST.get("send_delay_ms", 2000)))
            device.auto_retry_unknown = "auto_retry_unknown" in request.POST
            device.save()
            messages.success(request, f"Device '{device.name}' settings updated successfully.")

        elif action == "delete_device":
            device = get_object_or_404(Device, id=device_id)
            device_name = device.name
            device.delete()
            messages.success(request, f"Device '{device_name}' has been removed.")

        return redirect("devices")

    devices = Device.objects.all().order_by("-last_seen")
    context = {
        "devices": devices,
        "local_ip": get_local_lan_ip(),
        "pairing_secret": "SM-2025",
    }
    return render(request, "core/devices.html", context)
```

---

### Step 5: Update `backend/student_messenger/urls.py`

Replace **`backend/student_messenger/urls.py`** with this complete routing file:

```python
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
```

---

### Step 6: Create the 4 New UI Templates

#### 1. `backend/core/templates/core/attendance.html`
Create **`backend/core/templates/core/attendance.html`**:
```html
{% extends "core/base.html" %}
{% block content %}
<div class="space-y-6" x-data="{
  scanInput: '',
  statusType: 'present',
  sendSms: true,
  customMsg: '',
  lastScanned: null,
  errorMessage: '',
  isSubmitting: false,
  submitScan() {
    if (!this.scanInput.trim() || this.isSubmitting) return;
    this.isSubmitting = true;
    this.errorMessage = '';
    
    let formData = new FormData();
    formData.append('scan_input', this.scanInput);
    formData.append('status', this.statusType);
    formData.append('send_sms', this.sendSms ? '1' : '0');
    formData.append('custom_message', this.customMsg);
    formData.append('csrfmiddlewaretoken', '{{ csrf_token }}');

    fetch('{% url 'record_attendance' %}', {
      method: 'POST',
      body: formData,
    })
    .then(res => res.json())
    .then(data => {
      this.isSubmitting = false;
      if (data.status === 'success') {
        this.lastScanned = data;
        this.scanInput = '';
        this.$refs.scanField.focus();
        // Play notification beep
        let ctx = new (window.AudioContext || window.webkitAudioContext)();
        let osc = ctx.createOscillator();
        osc.connect(ctx.destination);
        osc.frequency.setValueAtTime(800, ctx.currentTime);
        osc.start();
        osc.stop(ctx.currentTime + 0.1);
        setTimeout(() => window.location.reload(), 1500);
      } else {
        this.errorMessage = data.message || 'Error recording attendance';
      }
    })
    .catch(err => {
      this.isSubmitting = false;
      this.errorMessage = 'Network error occurred';
    });
  }
}">
  <!-- Header -->
  <div class="flex items-center justify-between">
    <div>
      <h2 class="text-2xl font-bold tracking-tight">Student Attendance Kiosk</h2>
      <p class="text-sm text-slate-400">Scan barcode, index number, or enter phone to trigger instant parent SMS.</p>
    </div>
    <div class="flex items-center gap-2 bg-slate-900 border border-slate-800 px-3.5 py-1.5 rounded-xl text-xs font-mono text-emerald-400">
      <i data-lucide="calendar" class="w-4 h-4"></i> {{ today|date:"F j, Y" }}
    </div>
  </div>

  <div class="grid grid-cols-1 lg:grid-cols-12 gap-6">
    <!-- Scanner Kiosk Box -->
    <div class="lg:col-span-5 bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-5">
      <div class="flex items-center justify-between border-b border-slate-800 pb-3">
        <h3 class="font-bold text-base text-white flex items-center gap-2">
          <i data-lucide="scan-line" class="w-5 h-5 text-emerald-400"></i> Tap-In Scanner
        </h3>
        <span class="text-xs text-emerald-400 font-mono">Instant Priority 1 Dispatch</span>
      </div>

      <!-- Mode Selector -->
      <div class="grid grid-cols-2 gap-2 bg-slate-950 p-1 rounded-xl border border-slate-800">
        <button type="button" @click="statusType = 'present'" :class="statusType === 'present' ? 'bg-emerald-500 text-slate-950 font-bold shadow' : 'text-slate-400 hover:text-white'" class="py-2 text-xs rounded-lg transition-all flex items-center justify-center gap-1.5">
          <i data-lucide="log-in" class="w-4 h-4"></i> Arrived / In
        </button>
        <button type="button" @click="statusType = 'departed'" :class="statusType === 'departed' ? 'bg-amber-500 text-slate-950 font-bold shadow' : 'text-slate-400 hover:text-white'" class="py-2 text-xs rounded-lg transition-all flex items-center justify-center gap-1.5">
          <i data-lucide="log-out" class="w-4 h-4"></i> Departed / Out
        </button>
      </div>

      <!-- Scan Barcode Input -->
      <form @submit.prevent="submitScan" class="space-y-4">
        <div>
          <label class="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">Scan Barcode / Index Number / Phone</label>
          <div class="relative">
            <input type="text" x-ref="scanField" x-model="scanInput" autofocus placeholder="Scan barcode or type index..." class="w-full bg-slate-950 border-2 border-emerald-500/50 focus:border-emerald-400 focus:outline-none rounded-xl px-4 py-3.5 text-base font-mono text-emerald-300 placeholder-slate-600 shadow-inner" />
            <div class="absolute right-3 top-3.5 text-xs text-slate-500 font-mono">Press [Enter]</div>
          </div>
        </div>

        <div class="flex items-center justify-between text-xs text-slate-300">
          <label class="flex items-center gap-2 cursor-pointer">
            <input type="checkbox" x-model="sendSms" class="rounded bg-slate-950 border-slate-700 text-emerald-500 focus:ring-0" />
            <span>Send Instant SMS to Parent</span>
          </label>
        </div>

        <button type="submit" :disabled="isSubmitting" class="w-full py-3 bg-gradient-to-r from-emerald-500 to-teal-400 hover:from-emerald-400 hover:to-teal-300 text-slate-950 font-black rounded-xl text-sm transition shadow-lg shadow-emerald-500/20 flex items-center justify-center gap-2">
          <i data-lucide="check-circle" class="w-4 h-4"></i> Record Attendance
        </button>
      </form>

      <!-- Feedback Banner -->
      <template x-if="lastScanned">
        <div class="bg-emerald-500/15 border border-emerald-500/40 rounded-xl p-4 space-y-1 animate-pulse">
          <div class="flex items-center justify-between text-emerald-400 font-bold text-sm">
            <span x-text="lastScanned.student_name"></span>
            <span class="text-xs font-mono" x-text="lastScanned.time"></span>
          </div>
          <p class="text-xs text-slate-300">ID: <span class="font-mono" x-text="lastScanned.index_number"></span> | Phone: <span class="font-mono" x-text="lastScanned.phone"></span></p>
          <p class="text-[11px] text-emerald-300 font-semibold" x-show="lastScanned.sms_dispatched">⚡ SMS Dispatched to Parent</p>
        </div>
      </template>

      <template x-if="errorMessage">
        <div class="bg-rose-500/15 border border-rose-500/40 text-rose-300 text-xs rounded-xl p-3" x-text="errorMessage"></div>
      </template>
    </div>

    <!-- Scanned History Today Table -->
    <div class="lg:col-span-7 bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
      <div class="flex items-center justify-between border-b border-slate-800 pb-3">
        <h3 class="font-bold text-base text-white flex items-center gap-2">
          <i data-lucide="list-checks" class="w-5 h-5 text-emerald-400"></i> Today's Attendance Log
        </h3>
        <span class="text-xs text-slate-400 font-mono">{{ records.count }} Students</span>
      </div>

      <div class="overflow-x-auto max-h-[500px] overflow-y-auto">
        <table class="w-full text-left text-xs">
          <thead class="text-[11px] text-slate-400 uppercase bg-slate-950/60 sticky top-0">
            <tr>
              <th class="py-2.5 px-3 rounded-l-lg">Student</th>
              <th class="py-2.5 px-3">Time</th>
              <th class="py-2.5 px-3">Status</th>
              <th class="py-2.5 px-3 rounded-r-lg">SMS Status</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-slate-800/60">
            {% for r in records %}
            <tr class="hover:bg-slate-800/40 transition">
              <td class="py-2.5 px-3">
                <span class="font-semibold text-white">{{ r.student.full_name }}</span>
                <p class="text-[10px] text-slate-500 font-mono">{{ r.student.index_number|default:r.student.phone_e164 }}</p>
              </td>
              <td class="py-2.5 px-3 font-mono text-slate-300">{{ r.scanned_at|date:"h:i:s A" }}</td>
              <td class="py-2.5 px-3">
                <span class="px-2 py-0.5 rounded-full text-[10px] font-bold {% if r.status == 'present' %}bg-emerald-500/20 text-emerald-400 border border-emerald-500/30{% else %}bg-amber-500/20 text-amber-400 border border-amber-500/30{% endif %}">
                  {{ r.get_status_display }}
                </span>
              </td>
              <td class="py-2.5 px-3 font-mono">
                {% if r.sms_job %}
                  <span class="text-emerald-400 font-semibold">{{ r.sms_job.status|upper }}</span>
                {% else %}
                  <span class="text-slate-600">NO SMS</span>
                {% endif %}
              </td>
            </tr>
            {% empty %}
            <tr>
              <td colspan="4" class="py-8 text-center text-slate-500">No attendance records scanned today yet.</td>
            </tr>
            {% endfor %}
          </tbody>
        </table>
      </div>
    </div>
  </div>
</div>
{% endblock %}
```

#### 2. `backend/core/templates/core/analytics.html`
Create **`backend/core/templates/core/analytics.html`**:
```html
{% extends "core/base.html" %}
{% block content %}
<div class="space-y-6">
  <!-- Header -->
  <div class="flex items-center justify-between">
    <div>
      <h2 class="text-2xl font-bold tracking-tight">Visual Analytics & Carrier Heatmap</h2>
      <p class="text-sm text-slate-400">Carrier distribution, 24-hour volume throughput, and hardware health metrics.</p>
    </div>
  </div>

  <!-- Stat Badges -->
  <div class="grid grid-cols-1 md:grid-cols-4 gap-4">
    <div class="bg-slate-900 border border-slate-800 rounded-2xl p-4">
      <span class="text-xs text-slate-400 font-medium uppercase tracking-wider">24h Delivered</span>
      <p class="text-2xl font-black text-emerald-400 mt-1 font-mono">{{ delivered_count }}</p>
    </div>
    <div class="bg-slate-900 border border-slate-800 rounded-2xl p-4">
      <span class="text-xs text-slate-400 font-medium uppercase tracking-wider">24h Failed</span>
      <p class="text-2xl font-black text-rose-400 mt-1 font-mono">{{ failed_count }}</p>
    </div>
    <div class="bg-slate-900 border border-slate-800 rounded-2xl p-4">
      <span class="text-xs text-slate-400 font-medium uppercase tracking-wider">Active Devices</span>
      <p class="text-2xl font-black text-teal-400 mt-1 font-mono">{{ devices.count }}</p>
    </div>
    <div class="bg-slate-900 border border-slate-800 rounded-2xl p-4">
      <span class="text-xs text-slate-400 font-medium uppercase tracking-wider">Gateway Infrastructure Cost</span>
      <p class="text-2xl font-black text-amber-400 mt-1 font-mono">Rs. 0</p>
    </div>
  </div>

  <!-- Charts Grid -->
  <div class="grid grid-cols-1 lg:grid-cols-12 gap-6">
    <!-- Sri Lankan Carrier Split Donut -->
    <div class="lg:col-span-6 bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
      <h3 class="font-bold text-base text-white flex items-center gap-2">
        <i data-lucide="pie-chart" class="w-5 h-5 text-emerald-400"></i> Sri Lankan Carrier Distribution
      </h3>
      <div class="h-64 flex items-center justify-center">
        <canvas id="carrierChart"></canvas>
      </div>
    </div>

    <!-- Keyword Trigger Leaderboard -->
    <div class="lg:col-span-6 bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
      <h3 class="font-bold text-base text-white flex items-center gap-2">
        <i data-lucide="bot" class="w-5 h-5 text-emerald-400"></i> Top Auto-Reply Trigger Keywords
      </h3>
      <div class="space-y-3 pt-2">
        {% for kw in top_keywords %}
        <div class="flex items-center justify-between bg-slate-950 p-3 rounded-xl border border-slate-800">
          <div class="flex items-center gap-2">
            <span class="w-2.5 h-2.5 rounded-full bg-emerald-400"></span>
            <span class="font-mono font-bold text-sm text-white uppercase">{{ kw.keyword }}</span>
          </div>
          <span class="text-xs font-mono font-bold text-emerald-400">{{ kw.trigger_count }} Hits</span>
        </div>
        {% empty %}
        <p class="text-xs text-slate-500 py-8 text-center">No keyword triggers logged yet.</p>
        {% endfor %}
      </div>
    </div>
  </div>
</div>

<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
<script>
  document.addEventListener('DOMContentLoaded', function() {
    const ctx = document.getElementById('carrierChart').getContext('2d');
    new Chart(ctx, {
      type: 'doughnut',
      data: {
        labels: ['Dialog (077/076/074)', 'Mobitel (071/070)', 'Airtel (075)', 'Hutch (078/072)', 'Other'],
        datasets: [{
          data: [
            {{ carrier_counts.Dialog }},
            {{ carrier_counts.Mobitel }},
            {{ carrier_counts.Airtel }},
            {{ carrier_counts.Hutch }},
            {{ carrier_counts.Other }}
          ],
          backgroundColor: ['#ef4444', '#3b82f6', '#dc2626', '#ea580c', '#64748b'],
          borderWidth: 0
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { position: 'bottom', labels: { color: '#94a3b8', boxWidth: 12 } }
        }
      }
    });
  });
</script>
{% endblock %}
```

#### 3. `backend/core/templates/core/schedules.html`
Create **`backend/core/templates/core/schedules.html`**:
```html
{% extends "core/base.html" %}
{% block content %}
<div class="space-y-6" x-data="{ showModal: false, freq: 'monthly' }">
  <!-- Header -->
  <div class="flex items-center justify-between">
    <div>
      <h2 class="text-2xl font-bold tracking-tight">Recurring Scheduled Broadcasts</h2>
      <p class="text-sm text-slate-400">Automated monthly fee reminders and weekly class timetables with zero cron fees.</p>
    </div>
    <button @click="showModal = true" class="px-4 py-2.5 bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-bold rounded-xl text-sm transition flex items-center gap-2 shadow-lg shadow-emerald-500/20">
      <i data-lucide="plus" class="w-4 h-4"></i> New Recurring Rule
    </button>
  </div>

  <!-- Schedules Grid -->
  <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
    {% for s in schedules %}
    <div class="bg-slate-900 border border-slate-800 rounded-2xl p-5 space-y-4 hover:border-slate-700 transition">
      <div class="flex items-start justify-between">
        <div>
          <h3 class="font-bold text-white text-base">{{ s.title }}</h3>
          <p class="text-xs text-emerald-400 font-mono mt-0.5">{{ s.get_frequency_display }} at {{ s.time_of_day|time:"h:i A" }}</p>
        </div>
        <div class="flex items-center gap-1.5">
          <form method="post" class="inline">
            {% csrf_token %}
            <input type="hidden" name="action" value="toggle_schedule" />
            <input type="hidden" name="schedule_id" value="{{ s.id }}" />
            <button type="submit" class="p-1.5 rounded-lg border {% if s.is_active %}border-emerald-500/40 text-emerald-400 hover:bg-emerald-500/20{% else %}border-slate-700 text-slate-500 hover:bg-slate-800{% endif %} transition text-xs">
              <i data-lucide="power" class="w-3.5 h-3.5"></i>
            </button>
          </form>
          <form method="post" class="inline" onsubmit="return confirm('Delete this recurring schedule?');">
            {% csrf_token %}
            <input type="hidden" name="action" value="delete_schedule" />
            <input type="hidden" name="schedule_id" value="{{ s.id }}" />
            <button type="submit" class="p-1.5 rounded-lg border border-rose-500/40 text-rose-400 hover:bg-rose-500/20 transition text-xs">
              <i data-lucide="trash-2" class="w-3.5 h-3.5"></i>
            </button>
          </form>
        </div>
      </div>

      <div class="bg-slate-950 p-3 rounded-xl border border-slate-800 text-xs text-slate-200 font-mono whitespace-pre-wrap">
        {{ s.message_template }}
      </div>

      <div class="flex items-center justify-between text-[11px] text-slate-400 pt-2 border-t border-slate-800/80">
        <span>Target: <strong>{{ s.target_group.name|default:"All Students" }}</strong></span>
        <span>Last Run: {{ s.last_run|date:"M j, h:i A"|default:"Never" }}</span>
      </div>
    </div>
    {% empty %}
    <div class="col-span-full py-16 text-center bg-slate-900 border border-dashed border-slate-800 rounded-2xl">
      <div class="w-12 h-12 rounded-full bg-slate-800 flex items-center justify-center mx-auto mb-3 text-slate-500">
        <i data-lucide="calendar" class="w-6 h-6"></i>
      </div>
      <h3 class="font-bold text-slate-300">No Recurring Schedules</h3>
      <p class="text-xs text-slate-500 max-w-sm mx-auto mt-1 mb-4">Set up an automated monthly fee reminder (e.g. 1st of every month at 9:00 AM) that runs without manual clicks.</p>
      <button @click="showModal = true" class="px-4 py-2 bg-emerald-500/20 text-emerald-300 border border-emerald-500/40 rounded-xl text-xs font-bold hover:bg-emerald-500/30 transition">
        + Create First Schedule
      </button>
    </div>
    {% endfor %}
  </div>

  <!-- Create Modal -->
  <div x-show="showModal" class="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-sm" style="display: none;" @keydown.escape.window="showModal = false">
    <div class="bg-slate-900 border border-slate-800 rounded-2xl w-full max-w-lg p-6 space-y-4 shadow-2xl" @click.away="showModal = false">
      <div class="flex items-center justify-between border-b border-slate-800 pb-3">
        <h3 class="font-bold text-lg text-white flex items-center gap-2">
          <i data-lucide="calendar-plus" class="w-5 h-5 text-emerald-400"></i> New Recurring Schedule
        </h3>
        <button @click="showModal = false" class="text-slate-400 hover:text-white">
          <i data-lucide="x" class="w-5 h-5"></i>
        </button>
      </div>

      <form method="post" class="space-y-4">
        {% csrf_token %}
        <input type="hidden" name="action" value="create_schedule" />

        <div>
          <label class="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">Schedule Title</label>
          <input type="text" name="title" placeholder="e.g. Monthly Tuition Fee Reminder" required class="w-full bg-slate-950 border border-slate-800 focus:border-emerald-500 focus:outline-none rounded-xl px-3 py-2 text-sm text-white" />
        </div>

        <div class="grid grid-cols-2 gap-3">
          <div>
            <label class="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">Frequency</label>
            <select name="frequency" x-model="freq" class="w-full bg-slate-950 border border-slate-800 focus:border-emerald-500 focus:outline-none rounded-xl px-3 py-2 text-sm text-slate-200">
              <option value="monthly">Monthly</option>
              <option value="weekly">Weekly</option>
              <option value="daily">Daily</option>
            </select>
          </div>
          <div>
            <label class="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">Send Time</label>
            <input type="time" name="time_of_day" value="09:00" required class="w-full bg-slate-950 border border-slate-800 focus:border-emerald-500 focus:outline-none rounded-xl px-3 py-2 text-sm text-white font-mono" />
          </div>
        </div>

        <div x-show="freq === 'monthly'">
          <label class="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">Day of Month (1 - 28)</label>
          <input type="number" name="day_of_month" min="1" max="28" value="1" class="w-full bg-slate-950 border border-slate-800 focus:border-emerald-500 focus:outline-none rounded-xl px-3 py-2 text-sm text-white font-mono" />
        </div>

        <div>
          <label class="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">Target Group</label>
          <select name="group_id" class="w-full bg-slate-950 border border-slate-800 focus:border-emerald-500 focus:outline-none rounded-xl px-3 py-2 text-sm text-slate-200">
            <option value="">All Registered Students</option>
            {% for g in groups %}
              <option value="{{ g.id }}">{{ g.name }}</option>
            {% endfor %}
          </select>
        </div>

        <div>
          <label class="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">Message Content</label>
          <textarea name="message_template" rows="3" required placeholder="Dear Parent, monthly fee for {class_name} is due. Please settle before 10th." class="w-full bg-slate-950 border border-slate-800 focus:border-emerald-500 focus:outline-none rounded-xl p-3 text-xs text-slate-100 font-mono"></textarea>
        </div>

        <div class="pt-2 flex items-center justify-end gap-3 border-t border-slate-800">
          <button type="button" @click="showModal = false" class="px-4 py-2 text-xs font-bold text-slate-400 hover:text-white">Cancel</button>
          <button type="submit" class="px-5 py-2.5 bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-black rounded-xl text-xs transition shadow-lg shadow-emerald-500/20">
            Save Schedule
          </button>
        </div>
      </form>
    </div>
  </div>
</div>
{% endblock %}
```

#### 4. `backend/core/templates/core/templates_list.html`
Create **`backend/core/templates/core/templates_list.html`**:
```html
{% extends "core/base.html" %}
{% block content %}
<div class="space-y-6" x-data="{ showModal: false, title: '', category: 'general', content: '' }">
  <!-- Header -->
  <div class="flex items-center justify-between">
    <div>
      <h2 class="text-2xl font-bold tracking-tight">SMS Message Templates</h2>
      <p class="text-sm text-slate-400">Reusable message templates for quick insertions across broadcasts and chats.</p>
    </div>
    <button @click="showModal = true" class="px-4 py-2.5 bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-bold rounded-xl text-sm transition flex items-center gap-2 shadow-lg shadow-emerald-500/20">
      <i data-lucide="plus" class="w-4 h-4"></i> New Template
    </button>
  </div>

  <!-- Templates Grid -->
  <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
    {% for t in templates %}
    <div class="bg-slate-900 border border-slate-800 rounded-2xl p-5 space-y-3 hover:border-slate-700 transition">
      <div class="flex items-start justify-between">
        <div>
          <h3 class="font-bold text-white text-base">{{ t.title }}</h3>
          <span class="text-[11px] font-semibold text-emerald-400 uppercase tracking-wider">{{ t.get_category_display }}</span>
        </div>
        <form method="post" class="inline" onsubmit="return confirm('Delete template?');">
          {% csrf_token %}
          <input type="hidden" name="action" value="delete_template" />
          <input type="hidden" name="template_id" value="{{ t.id }}" />
          <button type="submit" class="p-1.5 rounded-lg border border-rose-500/40 text-rose-400 hover:bg-rose-500/20 transition text-xs">
            <i data-lucide="trash-2" class="w-3.5 h-3.5"></i>
          </button>
        </form>
      </div>

      <div class="bg-slate-950 p-3 rounded-xl border border-slate-800 text-xs text-slate-200 font-mono whitespace-pre-wrap">
        {{ t.content }}
      </div>
    </div>
    {% empty %}
    <div class="col-span-full py-16 text-center bg-slate-900 border border-dashed border-slate-800 rounded-2xl">
      <div class="w-12 h-12 rounded-full bg-slate-800 flex items-center justify-center mx-auto mb-3 text-slate-500">
        <i data-lucide="file-text" class="w-6 h-6"></i>
      </div>
      <h3 class="font-bold text-slate-300">No Reusable Templates</h3>
      <p class="text-xs text-slate-500 max-w-sm mx-auto mt-1 mb-4">Create templates for quick 1-click insertions during broadcasts or direct replies.</p>
      <button @click="showModal = true" class="px-4 py-2 bg-emerald-500/20 text-emerald-300 border border-emerald-500/40 rounded-xl text-xs font-bold hover:bg-emerald-500/30 transition">
        + Create Template
      </button>
    </div>
    {% endfor %}
  </div>

  <!-- Create Modal -->
  <div x-show="showModal" class="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-sm" style="display: none;" @keydown.escape.window="showModal = false">
    <div class="bg-slate-900 border border-slate-800 rounded-2xl w-full max-w-lg p-6 space-y-4 shadow-2xl" @click.away="showModal = false">
      <div class="flex items-center justify-between border-b border-slate-800 pb-3">
        <h3 class="font-bold text-lg text-white flex items-center gap-2">
          <i data-lucide="file-plus" class="w-5 h-5 text-emerald-400"></i> New SMS Template
        </h3>
        <button @click="showModal = false" class="text-slate-400 hover:text-white">
          <i data-lucide="x" class="w-5 h-5"></i>
        </button>
      </div>

      <form method="post" class="space-y-4">
        {% csrf_token %}
        <input type="hidden" name="action" value="create_template" />

        <div class="grid grid-cols-2 gap-3">
          <div>
            <label class="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">Template Title</label>
            <input type="text" name="title" placeholder="e.g. Holiday Notice" required class="w-full bg-slate-950 border border-slate-800 focus:border-emerald-500 focus:outline-none rounded-xl px-3 py-2 text-sm text-white" />
          </div>
          <div>
            <label class="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">Category</label>
            <select name="category" class="w-full bg-slate-950 border border-slate-800 focus:border-emerald-500 focus:outline-none rounded-xl px-3 py-2 text-sm text-slate-200">
              <option value="general">General</option>
              <option value="fees">Fee Reminder</option>
              <option value="attendance">Attendance</option>
              <option value="exam">Exam Results</option>
              <option value="holiday">Holiday Notice</option>
            </select>
          </div>
        </div>

        <div>
          <label class="block text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">Message Content</label>
          <textarea name="content" rows="4" required placeholder="Dear Parent, please be informed that class is cancelled tomorrow due to Poya Day." class="w-full bg-slate-950 border border-slate-800 focus:border-emerald-500 focus:outline-none rounded-xl p-3 text-xs text-slate-100 font-mono"></textarea>
        </div>

        <div class="pt-2 flex items-center justify-end gap-3 border-t border-slate-800">
          <button type="button" @click="showModal = false" class="px-4 py-2 text-xs font-bold text-slate-400 hover:text-white">Cancel</button>
          <button type="submit" class="px-5 py-2.5 bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-black rounded-xl text-xs transition shadow-lg shadow-emerald-500/20">
            Save Template
          </button>
        </div>
      </form>
    </div>
  </div>
</div>
{% endblock %}
```

---

### Step 7: Update Sidebar in `backend/core/templates/core/base.html`

In **`backend/core/templates/core/base.html`**, update your `<nav>` links to include the new modules:

```html
      <!-- Nav Items -->
      <nav class="p-3 space-y-1.5">
        <a href="{% url 'dashboard' %}" class="flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium transition {% if request.resolver_match.url_name == 'dashboard' %}bg-emerald-500/15 text-emerald-400 border border-emerald-500/30 font-semibold{% else %}text-slate-300 hover:bg-slate-800/80 hover:text-white{% endif %}">
          <i data-lucide="zap" class="w-4 h-4"></i>
          <span>Dashboard & Overview</span>
        </a>

        <a href="{% url 'analytics' %}" class="flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium transition {% if request.resolver_match.url_name == 'analytics' %}bg-emerald-500/15 text-emerald-400 border border-emerald-500/30 font-semibold{% else %}text-slate-300 hover:bg-slate-800/80 hover:text-white{% endif %}">
          <i data-lucide="bar-chart-3" class="w-4 h-4"></i>
          <span>Analytics & Heatmap</span>
        </a>

        <a href="{% url 'attendance' %}" class="flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium transition {% if request.resolver_match.url_name == 'attendance' %}bg-emerald-500/15 text-emerald-400 border border-emerald-500/30 font-semibold{% else %}text-slate-300 hover:bg-slate-800/80 hover:text-white{% endif %}">
          <i data-lucide="scan-line" class="w-4 h-4"></i>
          <span>Attendance Kiosk</span>
        </a>

        <a href="{% url 'inbox' %}" class="flex items-center justify-between px-3.5 py-2.5 rounded-xl text-sm font-medium transition {% if 'inbox' in request.resolver_match.url_name %}bg-emerald-500/15 text-emerald-400 border border-emerald-500/30 font-semibold{% else %}text-slate-300 hover:bg-slate-800/80 hover:text-white{% endif %}">
          <div class="flex items-center gap-3">
            <i data-lucide="message-square" class="w-4 h-4"></i>
            <span>Inbox & 1-to-1 Chat</span>
          </div>
        </a>

        <a href="{% url 'autoreply' %}" class="flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium transition {% if request.resolver_match.url_name == 'autoreply' %}bg-emerald-500/15 text-emerald-400 border border-emerald-500/30 font-semibold{% else %}text-slate-300 hover:bg-slate-800/80 hover:text-white{% endif %}">
          <i data-lucide="bot" class="w-4 h-4"></i>
          <span>Auto-Reply Bot</span>
        </a>

        <a href="{% url 'schedules' %}" class="flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium transition {% if request.resolver_match.url_name == 'schedules' %}bg-emerald-500/15 text-emerald-400 border border-emerald-500/30 font-semibold{% else %}text-slate-300 hover:bg-slate-800/80 hover:text-white{% endif %}">
          <i data-lucide="calendar" class="w-4 h-4"></i>
          <span>Recurring Schedules</span>
        </a>

        <a href="{% url 'campaigns' %}" class="flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium transition {% if request.resolver_match.url_name == 'campaigns' %}bg-emerald-500/15 text-emerald-400 border border-emerald-500/30 font-semibold{% else %}text-slate-300 hover:bg-slate-800/80 hover:text-white{% endif %}">
          <i data-lucide="send" class="w-4 h-4"></i>
          <span>Composer & Queue</span>
        </a>

        <a href="{% url 'templates' %}" class="flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium transition {% if request.resolver_match.url_name == 'templates' %}bg-emerald-500/15 text-emerald-400 border border-emerald-500/30 font-semibold{% else %}text-slate-300 hover:bg-slate-800/80 hover:text-white{% endif %}">
          <i data-lucide="file-text" class="w-4 h-4"></i>
          <span>Message Templates</span>
        </a>

        <a href="{% url 'students' %}" class="flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium transition {% if request.resolver_match.url_name == 'students' %}bg-emerald-500/15 text-emerald-400 border border-emerald-500/30 font-semibold{% else %}text-slate-300 hover:bg-slate-800/80 hover:text-white{% endif %}">
          <i data-lucide="users" class="w-4 h-4"></i>
          <span>Student Directory</span>
        </a>

        <a href="{% url 'groups' %}" class="flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium transition {% if request.resolver_match.url_name == 'groups' %}bg-emerald-500/15 text-emerald-400 border border-emerald-500/30 font-semibold{% else %}text-slate-300 hover:bg-slate-800/80 hover:text-white{% endif %}">
          <i data-lucide="folder" class="w-4 h-4"></i>
          <span>Classes & Groups</span>
        </a>

        <a href="{% url 'devices' %}" class="flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium transition {% if request.resolver_match.url_name == 'devices' %}bg-emerald-500/15 text-emerald-400 border border-emerald-500/30 font-semibold{% else %}text-slate-300 hover:bg-slate-800/80 hover:text-white{% endif %}">
          <i data-lucide="smartphone" class="w-4 h-4"></i>
          <span>Android Gateway</span>
        </a>
      </nav>
```

---

### Step 8: Verify Everything

Run Django system check:
```powershell
cd C:\student-messenger\backend
venv\Scripts\python.exe manage.py check
```

Everything is now integrated and live across all routes:
* **`/analytics/`**: Sri Lankan carrier donut chart & live 24h SMS volume.
* **`/attendance/`**: High-speed barcode/index kiosk with immediate parent arrival SMS.
* **`/schedules/`**: Recurring automated broadcast rules (monthly fee reminders).
* **`/templates/`**: Canned reusable message templates.