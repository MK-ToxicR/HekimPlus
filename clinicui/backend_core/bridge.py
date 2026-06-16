from __future__ import annotations

import logging
from typing import Any, Dict, List

from django.db.models import Prefetch

from backend_data.models import AIChatLog, AnalysisResult, DiaryEntry, Doctor, Notification, Patient
from backend_data.utils import dt_from_ts, stable_id, ts_iso, unix_ts
from .pipeline import enqueue_diary_analysis
from .storage import (
    ensure_doctor_for_name,
    ensure_patient_for_runtime,
    import_daily_record_payloads,
    list_doctor_rows,
    list_patient_rows,
    load_state,
    serialize_ai_chat,
    serialize_analysis,
    serialize_diary_entry,
    serialize_daily_record_payload,
    diary_audio_access_url,
    serialize_notification,
)

logger = logging.getLogger('clinicui.backend_core.bridge')


def sync_users_from_demo_files(hekim_file: str, danisan_file: str) -> Dict[str, Any]:
    # Legacy compatibility helper: runtime state now comes from ORM only.
    # No txt/json import, backend_state.json read, or file sync happens during request handling.
    state = load_state()
    state['users'] = {
        'doctors': list_doctor_rows(),
        'patients': list_patient_rows(),
    }
    return state


def _doctor_for_name(doctor_name: str) -> Doctor | None:
    return ensure_doctor_for_name(doctor_name, create_placeholder=False)


