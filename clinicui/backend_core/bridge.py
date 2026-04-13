from __future__ import annotations

import logging
from typing import Any, Dict, List

from django.db.models import Prefetch

from backend_data.models import AIChatLog, AnalysisResult, DiaryEntry, Doctor, Notification, Patient
from backend_data.utils import dt_from_ts, stable_id, ts_iso, unix_ts
from .analysis import assess_risk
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
    import_daily_record_payloads([payload])

    patient_key = str(payload.get('patient_key') or '').strip()
    timestamp = unix_ts(payload.get('timestamp'))
    transcript_text = str(payload.get('record_text') or '').strip()
    entry_id = stable_id('diary', f"{patient_key}|{timestamp}|{transcript_text}")
    entry = (
        DiaryEntry.objects.select_related('patient', 'doctor')
        .prefetch_related(
            Prefetch(
                'analysis_results',
                queryset=AnalysisResult.objects.order_by('-created_at'),
                to_attr='prefetched_analysis_results',
            )
        )
        .get(id=entry_id)
    )
    analysis = entry.prefetched_analysis_results[0] if entry.prefetched_analysis_results else None
    notification = Notification.objects.filter(id=stable_id('notif', entry.id + ('RISK_ALERT' if analysis and analysis.risk_level in {'HIGH', 'MEDIUM'} else 'SYSTEM_INFO'))).first()
    return {
        'diary_entry': serialize_diary_entry(entry),
        'analysis': serialize_analysis(analysis) if analysis else {},
        'notification': serialize_notification(notification) if notification else {},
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
    rows = Notification.objects.select_related('doctor', 'patient').filter(read_at__isnull=True).order_by('-created_at')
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
    rows = Notification.objects.select_related('patient').filter(read_at__isnull=True).order_by('-created_at')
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
) -> List[Dict[str, Any]]:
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
        analysis = diary.prefetched_analysis_results[0] if diary.prefetched_analysis_results else None
        out.append(
            {
                'created_at': unix_ts(diary.created_at),
                'created_at_iso': ts_iso(diary.event_timestamp or unix_ts(diary.created_at)),
                'record_text': diary.transcript_text,
                'stress': diary.stress,
                'mood': diary.mood,
                'sleep': diary.sleep,
                'risk_level': analysis.risk_level if analysis else 'LOW',
                'risk_score': analysis.risk_score if analysis else 0,
                'emotion_label': analysis.emotion_label if analysis else 'neutral',
                'ai_sentiment_label': diary.ai_sentiment_label,
                'ai_sentiment_confidence': diary.ai_sentiment_confidence,
            }
        )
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
