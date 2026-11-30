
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