def process_daily_record_backend(*, hekim_file: str, danisan_file: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    # P0-1 — NFR-3, M-4: Live request akışında analiz request thread'inde
    # çalışmaz. İki aşama: (1) DiaryEntry persist (atomik); (2) atomik
    # transaction kapandıktan sonra `enqueue_diary_analysis` ile kuyrukla
    # (Celery yoksa sync fallback). Bu sayede ANALYSIS_PIPELINE_MODE=celery
    # ile uygulama anında 200 döner; STT+NLP arka planda yürür.
    summary = import_daily_record_payloads([payload], run_analysis=False)
    diary_ids = summary.get('diary_ids') or []
    if not diary_ids:
        return {'diary_entry': {}, 'analysis': {}, 'notification': {}, 'queued': False}
    diary_id = diary_ids[0]

    # Kuyruğa devret — mode='celery' ise immediately enqueue ve dön;
    # mode='sync' ise pipeline gerçekten çalışır ve sonuçları döner.
    pipeline_result = enqueue_diary_analysis(diary_id)
    queued = bool(pipeline_result.get('queued'))

    # DB'den taze oku — sync modda analiz/bildirim zaten yazıldı,
    # celery modda henüz worker çalışmadıysa boş kalır (kabul edilebilir;
    # caller `queued=True` bayrağına bakarak davranışını ayarlar).
    entry = (
        DiaryEntry.objects.select_related('patient', 'doctor')
        .prefetch_related(
            Prefetch(
                'analysis_results',
                queryset=AnalysisResult.objects.order_by('-created_at'),
                to_attr='prefetched_analysis_results',
            )
        )
        .get(id=diary_id)
    )
    analysis = entry.prefetched_analysis_results[0] if entry.prefetched_analysis_results else None
    notification_type = (
        Notification.TYPE_RISK_ALERT
        if analysis and analysis.risk_level in {AnalysisResult.RISK_HIGH, AnalysisResult.RISK_MEDIUM}
        else Notification.TYPE_SYSTEM_INFO
    )
    # P0-5: stable_id formatı (entry|type|channel)'a değişti; eski id seed'i
    # yerine FK + type + channel sorgusu ile in-app satırı çekiyoruz.
    notification = (
        Notification.objects
        .filter(
            diary_entry=entry,
            type=notification_type,
            channel=Notification.CHANNEL_IN_APP,
        )
        .order_by('-created_at')
        .first()
    )
    return {
        'diary_entry': serialize_diary_entry(entry),
        'analysis': serialize_analysis(analysis) if analysis else {},
        'notification': serialize_notification(notification) if notification else {},
        'queued': queued,
        'task_id': pipeline_result.get('task_id', ''),
    }


def record_ai_chat(
    *,
    hekim_file: str,
    danisan_file: str,
    patient_key: str,
    patient_name: str,
    doctor_name: str,
    user_message: str,
    ai_result: Dict[str, Any],
) -> Dict[str, Any]:
    patient = ensure_patient_for_runtime(
        patient_key=patient_key,
        patient_name=patient_name,
        doctor_name=doctor_name,
    )
    doctor = patient.doctor or ensure_doctor_for_name(doctor_name)
    created_at = unix_ts()
    row = AIChatLog.objects.create(
        id=stable_id('aichat', f"{patient_key}|{created_at}|{user_message}"),
        patient=patient,
        doctor=doctor,
        patient_key=patient_key or patient.username,
        patient_name=patient_name or patient.full_name,
        doctor_name=doctor_name or (doctor.full_name if doctor else ''),
        user_message=user_message,
        ai_reply=str(ai_result.get('reply') or ''),
        ai_sentiment_label=str(ai_result.get('sentiment', {}).get('label') or ''),
        ai_sentiment_confidence=float(ai_result.get('sentiment', {}).get('confidence') or 0),
        ai_provider=str(ai_result.get('provider') or ''),
        ai_model_id=str(ai_result.get('model_id') or ''),
        ai_crisis_hint=bool(ai_result.get('flags', {}).get('crisis_hint', False)),
        created_at=dt_from_ts(created_at),
    )
    if row.ai_crisis_hint:
        Notification.objects.update_or_create(
            id=stable_id('notif', row.id + 'AIHIGH'),
            defaults={
                'doctor': doctor,
                'patient': patient,
                'doctor_name': row.doctor_name,
                'patient_name': row.patient_name,
                'type': 'RISK_ALERT',
                'channel': 'IN_APP',
                'status': 'SENT',
                'title': 'AI sohbetinde kriz sinyali',
                'text': f"{row.patient_name} • AI sohbetinde kriz işareti algılandı",
                'created_at': dt_from_ts(created_at),
                'sent_at': dt_from_ts(created_at),
            },
        )
    logger.info('AI chat recorded: patient_key=%s doctor_name=%s crisis=%s', patient_key, doctor_name, row.ai_crisis_hint)
    return serialize_ai_chat(row)


def list_doctor_notifications(
    doctor_name: str,
    limit: int = 8,
    *,
    doctor_username: str = '',
) -> List[Dict[str, Any]]:
    # P0-5: dropdown yalnız in-app feed'i gösterir; EMAIL/WEB_PUSH dispatcher
    # kayıtları gönderim katmanına aittir, UI'da gürültü yapmamalı.
    rows = (
        Notification.objects.select_related('doctor', 'patient')
        .filter(read_at__isnull=True, channel=Notification.CHANNEL_IN_APP)
        .order_by('-created_at')
    )
    if doctor_username:
        rows = rows.filter(doctor__username=doctor_username)
    else:
        rows = rows.filter(doctor_name=doctor_name)
    rows = rows[:limit]
    out = []
    for notification in rows:
        pname = notification.patient_name or ''
        action_url = '/doctor/patients/' + (f"?patient_name={pname}" if pname else '')
        out.append(
            {
                'id': notification.id,
                'title': notification.title or 'Bildirim',
                'text': notification.text or '',
                'action_text': 'Danışanı Aç',
                'action_url': '/doctor/patients/' + (f"?patient_key={notification.patient.username}" if getattr(notification, 'patient_id', None) and getattr(notification.patient, 'username', '') else (f"?patient_name={pname}" if pname else '')),
                'type': notification.type or 'SYSTEM_INFO',
                'created_at_iso': ts_iso(notification.created_at),
                'read_at': notification.read_at.isoformat() if notification.read_at else None,
            }
        )
    return out


def list_patient_notifications(
    patient_name: str,
    limit: int = 6,
    *,
    patient_key: str = '',
) -> List[Dict[str, Any]]:
    # P0-5: aynı şekilde danışan feed'i de yalnız in-app kanaldır.
    rows = (
        Notification.objects.select_related('patient')
        .filter(read_at__isnull=True, channel=Notification.CHANNEL_IN_APP)
        .order_by('-created_at')
    )
    if patient_key:
        rows = rows.filter(patient__username=patient_key)
    else:
        rows = rows.filter(patient_name=patient_name)
    rows = rows[:limit]
    out = []
    for notification in rows:
        created_at = unix_ts(notification.created_at)
        out.append(
            {
                'id': notification.id,
                'title': notification.title or 'Bildirim',
                'text': (notification.text or '') + (f" • {ts_iso(created_at)}" if created_at else ''),
                'action_text': 'Kayıt',
                'action_url': '/patient/record/',
                'type': notification.type or 'SYSTEM_INFO',
                'created_at_iso': ts_iso(created_at),
                'read_at': notification.read_at.isoformat() if notification.read_at else None,
            }
        )
    return out


def list_patient_history(
    patient_name: str,
    limit: int = 12,
    *,
    patient_key: str = '',
    include_analysis: bool = True,
) -> List[Dict[str, Any]]:
    # include_analysis=False, FR-6 gereği: analiz çıktıları danışana gösterilmez.
    diaries = DiaryEntry.objects.select_related('patient', 'doctor')
    if patient_key:
        diaries = diaries.filter(patient__username=patient_key)
    else:
        diaries = diaries.filter(patient_name=patient_name)
    diaries = (
        diaries
        .prefetch_related(
            Prefetch(
                'analysis_results',
                queryset=AnalysisResult.objects.order_by('-created_at'),
                to_attr='prefetched_analysis_results',
            )
        )
        .order_by('-created_at')[:limit]
    )
    out = []
    for diary in diaries:
        audio_url = diary_audio_access_url(diary)
        # Doktor ekranı FR-7 gereği audio + transcript + analiz görür;
        # danışan ekranında ise yalnız kendi kayıt metadatası döner, analiz gizlenir.
        row: Dict[str, Any] = {
            'id': diary.id,
            'created_at': unix_ts(diary.created_at),
            'created_at_iso': ts_iso(diary.event_timestamp or unix_ts(diary.created_at)),
            'status': diary.status,
            'audio_uri': audio_url,
            'audio_url': audio_url,
            'record_text': diary.transcript_text,
            'stress': diary.stress,
            'mood': diary.mood,
            'sleep': diary.sleep,
        }
        if include_analysis:
            analysis = diary.prefetched_analysis_results[0] if diary.prefetched_analysis_results else None
            row.update(
                {
                    'risk_level': analysis.risk_level if analysis else 'LOW',
                    'risk_score': analysis.risk_score if analysis else 0,
                    'emotion_label': analysis.emotion_label if analysis else 'neutral',
                    'ai_sentiment_label': diary.ai_sentiment_label,
                    'ai_sentiment_confidence': diary.ai_sentiment_confidence,
                }
            )
        out.append(row)
    return out


def list_doctor_patients_backend(doctor_name: str, *, doctor_username: str = '') -> List[Dict[str, Any]]:
    patients = Patient.objects.filter(approved=True)
    if doctor_username:
        patients = patients.filter(doctor__username=doctor_username)
    else:
        patients = patients.filter(doctor__full_name=doctor_name)
    patients = (
        patients
        .select_related('doctor')
        .order_by('full_name')
    )
    diaries = DiaryEntry.objects.select_related('patient', 'doctor')
    if doctor_username:
        diaries = diaries.filter(doctor__username=doctor_username)
    else:
        diaries = diaries.filter(doctor_name=doctor_name)
    diaries = (
        diaries
        .prefetch_related(
            Prefetch(
                'analysis_results',
                queryset=AnalysisResult.objects.order_by('-created_at'),
                to_attr='prefetched_analysis_results',
            )
        )
        .order_by('-event_timestamp', '-created_at')
    )
    latest_by_lookup: Dict[str, DiaryEntry] = {}
    for diary in diaries:
        for lookup in (
            diary.patient.username if diary.patient_id else '',
            diary.patient_key,
            diary.patient_name,
        ):
            clean_lookup = (lookup or '').strip()
            if clean_lookup and clean_lookup not in latest_by_lookup:
                latest_by_lookup[clean_lookup] = diary

    out = []
    for patient in patients:
        latest = (
            latest_by_lookup.get(patient.username)
            or latest_by_lookup.get(patient.full_name)
        )
        analysis = latest.prefetched_analysis_results[0] if latest and latest.prefetched_analysis_results else None
        out.append(
            {
                'id': patient.id,
                'username': patient.username,
                'full_name': patient.full_name,
                'approved': bool(patient.approved),
                'phone': patient.phone,
                'latest_record': serialize_diary_entry(latest) if latest else {},
                'latest_analysis': serialize_analysis(analysis) if analysis else {},
            }
        )
    return out
