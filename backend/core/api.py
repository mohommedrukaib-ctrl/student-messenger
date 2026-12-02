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
    device.is_online = True
    device.save(update_fields=["battery_level", "battery_temp", "is_charging", "last_seen", "is_online"])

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