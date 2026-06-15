from __future__ import annotations

import logging
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Sequence

from django.conf import settings
from django.db import transaction
from django.db.models import Prefetch
from django.utils import timezone

from backend_data.models import (
    AIChatLog,
    AnalysisResult,
    ConsentRecord,
    DiaryEntry,
    Doctor,
    Notification,
    Patient,
    User,
)
from backend_data.utils import dt_from_ts, dt_iso, slugify_username, stable_id, ts_iso, unix_ts
from clinicui.services.notify import get_notification_dispatchers
from clinicui.services.risk import get_risk_analyzer

logger = logging.getLogger('clinicui.backend_core.storage')

_seed_lock = threading.Lock()
_seed_summary_cache: Dict[str, Any] | None = None


def default_state() -> Dict[str, Any]:
    return {
        'users': {'doctors': [], 'patients': []},
        'patient_invites': [],
        'password_reset_tokens': [],
        'diary_entries': [],
        'analyses': [],
        'notifications': [],
        'ai_chats': [],
        'meta': {'version': 2, 'updated_at': unix_ts()},
    }


def _analysis_prefetch() -> Prefetch:
    return Prefetch(
        'analysis_results',
        queryset=AnalysisResult.objects.order_by('-created_at'),
        to_attr='prefetched_analysis_results',
    )


def _latest_analysis(entry: DiaryEntry | None) -> AnalysisResult | None:
    if entry is None:
        return None
    prefetched = getattr(entry, 'prefetched_analysis_results', None)
    if prefetched is not None:
        return prefetched[0] if prefetched else None
    return entry.analysis_results.order_by('-created_at').first()


def serialize_doctor(doctor: Doctor) -> Dict[str, Any]:
    # P0.1: password alanı modelden kaldırıldı; serializer artık dışarı sızdırmaz.
    created_at = unix_ts(doctor.created_at)
    return {
        'id': doctor.id,
        'username': doctor.username,
        'full_name': doctor.full_name,
        'clinic_code': doctor.clinic_code,
        'title': doctor.title,
        'specialty': doctor.specialty,
        'phone': doctor.phone,
        'created_at': created_at,
        'created_at_iso': ts_iso(created_at),
    }


def serialize_patient(patient: Patient) -> Dict[str, Any]:
    # P0.1: password alanı kaldırıldı.
    created_at = unix_ts(patient.created_at)
    approved_at = unix_ts(patient.approved_at) if patient.approved_at else None
    doctor_name = patient.doctor.full_name if patient.doctor_id else ''
    return {
        'id': patient.id,
        'username': patient.username,
        'full_name': patient.full_name,
        'doctor_id': patient.doctor_id,
        'doctor_name': doctor_name,
        'phone': patient.phone,
        'approved': bool(patient.approved),
        'approved_at': approved_at,
        'approved_at_iso': ts_iso(approved_at) if approved_at else None,
        'created_at': created_at,
        'created_at_iso': ts_iso(created_at),
    }


def serialize_analysis(analysis: AnalysisResult) -> Dict[str, Any]:
    created_at = unix_ts(analysis.created_at)
    return {
        'id': analysis.id,
        'diary_id': analysis.diary_entry_id,
        'emotion_label': analysis.emotion_label,
        'intensity': analysis.intensity,
        'risk_level': analysis.risk_level,
        'risk_score': analysis.risk_score,
        'key_phrases_payload': analysis.key_phrases_payload or {},
        'created_at': created_at,
        'created_at_iso': ts_iso(created_at),
    }


def serialize_diary_entry(entry: DiaryEntry) -> Dict[str, Any]:
    created_at = unix_ts(entry.created_at)
    updated_at = unix_ts(entry.updated_at)
    audio_url = diary_audio_access_url(entry)
    return {
        'id': entry.id,
        'patient_key': entry.patient_key or entry.patient.username,
        'patient_name': entry.patient_name or entry.patient.full_name,
        'doctor_name': entry.doctor_name or (entry.doctor.full_name if entry.doctor_id else ''),
        'doctor_id': entry.doctor_id,
        'transcript_text': entry.transcript_text,
        'audio_uri': audio_url,
        'audio_url': audio_url,
        'status': entry.status,
        'review_status': entry.review_status,
        'stress': entry.stress,
        'risk': entry.risk,
        'badge': entry.badge,
        'mood': entry.mood,
        'mood_score': entry.mood_score,
        'sleep': entry.sleep,
        'ai_sentiment_label': entry.ai_sentiment_label,
        'ai_sentiment_confidence': entry.ai_sentiment_confidence,
        'ai_provider': entry.ai_provider,
        'ai_model_id': entry.ai_model_id,
        'ai_reply': entry.ai_reply,
        'ai_crisis_hint': bool(entry.ai_crisis_hint),
        'ai_disclaimer': entry.ai_disclaimer,
        'created_at': created_at,
        'created_at_iso': ts_iso(created_at),
        'updated_at': updated_at,
        'updated_at_iso': ts_iso(updated_at),
    }


def diary_audio_access_url(entry: DiaryEntry | None) -> str:
    # API cevaplarında storage path yerine yetki kontrollü endpoint gösterilir.
    if entry is None or not entry.audio_uri:
        return ''
    return f'/api/backend/diary/{entry.id}/audio/'


