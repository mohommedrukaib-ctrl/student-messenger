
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
