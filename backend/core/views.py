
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

