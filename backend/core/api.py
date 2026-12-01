import uuid
from typing import List, Optional, Dict, Any
from datetime import datetime

from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from ninja import NinjaAPI, Schema
from ninja.security import HttpBearer

# Dynamic compatibility for Device / AndroidDevice model
try:
    from .models import Device
except ImportError:
    from .models import AndroidDevice as Device

from .models import Campaign, SendingJob, Student
from .utils import detect_sri_lankan_carrier

api = NinjaAPI(
    title="Student Messenger Gateway API",
    version="2.0.0",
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
            # Update heartbeat timestamp
            device.last_seen = timezone.now()
            device.save(update_fields=["last_seen"])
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
    battery_level: Optional[int] = None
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
    status: str  # 'delivered' or 'failed'
    error_message: Optional[str] = ""


class GenericStatusResponse(Schema):
    status: str
    message: Optional[str] = ""


# ---------------------------------------------------------------------------
# 1. Device Registration / Pairing
# ---------------------------------------------------------------------------
@api.post("/device/register", response=DeviceRegisterResponse)
def register_device(request, payload: DeviceRegisterSchema):
    # Verify pairing secret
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
            sim_cards=sim_data,
            last_seen=timezone.now(),
        )
    else:
        # Update existing device info
        if payload.name:
            device.name = payload.name
        device.android_version = payload.android_version or device.android_version
        device.sim_cards = sim_data
        device.last_seen = timezone.now()
        device.save()

    return {
        "status": "paired",
        "device_token": device.device_token,
        "name": device.name,
        "selected_sim_slot": device.selected_sim_slot,
        "send_delay_ms": getattr(device, "send_delay_ms", 2000),
    }


# ---------------------------------------------------------------------------
# 2. Heartbeat Keepalive
# ---------------------------------------------------------------------------
@api.post("/device/heartbeat", response=HeartbeatResponse, auth=DeviceBearer())
def device_heartbeat(request, payload: HeartbeatSchema):
    device = request.auth
    now = timezone.now()

    # Unlock any scheduled campaigns whose scheduled time has passed
    Campaign.objects.filter(
        status="scheduled",
        scheduled_at__isnull=False,
        scheduled_at__lte=now,
    ).update(status="running")

    active_campaigns = Campaign.objects.filter(status="running").count()
    pending_jobs = SendingJob.objects.filter(
        status="pending", campaign__status="running"
    ).count()

    return {
        "status": "healthy",
        "active_campaigns": active_campaigns,
        "pending_jobs_count": pending_jobs,
    }


# ---------------------------------------------------------------------------
# 3. Two-Phase Atomic Job Claiming (PostgreSQL & SQLite Safe)
# ---------------------------------------------------------------------------
@api.post("/device/jobs/claim", response=JobClaimResponse, auth=DeviceBearer())
def claim_jobs(request, payload: JobClaimPayload):
    device = request.auth
    now = timezone.now()
    batch_size = max(1, min(payload.batch_size or 1, 10))

    with transaction.atomic():
        # Unlock scheduled campaigns whose time has passed
        Campaign.objects.filter(
            status="scheduled",
            scheduled_at__isnull=False,
            scheduled_at__lte=now,
        ).update(status="running")

        # Phase 1: Select candidate IDs without table locks
        candidate_ids = list(
            SendingJob.objects.filter(
                status="pending",
                campaign__status="running",
            )
            .filter(Q(campaign__device__isnull=True) | Q(campaign__device=device))
            .order_by("created_at")
            .values_list("id", flat=True)[:batch_size]
        )

        if not candidate_ids:
            return {"jobs": []}

        # Phase 2: Lock ONLY the SendingJob rows (no nullable outer joins on student)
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
            carrier_name = carrier_info.get("carrier", "Cellular")

            # SIM Slot Routing Logic:
            # 0 = Smart Auto-Route (Dialog -> SIM 1, Mobitel -> SIM 2)
            # 1 = SIM 1
            # 2 = SIM 2
            camp_sim = job.campaign.sim_slot
            if camp_sim == 0:
                assigned_sim = carrier_info.get("recommended_sim", 1)
            elif camp_sim in (1, 2):
                assigned_sim = camp_sim
            else:
                assigned_sim = device.selected_sim_slot or 1

            if hasattr(job, "assigned_sim_slot"):
                job.assigned_sim_slot = assigned_sim

            job.save(update_fields=["status", "claimed_at"] + (["assigned_sim_slot"] if hasattr(job, "assigned_sim_slot") else []))

            # Retrieve student name safely from payload or relationship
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
# 4. Job Result Delivery Reporting
# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# 4. Job Result Delivery Reporting (Safe Model Field Handling)
# ---------------------------------------------------------------------------
@api.post("/device/jobs/{job_id}/result", response=GenericStatusResponse, auth=DeviceBearer())
def report_job_result(request, job_id: str, payload: JobResultPayload):
    job = get_object_or_404(SendingJob, id=job_id)

    status_val = payload.status.lower()
    update_fields = ["status", "error_message"]

    if status_val in ("delivered", "submitted"):
        job.status = "delivered"
        job.error_message = ""
        # Check if timestamp fields exist before saving
        if hasattr(job, "delivered_at"):
            job.delivered_at = timezone.now()
            update_fields.append("delivered_at")
        elif hasattr(job, "sent_at"):
            job.sent_at = timezone.now()
            update_fields.append("sent_at")
    else:
        job.status = "failed"
        job.error_message = payload.error_message or "Radio dispatch failure"

    job.save(update_fields=update_fields)

    # Update campaign counter aggregations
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

