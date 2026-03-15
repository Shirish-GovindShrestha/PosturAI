import shutil
import tempfile

from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from core.models import ClassifierModelVersion, Patient, Report, SystemConfig, Therapist, User


class ReportSharingTests(TestCase):
    def setUp(self):
        self.temp_media_root = tempfile.mkdtemp()
        self.enterContext(override_settings(MEDIA_ROOT=self.temp_media_root))

        self.patient_user = User.objects.create_user(
            email='patient@example.com',
            password='password123',
            name='Patient One',
            user_type='patient',
        )
        self.therapist_user = User.objects.create_user(
            email='doctor@example.com',
            password='password123',
            name='Doctor One',
            user_type='therapist',
        )
        self.other_therapist_user = User.objects.create_user(
            email='other-doctor@example.com',
            password='password123',
            name='Doctor Two',
            user_type='therapist',
        )

        self.patient = Patient.objects.create(patient_id=self.patient_user)
        self.therapist = Therapist.objects.create(therapist_id=self.therapist_user)
        self.other_therapist = Therapist.objects.create(therapist_id=self.other_therapist_user)
        self.patient.therapist_id = self.therapist
        self.patient.save()

    def tearDown(self):
        shutil.rmtree(self.temp_media_root, ignore_errors=True)

    def _create_report(self):
        report = Report.objects.create(
            patient=self.patient,
            doctor=self.therapist,
            original_filename='scan.pdf',
            file_type='application/pdf',
            description='MRI report',
        )
        report.report_file.save('scan.pdf', ContentFile(b'%PDF-1.4 sample report'), save=True)
        return report

    def test_patient_can_upload_report(self):
        self.client.force_login(self.patient_user)

        response = self.client.post(
            reverse('upload_report'),
            {
                'description': 'X-ray results',
                'report_file': SimpleUploadedFile(
                    'xray.pdf',
                    b'%PDF-1.4 xray content',
                    content_type='application/pdf',
                ),
            },
        )

        self.assertRedirects(response, reverse('dashboard'))
        report = Report.objects.get()
        self.assertEqual(report.patient_id, str(self.patient.pk))
        self.assertEqual(report.doctor_id, str(self.therapist.pk))
        self.assertEqual(report.original_filename, 'xray.pdf')

    def test_only_owner_patient_and_assigned_therapist_can_access_report_file(self):
        report = self._create_report()

        self.client.force_login(self.patient_user)
        patient_preview = self.client.get(reverse('preview_report', args=[report.report_id]))
        self.assertEqual(patient_preview.status_code, 200)

        self.client.force_login(self.therapist_user)
        therapist_download = self.client.get(reverse('download_report', args=[report.report_id]))
        self.assertEqual(therapist_download.status_code, 200)

        self.client.force_login(self.other_therapist_user)
        unauthorized_preview = self.client.get(reverse('preview_report', args=[report.report_id]))
        self.assertEqual(unauthorized_preview.status_code, 404)

    def test_unassigned_therapist_cannot_open_patient_detail(self):
        self.client.force_login(self.other_therapist_user)

        response = self.client.get(reverse('patient_detail', args=[self.patient.patient_id_id]))

        self.assertEqual(response.status_code, 404)

    def test_other_therapist_cannot_take_over_assigned_patient(self):
        self.client.force_login(self.other_therapist_user)

        response = self.client.get(reverse('add_patient', args=[self.patient.patient_id_id]))

        self.assertRedirects(response, reverse('patient_list'))
        self.patient.refresh_from_db()
        self.assertEqual(str(self.patient.therapist_id_id), str(self.therapist.pk))

    def test_therapist_can_take_unassigned_patient(self):
        unassigned_user = User.objects.create_user(
            email='unassigned@example.com',
            password='password123',
            name='Unassigned Patient',
            user_type='patient',
        )
        unassigned_patient = Patient.objects.create(patient_id=unassigned_user)

        self.client.force_login(self.other_therapist_user)
        response = self.client.get(reverse('add_patient', args=[unassigned_patient.patient_id_id]))

        self.assertRedirects(response, reverse('patient_list'))
        unassigned_patient.refresh_from_db()
        self.assertEqual(str(unassigned_patient.therapist_id_id), str(self.other_therapist.pk))

    def test_demo_therapist_cannot_take_non_demo_patient(self):
        demo_therapist_user = User.objects.create_user(
            email='demo.therapist@posturai.com',
            password='password123',
            name='Dr. Demo Therapist',
            user_type='therapist',
        )
        demo_therapist = Therapist.objects.create(therapist_id=demo_therapist_user)

        regular_patient_user = User.objects.create_user(
            email='regular.patient@example.com',
            password='password123',
            name='Regular Patient',
            user_type='patient',
        )
        regular_patient = Patient.objects.create(patient_id=regular_patient_user)

        self.client.force_login(demo_therapist_user)
        response = self.client.get(reverse('add_patient', args=[regular_patient.patient_id_id]))

        self.assertRedirects(response, reverse('patient_list'))
        regular_patient.refresh_from_db()
        self.assertIsNone(regular_patient.therapist_id)
        self.assertNotEqual(str(regular_patient.therapist_id_id), str(demo_therapist.pk))

    def test_demo_therapist_can_take_demo_patient(self):
        demo_therapist_user = User.objects.create_user(
            email='demo.therapist@posturai.com',
            password='password123',
            name='Dr. Demo Therapist',
            user_type='therapist',
        )
        demo_therapist = Therapist.objects.create(therapist_id=demo_therapist_user)

        demo_patient_user = User.objects.create_user(
            email='demo.patient@posturai.com',
            password='password123',
            name='Demo Patient',
            user_type='patient',
        )
        demo_patient = Patient.objects.create(patient_id=demo_patient_user)

        self.client.force_login(demo_therapist_user)
        response = self.client.get(reverse('add_patient', args=[demo_patient.patient_id_id]))

        self.assertRedirects(response, reverse('patient_list'))
        demo_patient.refresh_from_db()
        self.assertEqual(str(demo_patient.therapist_id_id), str(demo_therapist.pk))

    def test_demo_therapist_cannot_view_non_demo_patient_detail(self):
        demo_therapist_user = User.objects.create_user(
            email='demo.therapist@posturai.com',
            password='password123',
            name='Dr. Demo Therapist',
            user_type='therapist',
        )
        demo_therapist = Therapist.objects.create(therapist_id=demo_therapist_user)

        regular_patient_user = User.objects.create_user(
            email='regular.patient2@example.com',
            password='password123',
            name='Regular Patient Two',
            user_type='patient',
        )
        regular_patient = Patient.objects.create(patient_id=regular_patient_user, therapist_id=demo_therapist)

        self.client.force_login(demo_therapist_user)
        response = self.client.get(reverse('patient_detail', args=[regular_patient.patient_id_id]))

        self.assertEqual(response.status_code, 404)

    def test_demo_therapist_patient_list_shows_only_demo_patient(self):
        demo_therapist_user = User.objects.create_user(
            email='demo.therapist@posturai.com',
            password='password123',
            name='Dr. Demo Therapist',
            user_type='therapist',
        )
        demo_therapist = Therapist.objects.create(therapist_id=demo_therapist_user)

        demo_patient_user = User.objects.create_user(
            email='demo.patient@posturai.com',
            password='password123',
            name='Demo Patient',
            user_type='patient',
        )
        Patient.objects.create(patient_id=demo_patient_user, therapist_id=demo_therapist)

        regular_patient_user = User.objects.create_user(
            email='regular.patient3@example.com',
            password='password123',
            name='Regular Hidden Patient',
            user_type='patient',
        )
        Patient.objects.create(patient_id=regular_patient_user, therapist_id=demo_therapist)

        self.client.force_login(demo_therapist_user)
        response = self.client.get(reverse('patient_list'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Demo Patient')
        self.assertNotContains(response, 'Regular Hidden Patient')

    def test_assigned_therapist_can_remove_patient_from_care(self):
        self.client.force_login(self.therapist_user)

        response = self.client.post(reverse('remove_patient', args=[self.patient.patient_id_id]))

        self.assertRedirects(response, reverse('patient_list'))
        self.patient.refresh_from_db()
        self.assertIsNone(self.patient.therapist_id)

    def test_other_therapist_cannot_remove_patient_from_care(self):
        self.client.force_login(self.other_therapist_user)

        response = self.client.post(reverse('remove_patient', args=[self.patient.patient_id_id]))

        self.assertRedirects(response, reverse('patient_list'))
        self.patient.refresh_from_db()
        self.assertEqual(str(self.patient.therapist_id_id), str(self.therapist.pk))

    def test_patient_can_delete_own_report(self):
        report = self._create_report()

        self.client.force_login(self.patient_user)
        response = self.client.post(reverse('delete_report', args=[report.report_id]))

        self.assertRedirects(response, reverse('dashboard'))
        self.assertFalse(Report.objects.filter(report_id=report.report_id).exists())

    def test_patient_can_replace_own_report(self):
        report = self._create_report()

        self.client.force_login(self.patient_user)
        response = self.client.post(
            reverse('replace_report', args=[report.report_id]),
            {
                'description': 'Updated scan report',
                'report_file': SimpleUploadedFile(
                    'updated_scan.png',
                    b'\x89PNG\r\n\x1a\nupdated-content',
                    content_type='image/png',
                ),
            },
        )

        self.assertRedirects(response, reverse('dashboard'))
        report.refresh_from_db()
        self.assertEqual(report.original_filename, 'updated_scan.png')
        self.assertEqual(report.file_type, 'image/png')
        self.assertEqual(report.description, 'Updated scan report')

    def test_therapist_cannot_delete_or_replace_patient_report(self):
        report = self._create_report()
        original_name = report.original_filename

        self.client.force_login(self.therapist_user)
        delete_response = self.client.post(reverse('delete_report', args=[report.report_id]))
        replace_response = self.client.post(
            reverse('replace_report', args=[report.report_id]),
            {
                'description': 'Malicious update',
                'report_file': SimpleUploadedFile(
                    'hack.pdf',
                    b'%PDF-1.4 hacked',
                    content_type='application/pdf',
                ),
            },
        )

        self.assertEqual(delete_response.status_code, 404)
        self.assertEqual(replace_response.status_code, 404)
        report.refresh_from_db()
        self.assertEqual(report.original_filename, original_name)


class AdminModuleTests(TestCase):
    def setUp(self):
        self.temp_media_root = tempfile.mkdtemp()
        self.enterContext(override_settings(MEDIA_ROOT=self.temp_media_root))

        self.admin_user = User.objects.create_user(
            email='admin@example.com',
            password='password123',
            name='Platform Admin',
            user_type='admin',
        )
        self.therapist_user = User.objects.create_user(
            email='therapist@example.com',
            password='password123',
            name='Therapist User',
            user_type='therapist',
        )
        self.therapist = Therapist.objects.create(therapist_id=self.therapist_user)

    def tearDown(self):
        shutil.rmtree(self.temp_media_root, ignore_errors=True)

    def _make_model_version(self, version_label, is_active=False):
        mv = ClassifierModelVersion.objects.create(
            version_label=version_label,
            is_active=is_active,
            uploaded_by=self.admin_user,
        )
        mv.model_file.save(f'{version_label}.onnx', ContentFile(b'fake-onnx-binary'), save=True)
        return mv

    def test_non_admin_cannot_access_admin_pages(self):
        self.client.force_login(self.therapist_user)
        response = self.client.get(reverse('admin_dashboard'))
        self.assertRedirects(response, reverse('dashboard'))

    def test_admin_can_access_admin_pages(self):
        self.client.force_login(self.admin_user)
        response = self.client.get(reverse('admin_dashboard'))
        self.assertEqual(response.status_code, 200)

    def test_admin_can_activate_model_version_and_update_config(self):
        self.client.force_login(self.admin_user)
        active = self._make_model_version('v1', is_active=True)
        target = self._make_model_version('v2', is_active=False)

        response = self.client.post(reverse('admin_model_activate', args=[target.model_id]))

        self.assertRedirects(response, reverse('admin_model_manager'))
        active.refresh_from_db()
        target.refresh_from_db()
        self.assertFalse(active.is_active)
        self.assertTrue(target.is_active)
        cfg = SystemConfig.objects.get(key='active_classifier_model')
        self.assertEqual(cfg.value, 'v2')