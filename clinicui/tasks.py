from __future__ import annotations

import logging

try:
    from celery import shared_task
except Exception:
    def shared_task(*_args, **_kwargs):
        def decorator(func):
            return func
        return decorator

from clinicui.backend_core.pipeline import run_analysis_pipeline_now

logger = logging.getLogger('clinicui.tasks')


@shared_task(
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_jitter=True,
    max_retries=3,
    soft_time_limit=110,
    time_limit=120,
)
def run_analysis_pipeline(self, diary_id: str):
    return run_analysis_pipeline_now(diary_id)


@shared_task
def purge_old_audio_task():
    """P1-6 — Audio retention beat task wrapper.

    Management command (`purge_old_audio`) gerçek mantığı barındırır; bu
    wrapper sadece beat'in import edebileceği bir Celery entry-point. CLI
    olarak da çalıştırılabilmesi için kod komutta tutuluyor (test edilebilir,
    `--dry-run` ile manuel denenebilir).
    """
    from django.core.management import call_command
    call_command('purge_old_audio')
    return {'ok': True}


@shared_task
def purge_old_notifications_task():
    """KVKK retention beat task wrapper — eski in-app bildirimleri temizler.

    Management command (`purge_old_notifications`) gerçek mantığı barındırır;
    bu wrapper sadece beat'in import edebileceği Celery entry-point'i. CLI
    olarak `--dry-run` ile manuel denenebilir, test edilebilir.
    """
    from django.core.management import call_command
    call_command('purge_old_notifications')
    return {'ok': True}


@shared_task
def send_missed_record_reminders():
    """FR-10 — Aktif PatientSchedule'ları tarayıp eksik kayıt için bildirim üretir.

    Beat task'ı `settings.CELERY_BEAT_SCHEDULE` üzerinden periyodik koşar
    (default 15 dakika; `REMINDER_BEAT_INTERVAL_SECONDS` env'iyle override).

    Kapsam kuralları:
      - Yalnız `active=True` schedule'lar.
      - `reminder_hour` şu anki yerel saatten önce/eşit olmalı (saat henüz
        gelmediyse atla — yarın yeniden bakılır).
      - `EVERY_N_DAYS`: `(today - created_at.date()).days % frequency_value == 0`.
      - Bugün için `DiaryEntry` zaten varsa hatırlatma gönderme.

    Idempotency: stable_id `('notif_reminder', f'{patient.id}|YYYY-MM-DD')` →
    aynı gün tekrar koşunca update_or_create, çoğalmaz.

    Kanal seçimi: yalnız `IN_APP`. Email/web-push reminder spam'ı önlemek için
    bilinçli dışarıda — risk uyarısı dışındaki bildirimler dropdown'a düşer
    (`storage._notification_shape_for_analysis` ile aynı politika).
    """
    # Lazy import: shared_task decorator app boot'unda; modeller henüz hazır
    # olmayabilir (özellikle CI test ortamında).
    from datetime import datetime
    from django.utils import timezone
    from backend_data.models import DiaryEntry, Notification, PatientSchedule
    from backend_data.utils import stable_id

    now = timezone.localtime()
    today = now.date()
    current_time = now.time()

    schedules = (
        PatientSchedule.objects
        .filter(active=True, reminder_hour__lte=current_time)
        .select_related('patient', 'patient__doctor')
    )

    scanned = 0
    sent = 0
    for schedule in schedules:
        scanned += 1
        patient = schedule.patient
        doctor = patient.doctor

        # EVERY_N_DAYS: created_at.date() baseline; bugün beklenen gün mü?
        if schedule.frequency_kind == PatientSchedule.KIND_EVERY_N_DAYS:
            baseline = timezone.localtime(schedule.created_at).date()
            days_since = (today - baseline).days
            if days_since < 0 or days_since % max(schedule.frequency_value, 1) != 0:
                continue

        has_record_today = DiaryEntry.objects.filter(
            patient=patient,
            created_at__date=today,
        ).exists()
        if has_record_today:
            continue

        notif_id = stable_id('notif_reminder', f'{patient.id}|{today.isoformat()}')
        _, created = Notification.objects.update_or_create(
            id=notif_id,
            defaults={
                'doctor': doctor,
                'patient': patient,
                'doctor_name': doctor.full_name if doctor else '',
                'patient_name': patient.full_name,
                'type': Notification.TYPE_SYSTEM_INFO,
                'channel': Notification.CHANNEL_IN_APP,
                'status': Notification.STATUS_SENT,
                'title': 'Eksik günlük kayıt',
                'text': f'{patient.full_name} bugün için günlük kayıt bırakmadı.',
                'sent_at': now,
            },
        )
        if created:
            sent += 1

    logger.info(
        'Reminder beat done: scanned=%s sent=%s at=%s',
        scanned, sent, now.isoformat(),
    )
    return {'scanned': scanned, 'sent': sent}
