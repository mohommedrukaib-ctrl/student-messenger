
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
