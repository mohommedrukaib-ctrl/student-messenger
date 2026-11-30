from django.test import TestCase, Client
from .models import Student, Device, Campaign, SendingJob
from .utils import normalize_sri_lankan_phone, estimate_sms_segments, render_personalized_message


class StudentMessengerTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.device = Device.objects.create(name="Test Android", selected_sim_slot=1)
        self.student = Student.objects.create(
            full_name="Kasun Perera",
            phone_e164="+94771234567",
            class_name="2026 Physics"
        )

    def test_sri_lankan_phone_normalization(self):
        self.assertEqual(normalize_sri_lankan_phone("0771234567"), "+94771234567")
        self.assertEqual(normalize_sri_lankan_phone("771234567"), "+94771234567")
        self.assertEqual(normalize_sri_lankan_phone("071-987-6543"), "+94719876543")
        self.assertEqual(normalize_sri_lankan_phone("+94701112223"), "+94701112223")
        self.assertIsNone(normalize_sri_lankan_phone("0112345678"))
        self.assertIsNone(normalize_sri_lankan_phone("invalid"))

    def test_sms_segment_calculation_gsm7_and_unicode(self):
        gsm = estimate_sms_segments("Hello Kasun, class starts at 3PM.")
        self.assertEqual(gsm["encoding"], "GSM-7")
        self.assertEqual(gsm["segments"], 1)

        sinhala = estimate_sms_segments("à¶†à¶ºà·”à¶¶à·à·€à¶±à·Š à¶šà·ƒà·”à¶±à·Š, à¶…à¶¯ à¶´à¶±à·Šà¶­à·’à¶º à¶´à·à·€à·à¶­à·Šà·€à·š.")
        self.assertEqual(sinhala["encoding"], "UNICODE")
        self.assertEqual(sinhala["segments"], 1)

    def test_atomic_job_claiming_and_result_reporting(self):
        campaign = Campaign.objects.create(
            title="Test Run",
            message_template="Hi {{student_name}}",
            status="running",
            device=self.device,
            total_recipients=1,
        )
        job = SendingJob.objects.create(
            campaign=campaign,
            student=self.student,
            phone_number=self.student.phone_e164,
            rendered_message=render_personalized_message("Hi {{student_name}}", self.student.full_name),
            status="pending",
        )

        headers = {"HTTP_AUTHORIZATION": f"Bearer {self.device.device_token}"}
        res = self.client.post(
            "/api/device/jobs/claim",
            data='{"batch_size": 2}',
            content_type="application/json",
            **headers
        )
        self.assertEqual(res.status_code, 200)
        claimed_list = res.json()["jobs"]
        self.assertEqual(len(claimed_list), 1)
        self.assertEqual(claimed_list[0]["message"], "Hi Kasun Perera")

        res2 = self.client.post(
            "/api/device/jobs/claim",
            data='{"batch_size": 2}',
            content_type="application/json",
            **headers
        )
        self.assertEqual(len(res2.json()["jobs"]), 0)

        res3 = self.client.post(
            f"/api/device/jobs/{job.id}/result",
            data='{"status": "submitted", "error_message": ""}',
            content_type="application/json",
            **headers
        )
        self.assertEqual(res3.status_code, 200)
        campaign.refresh_from_db()
        self.assertEqual(campaign.sent_count, 1)
        self.assertEqual(campaign.status, "completed")