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

from .models import (
    Student,
    MessageTemplate,
    Campaign,
    SendingJob,
)

# Compatibility aliases for Group and Device models
try:
    from .models import Group
except ImportError:
    from .models import ClassGroup as Group

try:
    from .models import Device
    AndroidDevice = Device
except ImportError:
    from .models import AndroidDevice
    Device = AndroidDevice

try:
    from .models import ParentGuardian
except ImportError:
    ParentGuardian = None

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
            sim_slot = int(request.POST.get('sim_slot', 1))  # 0 = Auto-Route, 1 = SIM 1, 2 = SIM 2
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