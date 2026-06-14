from __future__ import annotations

import datetime
import time as _time
from datetime import timedelta

from django.test import TestCase, override_settings
from django.utils import timezone

from backend_data.models import DiaryEntry, Doctor, Notification, Patient, PatientSchedule, User
from backend_data.utils import stable_id
from clinicui.tasks import send_missed_record_reminders


TEST_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']


# FR-10 — eksik kayıt hatırlatma beat task'ı (clinicui.tasks.
# send_missed_record_reminders). Task doğrudan çağrılır ({"scanned","sent"}
# döner); Celery/Redis gerekmez.
#
# Determinizm: reminder_hour=time(0,0) → her zaman "şu anki saatten önce/eşit"
# (reminder_hour__lte=current_time daima eşleşir). created_at TimestampedModel'de
# default=timezone.now olduğu için create(..., created_at=...) ile geriye damgalanır.
@override_settings(PASSWORD_HASHERS=TEST_HASHERS)
class MissedRecordReminderTests(TestCase):
    def setUp(self):
        self.password = 'Pass12345!'
        self.doctor_user = User.objects.create_user(
            username='doctor_rem',
            password=self.password,
            role=User.ROLE_DOCTOR,
        )
        self.patient_user = User.objects.create_user(
            username='patient_rem',
            password=self.password,
            role=User.ROLE_PATIENT,
        )
        self.doctor = Doctor.objects.create(
            id=stable_id('doctor', self.doctor_user.username),
            user=self.doctor_user,
            username=self.doctor_user.username,
            full_name='Dr Reminder',
        )
        self.patient = Patient.objects.create(
            id=stable_id('patient', self.patient_user.username),
            user=self.patient_user,
            doctor=self.doctor,
            username=self.patient_user.username,
            full_name='Patient Reminder',
            approved=True,
        )

    def _make_schedule(
        self,
        *,
        kind=PatientSchedule.KIND_DAILY,
        value=1,
        active=True,
        created_days_ago=0,
    ) -> PatientSchedule:
        return PatientSchedule.objects.create(
            id=stable_id('schedule', self.patient.id),
            patient=self.patient,
            frequency_kind=kind,
            frequency_value=value,
            reminder_hour=datetime.time(0, 0),
            active=active,
            created_at=timezone.now() - timedelta(days=created_days_ago),
        )

    def _make_record_today(self) -> DiaryEntry:
        return DiaryEntry.objects.create(
            id=stable_id('diary', 'rem-today'),
            patient=self.patient,
            doctor=self.doctor,
            patient_key=self.patient.username,
            patient_name=self.patient.full_name,
            doctor_name=self.doctor.full_name,
            transcript_text='bugünkü kayıt',
            status=DiaryEntry.STATUS_PENDING,
            event_timestamp=int(_time.time()),
            created_at=timezone.now(),
        )

    def _reminder_notifications(self):
        return Notification.objects.filter(
            patient=self.patient,
            type=Notification.TYPE_SYSTEM_INFO,
            channel=Notification.CHANNEL_IN_APP,
        )

    # --- DAILY, bugün kayıt yok → 1 bildirim -----------------------------
    def test_daily_no_record_today_sends_one(self):
        self._make_schedule(kind=PatientSchedule.KIND_DAILY)

        result = send_missed_record_reminders()

        self.assertEqual(result['sent'], 1)
        self.assertEqual(self._reminder_notifications().count(), 1)

    # --- bugün kayıt var → bastırılır ------------------------------------
    def test_record_today_suppresses_reminder(self):
        self._make_schedule(kind=PatientSchedule.KIND_DAILY)
        self._make_record_today()

        result = send_missed_record_reminders()

        self.assertEqual(result['sent'], 0)
        self.assertEqual(self._reminder_notifications().count(), 0)

    # --- pasif schedule → taranmaz --------------------------------------
    def test_inactive_schedule_skipped(self):
        self._make_schedule(kind=PatientSchedule.KIND_DAILY, active=False)

        result = send_missed_record_reminders()

        self.assertEqual(result['scanned'], 0)
        self.assertEqual(result['sent'], 0)
        self.assertEqual(self._reminder_notifications().count(), 0)

    # --- EVERY_N_DAYS: beklenen günde tetikler ---------------------------
    def test_every_n_days_fires_on_due_day(self):
        # 6 gün önce başladı, freq=3 → 6 % 3 == 0 → bugün beklenen gün.
        self._make_schedule(
            kind=PatientSchedule.KIND_EVERY_N_DAYS,
            value=3,
            created_days_ago=6,
        )

        result = send_missed_record_reminders()

        self.assertEqual(result['sent'], 1)
        self.assertEqual(self._reminder_notifications().count(), 1)

    # --- EVERY_N_DAYS: beklenmeyen günde atlar ---------------------------
    def test_every_n_days_skips_off_day(self):
        # 5 gün önce başladı, freq=3 → 5 % 3 == 2 → bugün beklenen gün değil.
        self._make_schedule(
            kind=PatientSchedule.KIND_EVERY_N_DAYS,
            value=3,
            created_days_ago=5,
        )

        result = send_missed_record_reminders()

        # Schedule taranır ama bildirim üretilmez.
        self.assertEqual(result['scanned'], 1)
        self.assertEqual(result['sent'], 0)
        self.assertEqual(self._reminder_notifications().count(), 0)

    # --- idempotency: iki kez koş → tek bildirim -------------------------
    def test_idempotent_across_runs(self):
        self._make_schedule(kind=PatientSchedule.KIND_DAILY)

        first = send_missed_record_reminders()
        second = send_missed_record_reminders()

        self.assertEqual(first['sent'], 1)
        # stable_id (patient.id|YYYY-MM-DD) → update_or_create, çoğalmaz.
        self.assertEqual(second['sent'], 0)
        self.assertEqual(self._reminder_notifications().count(), 1)