def serialize_notification(notification: Notification) -> Dict[str, Any]:
    created_at = unix_ts(notification.created_at)
    sent_at = unix_ts(notification.sent_at) if notification.sent_at else None
    read_at = unix_ts(notification.read_at) if notification.read_at else None
    return {
        'id': notification.id,
        'doctor_id': notification.doctor_id,
        'doctor_name': notification.doctor_name or (notification.doctor.full_name if notification.doctor_id else ''),
        'patient_name': notification.patient_name or (notification.patient.full_name if notification.patient_id else ''),
        'diary_id': notification.diary_entry_id,
        'type': notification.type,
        'channel': notification.channel,
        'status': notification.status,
        'title': notification.title,
        'text': notification.text,
        'created_at': created_at,
        'created_at_iso': ts_iso(created_at),
        'sent_at': sent_at,
        'sent_at_iso': ts_iso(sent_at) if sent_at else None,
        'read_at': read_at,
        'read_at_iso': ts_iso(read_at) if read_at else None,
    }


def serialize_ai_chat(chat: AIChatLog) -> Dict[str, Any]:
    created_at = unix_ts(chat.created_at)
    return {
        'id': chat.id,
        'patient_key': chat.patient_key or chat.patient.username,
        'patient_name': chat.patient_name or chat.patient.full_name,
        'doctor_name': chat.doctor_name or (chat.doctor.full_name if chat.doctor_id else ''),
        'doctor_id': chat.doctor_id,
        'user_message': chat.user_message,
        'ai_reply': chat.ai_reply,
        'ai_sentiment_label': chat.ai_sentiment_label,
        'ai_sentiment_confidence': chat.ai_sentiment_confidence,
        'ai_provider': chat.ai_provider,
        'ai_model_id': chat.ai_model_id,
        'ai_crisis_hint': bool(chat.ai_crisis_hint),
        'created_at': created_at,
        'created_at_iso': ts_iso(created_at),
    }


def load_state() -> Dict[str, Any]:
    """Legacy compatibility snapshot synthesized from ORM.

    Runtime reads no longer use backend_state.json as a source of truth.
    The file is kept only as a legacy/import-only artifact.
    """
    state = default_state()
    doctor_qs = Doctor.objects.order_by('created_at', 'full_name')
    patient_qs = Patient.objects.select_related('doctor').order_by('created_at', 'full_name')
    diary_qs = DiaryEntry.objects.select_related('patient', 'doctor').order_by('event_timestamp', 'created_at')
    analysis_qs = AnalysisResult.objects.select_related('diary_entry').order_by('created_at')
    notification_qs = Notification.objects.select_related('doctor', 'patient', 'diary_entry').order_by('created_at')
    ai_chat_qs = AIChatLog.objects.select_related('patient', 'doctor').order_by('created_at')

    state['users'] = {
        'doctors': [serialize_doctor(doctor) for doctor in doctor_qs],
        'patients': [serialize_patient(patient) for patient in patient_qs],
    }
    state['diary_entries'] = [serialize_diary_entry(entry) for entry in diary_qs]
    state['analyses'] = [serialize_analysis(row) for row in analysis_qs]
    state['notifications'] = [serialize_notification(row) for row in notification_qs]
    state['ai_chats'] = [serialize_ai_chat(row) for row in ai_chat_qs]
    state['meta']['updated_at'] = unix_ts()
    return state


def _coalesce_str(current: str, incoming: Any, fallback: str = '') -> str:
    incoming_str = str(incoming or '').strip()
    if incoming_str:
        return incoming_str
    return current or fallback


