Here is the complete implementation for **Exam Marks & Report Card SMS Broadcaster** and **Monthly Fee Management & Instant SMS Receipts**.

---

### 1. Updated `backend/core/models.py`

Add the `Exam`, `ExamRecord`, and `FeePayment` models. Replace `backend/core/models.py` with:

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
    priority = models.IntegerField(default=10, db_index=True)  # 1 = Instant/Receipts/Attendance, 5 = Direct, 10 = Broadcast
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


# ---------------------------------------------------------------------------
# Feature 1: Exam & Marks Broadcaster Models
# ---------------------------------------------------------------------------
class Exam(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(max_length=150, help_text="e.g. 2026 Term 1 Physics Exam")
    class_name = models.CharField(max_length=100, blank=True, default='')
    exam_date = models.DateField(default=timezone.now)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-exam_date', '-created_at']

    def __str__(self):
        return f"{self.title} ({self.class_name or 'General'})"


class ExamRecord(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name='records')
    student = models.ForeignKey(Student, on_delete=models.SET_NULL, null=True, blank=True, related_name='exam_records')
    index_number = models.CharField(max_length=50, blank=True, default='')
    student_name = models.CharField(max_length=150)
    phone_number = models.CharField(max_length=20)
    marks_json = models.JSONField(default=dict, blank=True)
    total = models.CharField(max_length=50, blank=True, default='')
    rank = models.CharField(max_length=50, blank=True, default='')
    grade = models.CharField(max_length=20, blank=True, default='')
    sms_job = models.ForeignKey(SendingJob, on_delete=models.SET_NULL, null=True, blank=True, related_name='exam_entry')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['rank', 'student_name']

    def __str__(self):
        return f"{self.student_name} - {self.exam.title} (Rank: {self.rank or 'N/A'})"


# ---------------------------------------------------------------------------
# Feature 2: Monthly Fee Management & Receipt Models
# ---------------------------------------------------------------------------
class FeePayment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='fee_payments')
    receipt_number = models.CharField(max_length=50, unique=True, db_index=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    month = models.CharField(max_length=50, help_text="e.g. May 2026", db_index=True)
    class_name = models.CharField(max_length=100, blank=True, default='')
    payment_method = models.CharField(max_length=30, default='Cash')
    note = models.TextField(blank=True, default='')
    payment_date = models.DateTimeField(default=timezone.now, db_index=True)
    sms_job = models.ForeignKey(SendingJob, on_delete=models.SET_NULL, null=True, blank=True, related_name='fee_receipt')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-payment_date']

    def __str__(self):
        return f"Receipt #{self.receipt_number} - {self.student.full_name} (Rs. {self.amount})"
```

---

### 2. Updated `backend/core/views.py`

Replace `backend/core/views.py` with:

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
from django.db.models import Q, Count, Max, Sum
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
    Exam,
    ExamRecord,
    FeePayment,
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


# ---------------------------------------------------------------------------
# Feature 1: Exam Marks & Report Card Broadcaster View
# ---------------------------------------------------------------------------
@login_required
def exams_view(request):
    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'upload_exam_marks':
            exam_title = request.POST.get('exam_title', '').strip() or f"Exam - {timezone.now().strftime('%b %d')}"
            class_name = request.POST.get('class_name', '').strip()
            message_template = request.POST.get('message_template', '').strip()
            sim_slot = int(request.POST.get('sim_slot', 0))
            sheet_file = request.FILES.get('sheet_file')

            if not sheet_file or not message_template:
                messages.error(request, "Please provide an Excel/CSV file and message template.")
                return redirect('exams')

            rows = parse_tabular_file(sheet_file)
            if not rows:
                messages.error(request, "Uploaded file has no data rows.")
                return redirect('exams')

            with transaction.atomic():
                exam = Exam.objects.create(
                    title=exam_title,
                    class_name=class_name,
                    exam_date=timezone.now().date(),
                )

                campaign = Campaign.objects.create(
                    title=f"[Report Card] {exam.title}",
                    message_template=message_template,
                    status='running',
                    sim_slot=sim_slot,
                )

                jobs_to_create = []
                records_to_create = []

                for row in rows:
                    raw_phone = row.get('phone') or row.get('mobile') or row.get('phone_number') or ''
                    idx_num = row.get('index_number') or row.get('index') or row.get('id') or ''
                    st_name = row.get('student_name') or row.get('full_name') or row.get('name') or 'Student'

                    student_obj = None
                    phone_norm = normalize_sri_lankan_phone(raw_phone)

                    if idx_num:
                        student_obj = Student.objects.filter(index_number__iexact=idx_num).first()
                    if not student_obj and phone_norm:
                        student_obj = Student.objects.filter(phone_e164=phone_norm).first()

                    if student_obj and not phone_norm:
                        phone_norm = student_obj.phone_e164

                    if not phone_norm:
                        continue

                    # Dynamic payload for all subject scores
                    marks_payload = {k: v for k, v in row.items()}
                    total_score = row.get('total') or row.get('Total') or ''
                    rank_val = row.get('rank') or row.get('Rank') or ''
                    grade_val = row.get('grade') or row.get('Grade') or ''

                    rendered = render_personalized_message(
                        message_template,
                        student_or_name=student_obj or st_name,
                        class_name=class_name,
                        custom_payload=marks_payload
                    )

                    job = SendingJob(
                        campaign=campaign,
                        student=student_obj,
                        phone_number=phone_norm,
                        rendered_message=rendered,
                        custom_payload=marks_payload,
                        status='pending',
                        priority=10,
                    )
                    jobs_to_create.append(job)

                    record = ExamRecord(
                        exam=exam,
                        student=student_obj,
                        index_number=idx_num or (student_obj.index_number if student_obj else ''),
                        student_name=st_name or (student_obj.full_name if student_obj else 'Student'),
                        phone_number=phone_norm,
                        marks_json=marks_payload,
                        total=total_score,
                        rank=rank_val,
                        grade=grade_val,
                    )
                    records_to_create.append(record)

                if jobs_to_create:
                    created_jobs = SendingJob.objects.bulk_create(jobs_to_create)
                    for idx, r in enumerate(records_to_create):
                        r.sms_job = created_jobs[idx]
                    ExamRecord.objects.bulk_create(records_to_create)

                    campaign.total_recipients = len(created_jobs)
                    campaign.save(update_fields=['total_recipients'])

                    messages.success(request, f"Exam '{exam.title}' published! {len(created_jobs)} personalized report cards queued for SMS delivery.")
                else:
                    exam.delete()
                    campaign.delete()
                    messages.error(request, "No valid phone numbers found in the uploaded file.")

            return redirect('exams')

        elif action == 'delete_exam':
            Exam.objects.filter(id=request.POST.get('exam_id')).delete()
            messages.success(request, "Exam report card history removed.")
            return redirect('exams')

    exams = Exam.objects.prefetch_related('records').all()
    classes = Student.objects.exclude(class_name='').values_list('class_name', flat=True).distinct()
    devices = Device.objects.all()

    return render(request, 'core/exams.html', {
        'exams': exams,
        'classes': classes,
        'devices': devices,
        'local_ip': get_local_lan_ip(),
    })


@login_required
def export_exam_sample_csv(request):
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="exam_marks_template.csv"'
    writer = csv.writer(response)
    writer.writerow(['index_number', 'student_name', 'phone', 'Math', 'Science', 'English', 'Total', 'Rank', 'Grade'])
    writer.writerow(['ST-101', 'Kasun Perera', '0771234567', '85', '92', '78', '255', '1', 'A'])
    writer.writerow(['ST-102', 'Nisansala Silva', '0712345678', '74', '80', '88', '242', '2', 'A'])
    writer.writerow(['ST-103', 'Chamara Fernando', '0789876543', '65', '58', '70', '193', '3', 'B'])
    return response


# ---------------------------------------------------------------------------
# Feature 2: Monthly Fee Management & Receipt Views
# ---------------------------------------------------------------------------
@login_required
def fees_view(request):
    current_month = timezone.now().strftime("%B %Y")
    selected_month = request.GET.get('month', current_month).strip()
    selected_class = request.GET.get('class_name', '').strip()

    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'record_payment':
            scan_input = request.POST.get('scan_input', '').strip()
            amount_str = request.POST.get('amount', '0').strip()
            month_paid = request.POST.get('month', current_month).strip()
            payment_method = request.POST.get('payment_method', 'Cash').strip()
            note = request.POST.get('note', '').strip()
            send_sms = request.POST.get('send_sms') == '1'
            custom_template = request.POST.get('custom_message', '').strip()

            if not scan_input:
                messages.error(request, "Please enter Student ID, Name, or Phone.")
                return redirect('fees')

            norm_phone = normalize_sri_lankan_phone(scan_input)
            student = Student.objects.filter(
                Q(index_number__iexact=scan_input) |
                Q(phone_e164=norm_phone if norm_phone else 'none') |
                Q(full_name__iexact=scan_input)
            ).first()

            if not student:
                messages.error(request, f"Student '{scan_input}' not found.")
                return redirect('fees')

            try:
                amount = float(amount_str)
            except ValueError:
                amount = 0.00

            year = timezone.now().strftime("%Y")
            count = FeePayment.objects.filter(created_at__year=timezone.now().year).count() + 1
            receipt_no = f"REC-{year}-{count:04d}"

            payment = FeePayment.objects.create(
                student=student,
                receipt_number=receipt_no,
                amount=amount,
                month=month_paid,
                class_name=student.class_name,
                payment_method=payment_method,
                note=note,
            )

            if send_sms and student.phone_e164 and not student.is_opted_out:
                template = custom_template or (
                    "Payment Received: Rs. {amount} for {name} ({class_name}) - {month}. Receipt #{receipt_no}. Thank you!"
                )
                text = render_personalized_message(
                    template,
                    student_or_name=student,
                    class_name=student.class_name,
                    custom_payload={
                        'amount': f"{amount:,.2f}",
                        'month': month_paid,
                        'receipt_no': receipt_no,
                    }
                )
                carrier_info = detect_sri_lankan_carrier(student.phone_e164)
                sms_job = SendingJob.objects.create(
                    campaign=None,
                    student=student,
                    phone_number=student.phone_e164,
                    rendered_message=text,
                    assigned_sim_slot=carrier_info.get('recommended_sim', 1),
                    status='pending',
                    priority=1,  # Receipt top priority
                )
                payment.sms_job = sms_job
                payment.save(update_fields=['sms_job'])

            messages.success(request, f"Fee payment recorded! Receipt #{receipt_no} for {student.full_name} (Rs. {amount:,.2f}).")
            return redirect('fees')

        elif action == 'broadcast_fee_reminders':
            target_month = request.POST.get('target_month', current_month).strip()
            target_class = request.POST.get('target_class', '').strip()
            reminder_template = request.POST.get('reminder_template', '').strip()
            sim_slot = int(request.POST.get('sim_slot', 0))

            if not reminder_template:
                messages.error(request, "Reminder message cannot be empty.")
                return redirect('fees')

            paid_student_ids = FeePayment.objects.filter(month=target_month).values_list('student_id', flat=True)
            unpaid_students = Student.objects.filter(is_active=True, is_opted_out=False).exclude(id__in=paid_student_ids)

            if target_class:
                unpaid_students = unpaid_students.filter(class_name__iexact=target_class)

            if not unpaid_students.exists():
                messages.info(request, f"All students have already paid for {target_month}!")
                return redirect('fees')

            with transaction.atomic():
                campaign = Campaign.objects.create(
                    title=f"[Fee Due Reminder] {target_month} - {target_class or 'All Classes'}",
                    message_template=reminder_template,
                    status='running',
                    sim_slot=sim_slot,
                )

                jobs = []
                for s in unpaid_students:
                    rendered = render_personalized_message(
                        reminder_template,
                        student_or_name=s,
                        class_name=s.class_name,
                        custom_payload={'month': target_month}
                    )
                    jobs.append(
                        SendingJob(
                            campaign=campaign,
                            student=s,
                            phone_number=s.phone_e164,
                            rendered_message=rendered,
                            status='pending',
                            priority=10,
                        )
                    )

                SendingJob.objects.bulk_create(jobs)
                campaign.total_recipients = len(jobs)
                campaign.save(update_fields=['total_recipients'])

                messages.success(request, f"Dispatched fee due reminders to {len(jobs)} unpaid students for {target_month}!")
            return redirect('fees')

        elif action == 'delete_payment':
            FeePayment.objects.filter(id=request.POST.get('payment_id')).delete()
            messages.success(request, "Payment receipt removed.")
            return redirect('fees')

    payments = FeePayment.objects.select_related('student', 'sms_job').filter(month=selected_month)
    if selected_class:
        payments = payments.filter(class_name__iexact=selected_class)

    total_collected = payments.aggregate(Sum('amount'))['amount__sum'] or 0.00
    paid_count = payments.values('student_id').distinct().count()

    all_students_qs = Student.objects.filter(is_active=True)
    if selected_class:
        all_students_qs = all_students_qs.filter(class_name__iexact=selected_class)

    total_target_students = all_students_qs.count()
    unpaid_count = max(0, total_target_students - paid_count)

    classes = Student.objects.exclude(class_name='').values_list('class_name', flat=True).distinct()
    devices = Device.objects.all()

    return render(request, 'core/fees.html', {
        'payments': payments,
        'current_month': current_month,
        'selected_month': selected_month,
        'selected_class': selected_class,
        'total_collected': total_collected,
        'paid_count': paid_count,
        'unpaid_count': unpaid_count,
        'classes': classes,
        'devices': devices,
        'local_ip': get_local_lan_ip(),
    })
```

---

### 3. Updated `backend/student_messenger/urls.py`

Replace `backend/student_messenger/urls.py` with:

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
```

---

### 4. Create `backend/core/templates/core/exams.html`

Create `backend/core/templates/core/exams.html` with:

```html
{% extends "core/base.html" %}
{% block content %}
<div class="mb-6 flex flex-col md:flex-row md:items-center justify-between gap-4">
  <div>
    <h2 class="text-2xl font-bold text-white flex items-center gap-2">
      <i data-lucide="award" class="w-7 h-7 text-emerald-400"></i>
      Exam Marks & Report Card SMS Broadcaster
    </h2>
    <p class="text-sm text-slate-400 mt-1">Upload marks sheets (Excel/CSV) and broadcast personalized result cards to parents in 1 click.</p>
  </div>
  <div class="flex items-center gap-2">
    <a href="{% url 'export_exam_sample_csv' %}" class="px-3.5 py-2 bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 text-xs font-semibold rounded-lg flex items-center gap-2 transition">
      <i data-lucide="download" class="w-4 h-4 text-emerald-400"></i>
      Download Sample CSV Sheet
    </a>
  </div>
</div>

<div class="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-8">
  <!-- Upload & Broadcaster Card -->
  <div class="lg:col-span-1 bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-4">
    <h3 class="text-sm font-bold text-white flex items-center gap-2">
      <i data-lucide="file-spreadsheet" class="w-4 h-4 text-emerald-400"></i>
      1. Upload & Broadcast Marks
    </h3>

    <form method="post" enctype="multipart/form-data" class="space-y-3">
      {% csrf_token %}
      <input type="hidden" name="action" value="upload_exam_marks" />

      <div>
        <label class="block text-xs font-medium text-slate-300 mb-1">Exam Title *</label>
        <input type="text" name="exam_title" placeholder="e.g. 2026 Term 1 Physics Exam" class="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-xs text-white focus:border-emerald-500" required />
      </div>

      <div>
        <label class="block text-xs font-medium text-slate-300 mb-1">Class / Batch</label>
        <input type="text" name="class_name" placeholder="e.g. Grade 11-A" class="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-xs text-white focus:border-emerald-500" />
      </div>

      <div>
        <label class="block text-xs font-medium text-slate-300 mb-1">Upload Marks Sheet (.csv or .xlsx) *</label>
        <input type="file" name="sheet_file" accept=".csv,.xlsx" class="w-full bg-slate-950 border border-slate-800 rounded-lg px-2.5 py-1.5 text-xs text-slate-300 file:mr-2 file:py-1 file:px-2.5 file:rounded file:border-0 file:text-xs file:bg-emerald-500/10 file:text-emerald-400 cursor-pointer" required />
      </div>

      <div>
        <label class="block text-xs font-medium text-slate-300 mb-1">Report Card SMS Template *</label>
        <textarea name="message_template" rows="4" class="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-xs text-white font-mono focus:border-emerald-500" required>Dear Parent, {name}'s Term 1 Exam Results: Math: {Math}, Science: {Science}, English: {English}, Total: {Total}, Rank: {Rank}, Grade: {Grade}. Principal.</textarea>
        <p class="text-[11px] text-slate-500 mt-1">Variables auto-replace any column in your sheet: <code class="text-emerald-400">{name}</code>, <code class="text-emerald-400">{Math}</code>, <code class="text-emerald-400">{Rank}</code>, etc.</p>
      </div>

      <div>
        <label class="block text-xs font-medium text-slate-300 mb-1">Sender SIM Slot</label>
        <select name="sim_slot" class="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-xs text-white focus:border-emerald-500">
          <option value="0">Smart Auto-Route (Dialog -> SIM1, Mobitel -> SIM2)</option>
          <option value="1">Force SIM 1</option>
          <option value="2">Force SIM 2</option>
        </select>
      </div>

      <button type="submit" class="w-full py-2.5 bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-bold rounded-lg text-xs flex items-center justify-center gap-2 transition">
        <i data-lucide="send" class="w-4 h-4"></i>
        Publish & Send Report Cards
      </button>
    </form>
  </div>

  <!-- Exam History & Student Results -->
  <div class="lg:col-span-2 space-y-4">
    <h3 class="text-sm font-bold text-white flex items-center gap-2">
      <i data-lucide="history" class="w-4 h-4 text-emerald-400"></i>
      Exam History & Dispatched Results
    </h3>

    {% for exam in exams %}
      <div class="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-4">
        <div class="flex items-center justify-between border-b border-slate-800/80 pb-3">
          <div>
            <h4 class="text-base font-bold text-white flex items-center gap-2">
              {{ exam.title }}
              <span class="text-xs px-2 py-0.5 rounded bg-slate-800 text-slate-300 border border-slate-700">{{ exam.class_name|default:"General" }}</span>
            </h4>
            <p class="text-xs text-slate-400 mt-0.5">{{ exam.exam_date|date:"M d, Y" }} &bull; {{ exam.records.count }} Student Cards</p>
          </div>
          <form method="post" onsubmit="return confirm('Delete this exam and all its marks records?');">
            {% csrf_token %}
            <input type="hidden" name="action" value="delete_exam" />
            <input type="hidden" name="exam_id" value="{{ exam.id }}" />
            <button type="submit" class="p-1.5 text-slate-500 hover:text-red-400 hover:bg-red-500/10 rounded transition" title="Delete Exam">
              <i data-lucide="trash-2" class="w-4 h-4"></i>
            </button>
          </form>
        </div>

        <div class="overflow-x-auto max-h-60 scrollbar-thin">
          <table class="w-full text-left text-xs">
            <thead class="text-slate-400 uppercase bg-slate-950/60 sticky top-0">
              <tr>
                <th class="px-3 py-2">Rank</th>
                <th class="px-3 py-2">Student</th>
                <th class="px-3 py-2">Phone</th>
                <th class="px-3 py-2">Total / Grade</th>
                <th class="px-3 py-2 text-right">SMS Status</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-slate-800/50">
              {% for r in exam.records.all %}
                <tr class="hover:bg-slate-800/20 text-slate-300">
                  <td class="px-3 py-2 font-bold text-emerald-400">{{ r.rank|default:"-" }}</td>
                  <td class="px-3 py-2 text-white font-medium">{{ r.student_name }}</td>
                  <td class="px-3 py-2 font-mono text-slate-400">{{ r.phone_number }}</td>
                  <td class="px-3 py-2">{{ r.total|default:"-" }} {% if r.grade %}({{ r.grade }}){% endif %}</td>
                  <td class="px-3 py-2 text-right">
                    {% if r.sms_job %}
                      <span class="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11px] font-semibold {% if r.sms_job.status == 'delivered' %}bg-emerald-500/10 text-emerald-400 border border-emerald-500/20{% elif r.sms_job.status == 'failed' %}bg-red-500/10 text-red-400 border border-red-500/20{% else %}bg-amber-500/10 text-amber-400 border border-amber-500/20{% endif %}">
                        {{ r.sms_job.status|title }}
                      </span>
                    {% else %}
                      <span class="text-slate-500 text-[11px]">No SMS</span>
                    {% endif %}
                  </td>
                </tr>
              {% empty %}
                <tr>
                  <td colspan="5" class="px-3 py-4 text-center text-slate-500">No student records attached to this exam.</td>
                </tr>
              {% endfor %}
            </tbody>
          </table>
        </div>
      </div>
    {% empty %}
      <div class="bg-slate-900 border border-slate-800 rounded-xl p-10 text-center">
        <i data-lucide="award" class="w-12 h-12 text-slate-600 mx-auto mb-3"></i>
        <h3 class="text-lg font-bold text-white">No Exam Reports Yet</h3>
        <p class="text-slate-400 text-sm mt-1 max-w-md mx-auto">Upload an Excel/CSV marks sheet using the form to publish your first exam report card broadcast.</p>
      </div>
    {% endfor %}
  </div>
</div>
{% endblock %}
```

---

### 5. Create `backend/core/templates/core/fees.html`

Create `backend/core/templates/core/fees.html` with:

```html
{% extends "core/base.html" %}
{% block content %}
<div class="mb-6 flex flex-col md:flex-row md:items-center justify-between gap-4">
  <div>
    <h2 class="text-2xl font-bold text-white flex items-center gap-2">
      <i data-lucide="credit-card" class="w-7 h-7 text-emerald-400"></i>
      Monthly Fee Management & Instant SMS Receipts
    </h2>
    <p class="text-sm text-slate-400 mt-1">Record student fee collections, send instant parent SMS receipts, and broadcast 1-click due reminders.</p>
  </div>
</div>

<!-- Stats Row -->
<div class="grid grid-cols-1 md:grid-cols-3 gap-4 mb-6">
  <div class="bg-slate-900 border border-slate-800 rounded-xl p-4 flex items-center justify-between">
    <div>
      <p class="text-xs text-slate-400 font-medium uppercase">Total Collected ({{ selected_month }})</p>
      <h3 class="text-2xl font-bold text-emerald-400 mt-1">Rs. {{ total_collected|floatformat:2 }}</h3>
    </div>
    <div class="p-3 bg-emerald-500/10 border border-emerald-500/20 rounded-lg text-emerald-400">
      <i data-lucide="banknote" class="w-6 h-6"></i>
    </div>
  </div>

  <div class="bg-slate-900 border border-slate-800 rounded-xl p-4 flex items-center justify-between">
    <div>
      <p class="text-xs text-slate-400 font-medium uppercase">Paid Students</p>
      <h3 class="text-2xl font-bold text-white mt-1">{{ paid_count }}</h3>
    </div>
    <div class="p-3 bg-blue-500/10 border border-blue-500/20 rounded-lg text-blue-400">
      <i data-lucide="check-circle-2" class="w-6 h-6"></i>
    </div>
  </div>

  <div class="bg-slate-900 border border-slate-800 rounded-xl p-4 flex items-center justify-between">
    <div>
      <p class="text-xs text-slate-400 font-medium uppercase">Pending Due Count</p>
      <h3 class="text-2xl font-bold text-amber-400 mt-1">{{ unpaid_count }}</h3>
    </div>
    <div class="p-3 bg-amber-500/10 border border-amber-500/20 rounded-lg text-amber-400">
      <i data-lucide="alert-triangle" class="w-6 h-6"></i>
    </div>
  </div>
</div>

<div class="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-8">
  <!-- Record Payment Form -->
  <div class="lg:col-span-1 bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-4">
    <h3 class="text-sm font-bold text-white flex items-center gap-2">
      <i data-lucide="receipt" class="w-4 h-4 text-emerald-400"></i>
      Record Fee Payment
    </h3>

    <form method="post" class="space-y-3">
      {% csrf_token %}
      <input type="hidden" name="action" value="record_payment" />

      <div>
        <label class="block text-xs font-medium text-slate-300 mb-1">Student (ID / Phone / Name) *</label>
        <input type="text" name="scan_input" placeholder="Scan barcode, ID or phone..." class="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-xs text-white focus:border-emerald-500" required autofocus />
      </div>

      <div class="grid grid-cols-2 gap-3">
        <div>
          <label class="block text-xs font-medium text-slate-300 mb-1">Amount (Rs.) *</label>
          <input type="number" name="amount" placeholder="3500" step="50" class="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-xs text-white focus:border-emerald-500" required />
        </div>
        <div>
          <label class="block text-xs font-medium text-slate-300 mb-1">Month *</label>
          <input type="text" name="month" value="{{ selected_month }}" class="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-xs text-white focus:border-emerald-500" required />
        </div>
      </div>

      <div>
        <label class="block text-xs font-medium text-slate-300 mb-1">Payment Method</label>
        <select name="payment_method" class="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-xs text-white focus:border-emerald-500">
          <option value="Cash">Cash</option>
          <option value="Bank Transfer">Bank Transfer</option>
          <option value="Online">Online / Card</option>
        </select>
      </div>

      <div>
        <label class="block text-xs font-medium text-slate-300 mb-1">Note (Optional)</label>
        <input type="text" name="note" placeholder="e.g. Physics Theory + Paper Class" class="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-xs text-white focus:border-emerald-500" />
      </div>

      <div class="flex items-center gap-2 pt-1">
        <input type="checkbox" name="send_sms" id="send_receipt_sms" value="1" checked class="rounded bg-slate-950 border-slate-800 text-emerald-500 focus:ring-0" />
        <label for="send_receipt_sms" class="text-xs text-slate-200 cursor-pointer">Dispatch Instant SMS Receipt to Parent</label>
      </div>

      <button type="submit" class="w-full py-2.5 bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-bold rounded-lg text-xs flex items-center justify-center gap-2 transition">
        <i data-lucide="check" class="w-4 h-4"></i>
        Save & Issue Receipt
      </button>
    </form>
  </div>

  <!-- Due Reminder Broadcaster & Filter -->
  <div class="lg:col-span-2 space-y-4">
    <!-- Filter & 1-Click Reminder Row -->
    <div class="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-4">
      <div class="flex flex-col md:flex-row md:items-center justify-between gap-3 border-b border-slate-800/80 pb-3">
        <h3 class="text-sm font-bold text-white flex items-center gap-2">
          <i data-lucide="bell" class="w-4 h-4 text-amber-400"></i>
          1-Click Due Fee Reminders
        </h3>

        <!-- Month / Class Filter -->
        <form method="get" class="flex items-center gap-2">
          <input type="text" name="month" value="{{ selected_month }}" placeholder="Month" class="w-32 bg-slate-950 border border-slate-800 rounded px-2.5 py-1 text-xs text-white" />
          <select name="class_name" class="bg-slate-950 border border-slate-800 rounded px-2.5 py-1 text-xs text-white">
            <option value="">All Classes</option>
            {% for c in classes %}
              <option value="{{ c }}" {% if selected_class == c %}selected{% endif %}>{{ c }}</option>
            {% endfor %}
          </select>
          <button type="submit" class="px-2.5 py-1 bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-semibold rounded transition">Filter</button>
        </form>
      </div>

      <form method="post" class="space-y-3">
        {% csrf_token %}
        <input type="hidden" name="action" value="broadcast_fee_reminders" />
        <input type="hidden" name="target_month" value="{{ selected_month }}" />
        <input type="hidden" name="target_class" value="{{ selected_class }}" />

        <div>
          <label class="block text-xs font-medium text-slate-300 mb-1">Reminder Message to All {{ unpaid_count }} Unpaid Students</label>
          <textarea name="reminder_template" rows="2" class="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-xs text-white font-mono focus:border-emerald-500" required>Dear Parent, this is a gentle reminder that monthly class fees for {name} ({class_name}) for {month} are now due. Thank you!</textarea>
        </div>

        <button type="submit" onclick="return confirm('Send due fee reminder SMS to all {{ unpaid_count }} unpaid students for {{ selected_month }}?');" class="py-2 px-4 bg-amber-500 hover:bg-amber-400 text-slate-950 font-bold rounded-lg text-xs flex items-center gap-2 transition" {% if unpaid_count == 0 %}disabled{% endif %}>
          <i data-lucide="send" class="w-4 h-4"></i>
          Send Reminder SMS to {{ unpaid_count }} Unpaid Parents
        </button>
      </form>
    </div>

    <!-- Receipts Ledger Table -->
    <div class="bg-slate-900 border border-slate-800 rounded-xl p-5 space-y-3">
      <h3 class="text-sm font-bold text-white flex items-center gap-2">
        <i data-lucide="list" class="w-4 h-4 text-emerald-400"></i>
        Fee Receipts Ledger ({{ selected_month }})
      </h3>

      <div class="overflow-x-auto max-h-80 scrollbar-thin">
        <table class="w-full text-left text-xs">
          <thead class="text-slate-400 uppercase bg-slate-950/60 sticky top-0">
            <tr>
              <th class="px-3 py-2">Receipt #</th>
              <th class="px-3 py-2">Student</th>
              <th class="px-3 py-2">Amount</th>
              <th class="px-3 py-2">Date / Method</th>
              <th class="px-3 py-2">SMS Receipt</th>
              <th class="px-3 py-2 text-right">Action</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-slate-800/50">
            {% for p in payments %}
              <tr class="hover:bg-slate-800/20 text-slate-300">
                <td class="px-3 py-2.5 font-mono font-bold text-emerald-400">{{ p.receipt_number }}</td>
                <td class="px-3 py-2.5">
                  <div class="text-white font-medium">{{ p.student.full_name }}</div>
                  <div class="text-[11px] text-slate-400">{{ p.class_name|default:"General" }} &bull; {{ p.student.phone_e164 }}</div>
                </td>
                <td class="px-3 py-2.5 font-bold text-white">Rs. {{ p.amount|floatformat:2 }}</td>
                <td class="px-3 py-2.5">
                  <div>{{ p.payment_date|date:"M d, H:i" }}</div>
                  <div class="text-[11px] text-slate-400">{{ p.payment_method }}</div>
                </td>
                <td class="px-3 py-2.5">
                  {% if p.sms_job %}
                    <span class="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11px] font-semibold {% if p.sms_job.status == 'delivered' %}bg-emerald-500/10 text-emerald-400 border border-emerald-500/20{% elif p.sms_job.status == 'failed' %}bg-red-500/10 text-red-400 border border-red-500/20{% else %}bg-amber-500/10 text-amber-400 border border-amber-500/20{% endif %}">
                      {{ p.sms_job.status|title }}
                    </span>
                  {% else %}
                    <span class="text-slate-500 text-[11px]">No SMS</span>
                  {% endif %}
                </td>
                <td class="px-3 py-2.5 text-right">
                  <form method="post" onsubmit="return confirm('Delete receipt {{ p.receipt_number }}?');">
                    {% csrf_token %}
                    <input type="hidden" name="action" value="delete_payment" />
                    <input type="hidden" name="payment_id" value="{{ p.id }}" />
                    <button type="submit" class="p-1 text-slate-500 hover:text-red-400 transition" title="Delete Receipt">
                      <i data-lucide="trash-2" class="w-3.5 h-3.5"></i>
                    </button>
                  </form>
                </td>
              </tr>
            {% empty %}
              <tr>
                <td colspan="6" class="px-3 py-6 text-center text-slate-500">No payment receipts recorded for {{ selected_month }}.</td>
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

---

### 6. Run Migrations

Open your terminal in `C:\student-messenger\backend\` and run standard Django migrations:

```bash
python manage.py makemigrations core
python manage.py migrate
```

---

### What You Now Have
1. **Exam Marks & Report Cards (`/exams/`):**
   - Upload any `.csv` or `.xlsx` marks sheet.
   - Live template rendering automatically replaces `{Math}`, `{Science}`, `{Total}`, `{Rank}`, etc.
   - 1-Click bulk dispatch with SIM auto-routing.
2. **Monthly Fee Management & Instant SMS Receipts (`/fees/`):**
   - Instant student lookup & payment entry with auto-generated receipt numbers (`REC-2026-0001`).
   - Dispatches Priority-1 SMS receipt straight to the parent's phone.
   - Live Monthly Ledger showing Paid vs Unpaid breakdown with a 1-Click **Send Due Fee Reminders** button.