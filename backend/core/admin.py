from django.contrib import admin
from .models import Student, Group, Device, Campaign, SendingJob, MessageTemplate

@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'phone_e164', 'class_name', 'is_active', 'is_opted_out', 'created_at')
    search_fields = ('full_name', 'phone_e164', 'class_name')
    list_filter = ('class_name', 'is_active', 'is_opted_out')

@admin.register(Group)
class GroupAdmin(admin.ModelAdmin):
    list_display = ('name', 'description', 'created_at')
    filter_horizontal = ('students',)

@admin.register(Device)
class DeviceAdmin(admin.ModelAdmin):
    list_display = ('name', 'android_version', 'selected_sim_slot', 'last_seen', 'send_delay_ms', 'auto_retry_unknown')
    readonly_fields = ('device_token',)

@admin.register(Campaign)
class CampaignAdmin(admin.ModelAdmin):
    list_display = ('title', 'status', 'device', 'sim_slot', 'total_recipients', 'sent_count', 'failed_count', 'created_at')
    list_filter = ('status',)

@admin.register(SendingJob)
class SendingJobAdmin(admin.ModelAdmin):
    list_display = ('phone_number', 'campaign', 'status', 'retry_count', 'claimed_at', 'completed_at')
    list_filter = ('status', 'campaign')
    search_fields = ('phone_number', 'rendered_message')

@admin.register(MessageTemplate)
class MessageTemplateAdmin(admin.ModelAdmin):
    list_display = ('title', 'created_at')