def _merge_doctor_rows(rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    merged: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        username = str(row.get('username') or '').strip()
        full_name = str(row.get('full_name') or username).strip()
        if not username and not full_name:
            continue
        key = username or full_name.casefold()
        current = merged.get(key, {})
        merged[key] = {
            'username': username or current.get('username', ''),
            'password': _coalesce_str(current.get('password', ''), row.get('password')),
            'full_name': _coalesce_str(current.get('full_name', ''), full_name),
            'clinic_code': _coalesce_str(current.get('clinic_code', ''), row.get('clinic_code'), 'BU-CLINIC'),
            'title': _coalesce_str(current.get('title', ''), row.get('title')),
            'specialty': _coalesce_str(
                current.get('specialty', ''),
                row.get('specialty'),
                'Psikolojik Danışmanlık',
            ),
            'phone': _coalesce_str(current.get('phone', ''), row.get('phone')),
            'created_at': current.get('created_at') or row.get('created_at') or unix_ts(),
        }
    return list(merged.values())


def _merge_patient_rows(rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    merged: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        username = str(row.get('username') or '').strip()
        full_name = str(row.get('full_name') or username).strip()
        if not username and not full_name:
            continue
        key = username or full_name.casefold()
        current = merged.get(key, {})
        approved_current = bool(current.get('approved', False))
        approved_incoming = bool(row.get('approved', False))
        approved = approved_current or approved_incoming
        approved_at = current.get('approved_at') or row.get('approved_at')
        if approved and not approved_at:
            approved_at = row.get('created_at') or current.get('created_at') or unix_ts()
        merged[key] = {
            'username': username or current.get('username', ''),
            'password': _coalesce_str(current.get('password', ''), row.get('password')),
            'full_name': _coalesce_str(current.get('full_name', ''), full_name),
            'doctor_name': _coalesce_str(current.get('doctor_name', ''), row.get('doctor_name')),
            'phone': _coalesce_str(current.get('phone', ''), row.get('phone')),
            'approved': approved,
            'approved_at': approved_at,
            'created_at': current.get('created_at') or row.get('created_at') or unix_ts(),
        }
    return list(merged.values())


def _placeholder_doctor_username(full_name: str) -> str:
    return f"seed.{slugify_username(full_name)}"


def _ensure_user(username: str, *, role: str, password: str = '') -> User:
    """Username için User'ı sağlar; yoksa oluşturur ve gerekirse parolayı hash'ler.

    Boş parola → unusable password (placeholder hesaplar için login kapalı).
    Mevcut User varsa ve `password` non-empty ise parolayı günceller (rotation).
    """
    user, created = User.objects.get_or_create(
        username=username,
        defaults={
            'id': stable_id('user', username),
            'role': role,
            'is_active': True,
        },
    )
    if created and not password:
        user.set_unusable_password()
        user.save(update_fields=['password'])
    elif password:
        user.set_password(password)
        user.save(update_fields=['password'])
    return user


def _get_or_create_doctor_for_name(full_name: str) -> Doctor | None:
    clean_name = str(full_name or '').strip()
    if not clean_name:
        return None
    doctor = Doctor.objects.filter(full_name=clean_name).first()
    if doctor:
        return doctor
    username = _placeholder_doctor_username(clean_name)
    user = _ensure_user(username, role=User.ROLE_DOCTOR)
    doctor, _ = Doctor.objects.get_or_create(
        username=username,
        defaults={
            'id': stable_id('doctor', username),
            'user': user,
            'full_name': clean_name,
            'clinic_code': 'BU-CLINIC',
            'specialty': 'Psikolojik Danışmanlık',
        },
    )
    return doctor


def ensure_doctor_for_name(full_name: str, *, create_placeholder: bool = True) -> Doctor | None:
    clean_name = str(full_name or '').strip()
    if not clean_name:
        return None
    doctor = Doctor.objects.filter(full_name=clean_name).first()
    if doctor or not create_placeholder:
        return doctor
    return _get_or_create_doctor_for_name(clean_name)


@transaction.atomic
def upsert_doctor_rows(rows: Sequence[Dict[str, Any]]) -> Dict[str, int]:
    created = 0
    updated = 0
    for row in _merge_doctor_rows(rows):
        username = row.get('username') or ''
        full_name = row.get('full_name') or username
        if not username or not full_name:
            continue
        # P0.1: parolayı User üzerinde hash'le; Doctor profile'ı User'a bağla.
        user = _ensure_user(
            username,
            role=User.ROLE_DOCTOR,
            password=str(row.get('password') or ''),
        )
        doctor, is_created = Doctor.objects.update_or_create(
            username=username,
            defaults={
                'id': stable_id('doctor', username or full_name),
                'user': user,
                'full_name': full_name,
                'clinic_code': row.get('clinic_code') or 'BU-CLINIC',
                'title': row.get('title') or '',
                'specialty': row.get('specialty') or 'Psikolojik Danışmanlık',
                'phone': row.get('phone') or '',
                'created_at': dt_from_ts(row.get('created_at')),
            },
        )
        created += int(is_created)
        updated += int(not is_created)
        logger.info('Doctor synced: username=%s id=%s created=%s', doctor.username, doctor.id, is_created)
    return {'created': created, 'updated': updated}


@transaction.atomic
def upsert_patient_rows(rows: Sequence[Dict[str, Any]]) -> Dict[str, int]:
    created = 0
    updated = 0
    for row in _merge_patient_rows(rows):
        username = row.get('username') or ''
        full_name = row.get('full_name') or username
        if not username or not full_name:
            continue
        doctor = _get_or_create_doctor_for_name(row.get('doctor_name') or '')
        existing = Patient.objects.filter(username=username).first()
        # OR-merge approval: yeni satır onayı veya mevcut DB onayı yeterli.
        # NOT: Python'da `A or B if C else D` zaten `(A or B) if C else D` parse
        # edilir (conditional-expression `or`'dan daha düşük precedence). Parens
        # davranış için değil, okuyucu için açıkça yazıldı.
        row_approved = bool(row.get('approved', False))
        if existing is not None:
            approved = row_approved or bool(existing.approved)
        else:
            approved = row_approved
        approved_at_value = row.get('approved_at') or (existing.approved_at if existing and existing.approved_at else None)
        if approved and not approved_at_value:
            approved_at_value = row.get('created_at') or unix_ts()
        # P0.1: parolayı User üzerinde hash'le; Patient profile'ı User'a bağla.
        user = _ensure_user(
            username,
            role=User.ROLE_PATIENT,
            password=str(row.get('password') or ''),
        )
        patient, is_created = Patient.objects.update_or_create(
            username=username,
            defaults={
                'id': stable_id('patient', username or full_name),
                'user': user,
                'doctor': doctor,
                'full_name': full_name,
                'phone': row.get('phone') or '',
                'approved': approved,
                'approved_at': dt_from_ts(approved_at_value) if approved_at_value else None,
                'created_at': dt_from_ts(row.get('created_at')),
            },
        )
        created += int(is_created)
        updated += int(not is_created)
        logger.info('Patient synced: username=%s id=%s created=%s', patient.username, patient.id, is_created)
    return {'created': created, 'updated': updated}


@transaction.atomic
def register_doctor_account(
    *,
    username: str,
    password: str,
    full_name: str,
    clinic_code: str,
    phone: str,
    title: str = '',
    specialty: str = 'Psikolojik Danışmanlık',
    created_at: Any | None = None,
) -> Dict[str, Any]:
    row = {
        'username': username,
        'password': password,
        'full_name': full_name,
        'clinic_code': clinic_code,
        'phone': phone,
        'title': title,
        'specialty': specialty,
        'created_at': created_at or unix_ts(),
    }
    upsert_doctor_rows([row])
    doctor = Doctor.objects.get(username=username)
    logger.info('Doctor account registered through storage helper: username=%s', username)
    return serialize_doctor(doctor)


@transaction.atomic
def register_patient_account(
    *,
    username: str,
    password: str,
    full_name: str,
    doctor_name: str,
    phone: str,
    approved: bool = False,
    approved_at: Any | None = None,
    created_at: Any | None = None,
) -> Dict[str, Any]:
    row = {
        'username': username,
        'password': password,
        'full_name': full_name,
        'doctor_name': doctor_name,
        'phone': phone,
        'approved': approved,
        'approved_at': approved_at,
        'created_at': created_at or unix_ts(),
    }
    upsert_patient_rows([row])
    patient = Patient.objects.select_related('doctor').get(username=username)
    logger.info('Patient account registered through storage helper: username=%s approved=%s', username, approved)
    return serialize_patient(patient)


@transaction.atomic
def record_user_consent(
    *,
    user_role: str,
    user_key: str,
    user_full_name: str = '',
    source: str,
    ip_address: str = '',
    user_agent: str = '',
    consent_version: str = 'v1',
) -> List[ConsentRecord]:
    """KVKK + Açık Rıza onaylarını birlikte denetim izine yazar (NFR-2, NFR-7).

    İki ayrı `ConsentRecord` satırı oluşur: KIND_KVKK ve KIND_OPEN_CONSENT.
    İdempotent değildir — her çağrı yeni satırlar üretir (audit trail).
    Form ekranındaki iki onay kutusu da denetim için ayrı kayıt edilir.
    """
    role = (user_role or '').strip().lower()
    if role not in {'doctor', 'patient', 'admin'}:
        logger.warning('record_user_consent: unsupported user_role=%s', user_role)
        return []
    key = (user_key or '').strip()
    if not key:
        logger.warning('record_user_consent: empty user_key for role=%s', role)
        return []

    now = timezone.now()
    ip_value = (ip_address or '').strip() or None
    ua_value = (user_agent or '')[:1024]
    out: List[ConsentRecord] = []
    for kind in (ConsentRecord.KIND_KVKK, ConsentRecord.KIND_OPEN_CONSENT):
        seed = f"{role}|{key}|{kind}|{int(now.timestamp() * 1000)}|{consent_version}"
        row = ConsentRecord.objects.create(
            id=stable_id('consent', seed),
            user_role=role,
            user_key=key,
            user_full_name=(user_full_name or '').strip(),
            kind=kind,
            consent_version=consent_version,
            given_at=now,
            ip_address=ip_value,
            user_agent=ua_value,
            source=source,
        )
        out.append(row)
    logger.info(
        'Consent recorded: role=%s key=%s source=%s version=%s',
        role,
        key,
        source,
        consent_version,
    )
    return out


def revoke_user_consent(
    *,
    user_key: str,
    user_role: str | None = None,
    kind: str | None = None,
) -> Dict[str, int]:
    """KVKK madde 11/g — açık rızanın geri alınması (revocation) çekirdeği.

    Etkin (revoked_at IS NULL) `ConsentRecord` satırlarını bulup
    `revoked_at = timezone.now()` ile damgalar. Audit izi için satır asla
    SİLİNMEZ; yalnız `revoked_at` set edilir. Zaten geri alınmış satırlar
    baştan filtre dışında olduğu için idempotenttir — ikinci çağrı revoked=0
    döner.

    Hem CLI komutu (`revoke_consent`) hem self-service API
    (`ConsentRevokeAPIView`) bu tek fonksiyonu çağırır (DRY geri-alma yolu).

    Args:
        user_key: Onayı geri alınacak kullanıcının user_key (== username).
        user_role: Verilirse yalnız bu role ait satırları filtreler.
        kind: Verilirse yalnız bu onay türünü (KVKK / OPEN_CONSENT) geri alır.

    Returns:
        {'revoked': <geri alınan satır sayısı>}.
    """
    active = ConsentRecord.objects.filter(user_key=user_key, revoked_at__isnull=True)
    if user_role:
        active = active.filter(user_role=user_role)
    if kind:
        active = active.filter(kind=kind)

    now = timezone.now()
    revoked = 0
    with transaction.atomic():
        for row in active.select_for_update().iterator(chunk_size=100):
            row.revoked_at = now
            row.save(update_fields=['revoked_at', 'updated_at'])
            revoked += 1

    logger.info(
        'Consent revoked: key=%s role=%s kind=%s revoked=%d',
        user_key,
        user_role or 'ALL',
        kind or 'ALL',
        revoked,
    )
    return {'revoked': revoked}


@transaction.atomic
def approve_patient_account(
    *,
    username: str,
    doctor_name: str = '',
    doctor_username: str = '',
    approved_at: Any | None = None,
) -> bool:
    patient_qs = Patient.objects.select_related('doctor').filter(username=username)
    if doctor_username:
        patient_qs = patient_qs.filter(doctor__username=doctor_username)
    elif doctor_name:
        patient_qs = patient_qs.filter(doctor__full_name=doctor_name)
    patient = patient_qs.first()
    if patient is None:
        logger.warning(
            'Patient approval skipped; patient not found. username=%s doctor=%s doctor_username=%s',
            username,
            doctor_name,
            doctor_username,
        )
        return False

    updates: list[str] = []
    if not patient.approved:
        patient.approved = True
        updates.append('approved')
    if patient.approved_at is None:
        patient.approved_at = dt_from_ts(approved_at) if approved_at else timezone.now()
        updates.append('approved_at')
    if updates:
        updates.append('updated_at')
        patient.save(update_fields=updates)
        logger.info('Patient approved through storage helper: username=%s doctor=%s', username, doctor_name)
    return True


def _ensure_patient(
    *,
    patient_key: str,
    patient_name: str,
    doctor_name: str,
) -> Patient:
    patient = None
    if patient_key:
        patient = Patient.objects.select_related('doctor').filter(username=patient_key).first()
    if patient is None and patient_name:
        qs = Patient.objects.select_related('doctor').filter(full_name=patient_name)
        if doctor_name:
            qs = qs.filter(doctor__full_name=doctor_name)
        patient = qs.first()
    if patient is not None:
        return patient

    doctor = _get_or_create_doctor_for_name(doctor_name)
    username = patient_key or f"seed.{slugify_username(patient_name)}"
    if Patient.objects.filter(username=username).exists():
        username = f"{username}.{stable_id('patientuser', patient_name)[:6]}"
    # P0.1: placeholder patient için unusable parolayla User aç (login kapalı).
    user = _ensure_user(username, role=User.ROLE_PATIENT)
    patient = Patient.objects.create(
        id=stable_id('patient', patient_key or patient_name or username),
        user=user,
        doctor=doctor,
        username=username,
        full_name=patient_name or username,
        phone='',
        approved=True,
        approved_at=dt_from_ts(),
    )
    logger.info('Created placeholder patient for diary import: username=%s', patient.username)
    return patient


def ensure_patient_for_runtime(*, patient_key: str, patient_name: str, doctor_name: str) -> Patient:
    return _ensure_patient(
        patient_key=patient_key,
        patient_name=patient_name,
        doctor_name=doctor_name,
    )


def _notification_shape_for_analysis(
    *,
    entry: DiaryEntry,
    analysis: Dict[str, Any],
) -> Dict[str, str]:
    # P0-5: eşikler artık settings.RISK_ALERT_THRESHOLDS'ten geliyor. Hem
    # sembolik etiket (HIGH/MEDIUM) hem sayısal risk_score eşiği — birinin
    # tetiklemesi yeterli. AI ekibi yeni risk modelinde de aynı 0–1 uzayını
    # kullandığı için sözleşme sabit.
    thresholds = getattr(settings, 'RISK_ALERT_THRESHOLDS', {'HIGH': 0.8, 'MEDIUM': 0.55})
    risk_level = str(analysis.get('risk_level') or '').upper()
    try:
        risk_score = float(analysis.get('risk_score') or 0)
    except (TypeError, ValueError):
        risk_score = 0.0

    notif_type = Notification.TYPE_SYSTEM_INFO
    notif_title = 'Yeni günlük kayıt işlendi'
    if risk_level == 'HIGH' or risk_score >= float(thresholds.get('HIGH', 0.8)):
        notif_type = Notification.TYPE_RISK_ALERT
        notif_title = 'Yüksek risk sinyali'
    elif risk_level == 'MEDIUM' or risk_score >= float(thresholds.get('MEDIUM', 0.55)):
        notif_type = Notification.TYPE_RISK_ALERT
        notif_title = 'Orta risk sinyali'
    return {
        'type': notif_type,
        'title': notif_title,
        'text': f"{entry.patient_name} • Risk {analysis['risk_level']} • Skor {analysis['risk_score']}",
    }


def _intensity_from_analysis(analysis: Dict[str, Any]) -> str:
    # Backend sözleşmesi intensity ister; mevcut risk çıktısından deterministik türetiyoruz.
    # Sembolik risk_level otoriter: varsa intensity onunla birebir hizalanır; böylece
    # HIGH/MED/LOW asla çelişmez (örn. keyword MEDIUM bandı 0.82'ye çıkar — düz bir
    # 0.7 eşiği onu yanlışlıkla HIGH'a iterdi). risk_score 0–1 uzayında (bkz.
    # docs/risk_analyzer_contract.md §4.1); sayısal eşik yalnız bilinen bir etiket
    # gelmediğinde devreye giren yedek yoldur.
    risk_level = str(analysis.get('risk_level') or '').upper()
    if risk_level == AnalysisResult.RISK_HIGH:
        return AnalysisResult.INTENSITY_HIGH
    if risk_level == AnalysisResult.RISK_MEDIUM:
        return AnalysisResult.INTENSITY_MEDIUM
    if risk_level == AnalysisResult.RISK_LOW:
        return AnalysisResult.INTENSITY_LOW
    score = float(analysis.get('risk_score') or 0)
    if score >= 0.7:
        return AnalysisResult.INTENSITY_HIGH
    if score >= 0.4:
        return AnalysisResult.INTENSITY_MEDIUM
    return AnalysisResult.INTENSITY_LOW


def _transition_entry_status(entry: DiaryEntry, status: str) -> None:
    # Retry/idempotency senaryolarında hatalı geçiş sistemi durdurmasın; log yeterli.
    try:
        entry.transition_status(status)
    except ValueError:
        logger.warning(
            'Diary status transition skipped: diary_id=%s current=%s target=%s',
            entry.id,
            entry.status,
            status,
        )


def run_analysis_for_entry(
    entry: DiaryEntry,
    *,
    source: str = 'backend_core',
) -> Dict[str, Any]:
    """STT (opsiyonel) + risk analizi + bildirim persist hattı.

    Idempotency:
      - AnalysisResult: (diary_entry, analysis_kind) UNIQUE → update_or_create
      - Notification: (diary_id, type, channel) seed'inden türeyen stable_id →
        retry'da kanal başına bir satır kalır, çoğalmaz.
    """
    started_at = time.monotonic()
    stt_status = 'skipped'
    stt_provider = ''
    stt_model_id = ''
    stt_latency_ms = 0
    stt_duration_s = 0.0
    if entry.status == DiaryEntry.STATUS_PENDING:
        _transition_entry_status(entry, DiaryEntry.STATUS_PROCESSING)

    try:
        # P0-2 — FR-4: transcript boş ama audio var ise STT backend'ini çağır.
        # Lazy import: testler/seed STT modülünü gerçekten gerekene kadar
        # yüklemez; whisper paketi yokken bile pipeline çalışır.
        if not entry.transcript_text and entry.audio_uri:
            from clinicui.services.stt import get_stt_backend, stt_status_from_result
            stt_result = get_stt_backend().transcribe(entry.audio_uri)
            stt_status = stt_status_from_result(stt_result)
            stt_provider = stt_result.provider
            stt_model_id = stt_result.model_id
            stt_latency_ms = stt_result.latency_ms
            stt_duration_s = stt_result.duration_s
            # STT denendi → sonucu (boş olsa bile) yaz. "Hiç denenmedi" ile
            # "denendi ama boş döndü/hata oldu" arasındaki farkı updated_at +
            # log seviyesi ve dönüş metadata'sı koruyor. provider/stt_status
            # stt_result üzerinden (faster-whisper / mock / fallback) gözlenebilir.
            # update_fields: auto_now olan updated_at'ı da explicit yazıyoruz.
            entry.transcript_text = stt_result.text
            entry.save(update_fields=['transcript_text', 'updated_at'])
            if stt_result.text:
                logger.info(
                    'STT done: diary_id=%s provider=%s status=%s latency_ms=%s text_len=%s',
                    entry.id,
                    stt_result.provider,
                    stt_status,
                    stt_result.latency_ms,
                    len(stt_result.text),
                )
            else:
                # PII: transkript içeriği loglanmaz; yalnız teşhis metadata'sı.
                # provider sonekinden (+error_fallback / +mock_fallback) hata tipi
                # ayrıştırılabilir; stacktrace zaten whisper.py'de log.exception ile yazıldı.
                logger.warning(
                    'STT produced empty transcript: diary_id=%s audio_uri=%s provider=%s status=%s latency_ms=%s',
                    entry.id,
                    entry.audio_uri,
                    stt_result.provider,
                    stt_status,
                    stt_result.latency_ms,
                )

        # AI/NLP çıktısı değişse bile DB persist noktası burada sabit kalır.
        # Hangi backend ürettiği AnalysisResult.source'a yazılır
        # (analyzer.provider; "keyword" | "ai:<slug>"). Sözleşme:
        # `docs/risk_analyzer_contract.md`.
        analyzer = get_risk_analyzer()
        analysis_payload = analyzer.assess(
            entry.transcript_text,
            stress=entry.stress,
            sleep=entry.sleep,
            ai_label=entry.ai_sentiment_label,
            ai_crisis_hint=entry.ai_crisis_hint,
        )
        analysis_row, analysis_is_created = AnalysisResult.objects.update_or_create(
            diary_entry=entry,
            analysis_kind='risk_v1',
            defaults={
                'id': stable_id('analysis', entry.id),
                'emotion_label': analysis_payload['emotion_label'],
                'intensity': _intensity_from_analysis(analysis_payload),
                'risk_level': analysis_payload['risk_level'],
                'risk_score': analysis_payload['risk_score'],
                'key_phrases_payload': analysis_payload['key_phrases_payload'],
                # provider payload'da yoksa (eski test fixture'ları) caller'ın
                # verdiği source'a düşülür.
                'source': analysis_payload.get('provider') or source,
            },
        )

        notif_shape = _notification_shape_for_analysis(entry=entry, analysis=analysis_payload)

        # P0-5 — FR-8: kanal başına bir Notification satırı. Etkin kanallar
        # settings.NOTIFICATION_CHANNELS'tan; SYSTEM_INFO (düşük risk) yalnız
        # in-app feed'i besler — e-posta/push gürültü olmasın diye.
        if notif_shape['type'] == Notification.TYPE_RISK_ALERT:
            dispatchers = get_notification_dispatchers()
        else:
            dispatchers = [d for d in get_notification_dispatchers() if d.channel == 'IN_APP']
            if not dispatchers:
                # Yapılandırmada IN_APP devre dışı bırakılsa bile sistem bilgisi
                # için en az bir kanal şart; varsayılan in-app dispatcher'ı zorla.
                from clinicui.services.notify.in_app import InAppDispatcher
                dispatchers = [InAppDispatcher()]

        notifications: List[Notification] = []
        notification_created_count = 0
        for dispatcher in dispatchers:
            dispatch_result = dispatcher.dispatch(
                doctor=entry.doctor,
                patient=entry.patient,
                diary=entry,
                analysis_payload=analysis_payload,
            )
            sent_at = dt_from_ts(dispatch_result.sent_at_ts) if dispatch_result.sent_at_ts else None
            # id stable_id'si (diary, type, channel) bileşeninden türetilir →
            # retry/duplicate çağrılarda update_or_create satırı tek tutar.
            notification, notif_created = Notification.objects.update_or_create(
                id=stable_id('notif', f"{entry.id}|{notif_shape['type']}|{dispatch_result.channel}"),
                defaults={
                    'doctor': entry.doctor,
                    'patient': entry.patient,
                    'diary_entry': entry,
                    'doctor_name': entry.doctor_name,
                    'patient_name': entry.patient_name,
                    'type': notif_shape['type'],
                    'channel': dispatch_result.channel,
                    'status': dispatch_result.status,
                    'title': notif_shape['title'],
                    'text': notif_shape['text'],
                    'sent_at': sent_at,
                },
            )
            notifications.append(notification)
            notification_created_count += int(notif_created)

        if entry.status == DiaryEntry.STATUS_PROCESSING:
            _transition_entry_status(entry, DiaryEntry.STATUS_COMPLETED)

        latency_ms = int((time.monotonic() - started_at) * 1000)
        logger.info(
            'Diary analysis persisted: diary_id=%s analysis_id=%s created=%s notifications=%s latency_ms=%s',
            entry.id,
            analysis_row.id,
            analysis_is_created,
            notification_created_count,
            latency_ms,
        )
        # Geriye dönük uyumluluk için `notification` alanı (ilk kanal — IN_APP'a
        # öncelik vererek) ek olarak doldurulur; yeni `notifications` listesi
        # kanal-başı tüm satırları taşır.
        primary_notification = next(
            (n for n in notifications if n.channel == Notification.CHANNEL_IN_APP),
            notifications[0] if notifications else None,
        )
        return {
            'analysis': analysis_row,
            'notification': primary_notification,
            'notifications': notifications,
            'analysis_created': analysis_is_created,
            'notification_created': notification_created_count,
            'latency_ms': latency_ms,
            'stt_status': stt_status,
            'stt_provider': stt_provider,
            'stt_model_id': stt_model_id,
            'stt_latency_ms': stt_latency_ms,
            'stt_duration_s': stt_duration_s,
        }
    except Exception:
        if entry.status in {DiaryEntry.STATUS_PENDING, DiaryEntry.STATUS_PROCESSING}:
            _transition_entry_status(entry, DiaryEntry.STATUS_ERROR)
        logger.exception('Diary analysis failed: diary_id=%s', entry.id)
        raise


@transaction.atomic
def import_daily_record_payloads(
    payloads: Sequence[Dict[str, Any]],
    *,
    run_analysis: bool = True,
) -> Dict[str, Any]:
    """DiaryEntry persist + (opsiyonel) analiz.

    `run_analysis=True` (default): seed / management komutu için senkron
    analiz — Celery worker olmadan da AnalysisResult/Notification üretilir.

    `run_analysis=False`: live request akışı için kullanılır; bu durumda
    sadece DiaryEntry yazılır, analiz `enqueue_diary_analysis` aracılığıyla
    Celery worker'a devredilir (NFR-3, M-4). Bu mod request thread'inde
    STT+NLP'nin koşmasını engeller.

    Dönüş: id sayaçları + persist edilen diary_id listesi (kuyrukla bağlamak için).
    """
    created = 0
    updated = 0
    analysis_created = 0
    notification_created = 0
    diary_ids: List[str] = []

    for payload in payloads:
        patient_key = str(payload.get('patient_key') or '').strip()
        patient_name = str(payload.get('patient_name') or patient_key or 'Danışan').strip()
        doctor_name = str(payload.get('doctor_name') or '').strip()
        timestamp = unix_ts(payload.get('timestamp'))
        transcript_text = str(payload.get('record_text') or '').strip()

        patient = _ensure_patient(
            patient_key=patient_key,
            patient_name=patient_name,
            doctor_name=doctor_name,
        )
        doctor = patient.doctor or _get_or_create_doctor_for_name(doctor_name)
        entry_id = stable_id('diary', f"{patient_key}|{timestamp}|{transcript_text}")
        entry, is_created = DiaryEntry.objects.update_or_create(
            id=entry_id,
            defaults={
                'patient': patient,
                'doctor': doctor,
                'patient_key': patient_key or patient.username,
                'patient_name': patient_name or patient.full_name,
                'doctor_name': doctor_name or (doctor.full_name if doctor else ''),
                'transcript_text': transcript_text,
                'audio_uri': str(payload.get('audio_uri') or ''),
                'status': str(payload.get('status') or DiaryEntry.STATUS_PENDING),
                'review_status': str(payload.get('review_status') or 'UNREVIEWED'),
                'stress': int(payload.get('stress') or 0),
                'risk': str(payload.get('risk') or ''),
                'badge': str(payload.get('badge') or ''),
                'mood': str(payload.get('mood') or ''),
                'mood_score': float(payload.get('mood_score') or 0),
                'sleep': str(payload.get('sleep') or ''),
                'ai_sentiment_label': str(payload.get('ai_sentiment_label') or ''),
                'ai_sentiment_confidence': float(payload.get('ai_sentiment_confidence') or 0),
                'ai_provider': str(payload.get('ai_provider') or ''),
                'ai_model_id': str(payload.get('ai_model_id') or ''),
                'ai_reply': str(payload.get('ai_reply') or ''),
                'ai_crisis_hint': bool(payload.get('ai_crisis_hint', False)),
                'ai_disclaimer': str(payload.get('ai_disclaimer') or ''),
                'event_timestamp': timestamp,
                'created_at': dt_from_ts(timestamp),
            },
        )
        created += int(is_created)
        updated += int(not is_created)
        diary_ids.append(entry.id)

        if run_analysis:
            # Senkron yol: seed/management komutu içinde Celery yok.
            analysis_result = run_analysis_for_entry(entry, source='backend_core')
            analysis_row = analysis_result['analysis']
            analysis_created += int(analysis_result['analysis_created'])
            notification_created += int(analysis_result['notification_created'])
            logger.info(
                'Diary imported: diary_id=%s created=%s analysis_id=%s',
                entry.id, is_created, analysis_row.id,
            )
        else:
            # Live request akışı: analiz kuyruğa devrediliyor; caller burada
            # enqueue_diary_analysis çağıracak (bridge.process_daily_record_backend).
            logger.info(
                'Diary imported (analysis deferred to queue): diary_id=%s created=%s',
                entry.id, is_created,
            )

    return {
        'created': created,
        'updated': updated,
        'analyses_created': analysis_created,
        'notifications_created': notification_created,
        'diary_ids': diary_ids,
    }


def list_doctor_rows() -> List[Dict[str, Any]]:
    # P0.1: parola alanı sızdırılmaz; auth bilgisi yalnız User üzerindedir.
    return [
        {
            'username': doctor.username,
            'full_name': doctor.full_name,
            'clinic_code': doctor.clinic_code,
            'phone': doctor.phone,
            'title': doctor.title,
            'specialty': doctor.specialty,
            'theme_preference': getattr(doctor, 'theme_preference', 'main') or 'main',
            'created_at': unix_ts(doctor.created_at),
            'created_at_iso': dt_iso(doctor.created_at),
        }
        for doctor in Doctor.objects.order_by('created_at', 'full_name')
    ]


def list_patient_rows() -> List[Dict[str, Any]]:
    return [
        {
            'username': patient.username,
            'full_name': patient.full_name,
            'doctor_name': patient.doctor.full_name if patient.doctor_id else '',
            'phone': patient.phone,
            'approved': bool(patient.approved),
            'approved_at': unix_ts(patient.approved_at) if patient.approved_at else None,
            'approved_at_iso': dt_iso(patient.approved_at),
            'theme_preference': getattr(patient, 'theme_preference', 'main') or 'main',
            'created_at': unix_ts(patient.created_at),
            'created_at_iso': dt_iso(patient.created_at),
        }
        for patient in Patient.objects.select_related('doctor').order_by('created_at', 'full_name')
    ]


def authenticate_user(username: str, password: str, *, role: str) -> User | None:
    """Username + parola + role triple'ı doğrular; başarısızsa None döner.

    Plaintext parola karşılaştırması yapmaz; `user.check_password()` Argon2
    (veya kayıtlı hasher) ile doğrular ve gerekirse yeniden hashler.
    Inactive kullanıcılar reddedilir. Role uyuşmazlığında None döner — bu
    sayede `/login/?role=doctor` hatta `/login/?role=patient` ayrımı korunur.
    """
    username_normalized = str(username or '').strip()
    if not username_normalized or not password:
        return None
    user = User.objects.filter(username__iexact=username_normalized).first()
    if user is None or not user.is_active:
        return None
    if user.role != role:
        return None
    if not user.check_password(password):
        return None
    return user


def find_user_row(role: str, username: str) -> Dict[str, Any] | None:
    """Profil bilgisini döner (parola yok). Auth için `authenticate_user`'ı kullan."""
    username_normalized = str(username or '').strip()
    if not username_normalized:
        return None
    if role == 'doctor':
        doctor = Doctor.objects.filter(username__iexact=username_normalized).first()
        if not doctor:
            return None
        return {
            'username': doctor.username,
            'full_name': doctor.full_name,
            'clinic_code': doctor.clinic_code,
            'phone': doctor.phone,
            'theme_preference': getattr(doctor, 'theme_preference', 'main') or 'main',
        }
    patient = Patient.objects.select_related('doctor').filter(username__iexact=username_normalized).first()
    if not patient:
        return None
    return {
        'username': patient.username,
        'full_name': patient.full_name,
        'doctor_name': patient.doctor.full_name if patient.doctor_id else '',
        'doctor_username': patient.doctor.username if patient.doctor_id else '',
        'phone': patient.phone,
        'theme_preference': getattr(patient, 'theme_preference', 'main') or 'main',
        'approved': bool(patient.approved),
        'created_at': unix_ts(patient.created_at),
    }


def serialize_daily_record_payload(entry: DiaryEntry, analysis: AnalysisResult | None = None) -> Dict[str, Any]:
    analysis = analysis or _latest_analysis(entry)
    audio_url = diary_audio_access_url(entry)
    payload = {
        'patient_name': entry.patient_name or entry.patient.full_name,
        'patient_key': entry.patient_key or entry.patient.username,
        'doctor_name': entry.doctor_name or (entry.doctor.full_name if entry.doctor_id else ''),
        'stress': entry.stress,
        'risk': entry.risk,
        'badge': entry.badge,
        'mood': entry.mood,
        'mood_score': entry.mood_score,
        'sleep': entry.sleep,
        'record_text': entry.transcript_text,
        'audio_uri': audio_url,
        'audio_url': audio_url,
        'status': entry.status,
        'timestamp': entry.event_timestamp or unix_ts(entry.created_at),
        'ai_sentiment_label': entry.ai_sentiment_label,
        'ai_sentiment_confidence': entry.ai_sentiment_confidence,
        'ai_provider': entry.ai_provider,
        'ai_model_id': entry.ai_model_id,
        'ai_reply': entry.ai_reply,
        'ai_crisis_hint': bool(entry.ai_crisis_hint),
        'ai_disclaimer': entry.ai_disclaimer,
    }
    if analysis:
        payload.update(
            {
                'backend_risk_level': analysis.risk_level,
                'backend_risk_score': analysis.risk_score,
                'backend_emotion_label': analysis.emotion_label,
                'backend_intensity': analysis.intensity,
                'backend_key_phrases_payload': analysis.key_phrases_payload or {},
            }
        )
    return payload


def load_daily_records_snapshot(limit_per_patient: int = 7) -> Dict[str, Any]:
    entries = (
        DiaryEntry.objects.select_related('patient', 'doctor')
        .prefetch_related(_analysis_prefetch())
        .order_by('-event_timestamp', '-created_at')
    )
    latest: Dict[str, Dict[str, Any]] = {}
    weekly: Dict[str, List[Dict[str, Any]]] = {}
    for entry in entries:
        patient_key = entry.patient_key or entry.patient.username
        if not patient_key:
            continue
        payload = serialize_daily_record_payload(entry)
        latest.setdefault(patient_key, payload)
        bucket = weekly.setdefault(patient_key, [])
        if len(bucket) < limit_per_patient:
            bucket.append(payload)

    output: Dict[str, Any] = {'weekly': {}}
    for patient_key, payload in latest.items():
        output[patient_key] = payload
    for patient_key, payloads in weekly.items():
        output['weekly'][patient_key] = list(reversed(payloads))
    return output


def ensure_seeded_from_sources(
    *,
    hekim_file: str | None = None,
    danisan_file: str | None = None,
    daily_records_file: str | None = None,
) -> Dict[str, Any]:
    global _seed_summary_cache

    if _seed_summary_cache is not None:
        return _seed_summary_cache

    from backend_data.demo_sources import seed_demo_sources

    with _seed_lock:
        if _seed_summary_cache is not None:
            return _seed_summary_cache
        _seed_summary_cache = seed_demo_sources(
            hekim_file=hekim_file,
            danisan_file=danisan_file,
            daily_records_file=daily_records_file,
            only_if_empty=True,
        )
        return _seed_summary_cache


def repo_path(path_like: str | Path | None) -> str:
    if path_like is None:
        return ''
    return str(Path(path_like))
