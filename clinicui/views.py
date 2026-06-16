
from __future__ import annotations
import hmac
import json
import logging
import mimetypes
import os
import random
import re
import time
from functools import wraps
from pathlib import Path
from typing import Any, Dict, List, Optional

from django.conf import settings
from django.core.files.storage import default_storage
from django.http import FileResponse, Http404, HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.text import get_valid_filename
from django.views.decorators.http import require_http_methods
from django_ratelimit.decorators import ratelimit

from clinicui.services.mental_health import process_user_message
from clinicui.services.notify.sms import send_sms
from clinicui.services.notify.whatsapp import send_whatsapp
from backend_data.models import DiaryEntry, Notification, Patient, Doctor
from clinicui.backend_core import (
    process_daily_record_backend,
    list_doctor_notifications,
    list_patient_notifications,
    list_patient_history,
    list_doctor_patients_backend,
    record_ai_chat,
)
from clinicui.backend_core.storage import (
    approve_patient_account,
    authenticate_user,
    find_user_row,
    list_doctor_rows,
    list_patient_rows,
    load_daily_records_snapshot,
    record_user_consent,
    register_doctor_account,
    register_patient_account,
    upsert_doctor_rows,
    upsert_patient_rows,
)

PREFS_FILE = os.path.join(settings.BASE_DIR, "theme_prefs.json")
# UI-only preference store. Domain source-of-truth remains the database.

HEKIM_FILE = os.path.join(settings.BASE_DIR, "Hekim.txt")
DANISAN_FILE = os.path.join(settings.BASE_DIR, "Danisan.txt")
DAILY_RECORDS_FILE = os.path.join(settings.BASE_DIR, "daily_records.json")

DEFAULT_DEMO_PHONE = "+905321112742"  # UI fallback phone used only when a record has no phone.

# P0: brute-force lockout limits for session-based login_view.
# DRF throttle yalnız jwt_token scope'unu koruyor; session login bunun dışında.
# 5 başarısız deneme → 60s session-scoped kilit. Cookie temizleyen saldırgan
# sıfırlar (kabul edilen sınırlama; gerçek prod IP-bazlı koruma ister).
LOGIN_MAX_FAILURES = 5
LOGIN_LOCKOUT_SECONDS = 60

logger = logging.getLogger('clinicui.views')


def _client_ip(request: HttpRequest) -> str:
    """X-Forwarded-For başlığında ilk IP'yi, yoksa REMOTE_ADDR'ı döner."""
    xff = (request.META.get('HTTP_X_FORWARDED_FOR') or '').strip()
    if xff:
        return xff.split(',')[0].strip()
    return (request.META.get('REMOTE_ADDR') or '').strip()


def _ratelimited_response() -> JsonResponse:
    """IP rate-limit aşıldığında dönen standart 429 (Retry-After ile)."""
    resp = JsonResponse(
        {
            'ok': False,
            'error': 'Çok fazla istek gönderildi. Lütfen kısa bir süre sonra tekrar deneyin.',
        },
        status=429,
    )
    resp['Retry-After'] = '60'
    return resp


def ip_ratelimit(rate_key: str):
    """IP-bazlı rate-limit dekoratörü; aşılırsa JSON 429 döner.

    `block=False` ile çalışır: django-ratelimit yalnız `request.limited` bayrağını
    set eder, biz de 429 yanıtını kendimiz üretiriz (middleware/exception'a bağlı
    değil). Hız değeri çağrı anında `settings.RATELIMIT_RATES[rate_key]`'ten
    okunur → env ile ayarlanabilir, testte override edilebilir. `key='ip'`
    REMOTE_ADDR kullanır (uygulama katmanında spoof edilemez); ters proxy
    arkasında gerçek IP için proxy'nin REMOTE_ADDR'ı doğru set etmesi gerekir.
    `RATELIMIT_ENABLE=False` iken django-ratelimit no-op'tur.
    """
    def _rate(group, request) -> str:
        rates = getattr(settings, 'RATELIMIT_RATES', {})
        return rates.get(rate_key, '10/m')

    def decorator(view_func):
        @wraps(view_func)
        def _inner(request, *args, **kwargs):
            if getattr(request, 'limited', False):
                logger.warning(
                    'rate-limit hit: view=%s ip=%s bucket=%s',
                    view_func.__name__, _client_ip(request), rate_key,
                )
                return _ratelimited_response()
            return view_func(request, *args, **kwargs)

        return ratelimit(key='ip', rate=_rate, method='POST', block=False)(_inner)

    return decorator


def _client_user_agent(request: HttpRequest) -> str:
    return (request.META.get('HTTP_USER_AGENT') or '')[:1024]


def _is_multipart(request: HttpRequest) -> bool:
    return (request.content_type or '').split(';', 1)[0].lower() == 'multipart/form-data'


def _json_body(request) -> dict:
    try:
        return json.loads(request.body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):   # JSONDecodeError ⊂ ValueError
        return {}


def _daily_record_body(request: HttpRequest) -> Dict[str, Any]:
    # Aynı endpoint iki istemci tipini taşır: eski JSON akışı ve yeni audio multipart akışı.
    if _is_multipart(request):
        return request.POST.dict()
    return _json_body(request)


def _validate_audio_upload(upload) -> None:
    if upload is None:
        return
    if upload.size == 0:
        raise ValueError('audio_empty')
    max_bytes = int(getattr(settings, 'DAILY_AUDIO_MAX_BYTES', 20 * 1024 * 1024))
    if upload.size and upload.size > max_bytes:
        raise ValueError('audio_too_large')

    allowed_ext = getattr(settings, 'DAILY_AUDIO_ALLOWED_EXTENSIONS', {'.webm', '.ogg', '.wav', '.mp3', '.m4a'})
    suffix = Path(upload.name or '').suffix.lower()
    if suffix and suffix not in allowed_ext:
        raise ValueError('audio_type_not_allowed')

    allowed_content_types = getattr(settings, 'DAILY_AUDIO_ALLOWED_CONTENT_TYPES', set())
    content_type = (getattr(upload, 'content_type', '') or '').lower()
    if content_type and allowed_content_types and content_type not in allowed_content_types:
        raise ValueError('audio_type_not_allowed')

    # Neither a recognised extension nor a content-type → unidentifiable; reject.
    # Real uploads send "daily-record.webm" + audio/webm (templates/patient/record.html),
    # so legitimate audio is unaffected.
    if not suffix and not content_type:
        raise ValueError('audio_type_not_allowed')


def _store_audio_upload(upload, *, patient_key: str, timestamp: int) -> str:
    if upload is None:
        return ''
    _validate_audio_upload(upload)
    safe_patient = get_valid_filename(patient_key or 'anonymous')
    safe_name = get_valid_filename(Path(upload.name or 'recording.webm').name)
    # Storage katmanı ileride S3'e taşınsa bile endpoint sözleşmesi değişmez.
    storage_path = f"diary_audio/{safe_patient}/{timestamp}_{safe_name}"
    # DB'de public URL değil storage path saklanır; erişim ayrı endpoint ile denetlenir.
    return default_storage.save(storage_path, upload)


def _audio_storage_path(audio_uri: str) -> str:
    """audio_uri'yi default_storage'ın güvenli açabileceği relative bir path'e çevirir.

    P0 sıkılaştırması: yalnızca '..' parçalarını taramak yetmiyordu. Windows
    style backslash, multiple slashes, leading slash bypass'larına karşı:
      1) Tüm separator'lar forward slash'a normalize edilir.
      2) Hem leading / hem leading \\ lstrip edilir.
      3) PurePosixPath ile parça parça kontrol edilir; herhangi bir parça
         '..' veya boş ise reddedilir.
      4) Path FileSystemStorage kullanılıyorsa (MEDIA_ROOT içinde resolve
         edilen) son bir defense-in-depth kontrolü yapılır.
    """
    raw = (audio_uri or '').strip()
    if not raw:
        return ''
    media_url = str(getattr(settings, 'MEDIA_URL', '/media/') or '/media/')
    media_prefix_stripped = False
    if raw.startswith(media_url):
        raw = raw[len(media_url):]
        media_prefix_stripped = True
    elif raw.startswith('/media/'):
        raw = raw[len('/media/'):]
        media_prefix_stripped = True
    if raw.startswith(('http://', 'https://')):
        return ''

    # Bilinen media prefix'i yokken leading / veya \ ile gelen input bozuk demektir
    # (örn. '/etc/passwd'). Bunlar bilinçli attack vector'üdür — reddedilir.
    if not media_prefix_stripped and (raw.startswith('/') or raw.startswith('\\')):
        return ''

    # Path separator normalization — Windows backslash, multiple slashes.
    normalized = raw.replace('\\', '/')
    while '//' in normalized:
        normalized = normalized.replace('//', '/')
    path = normalized.lstrip('/')
    if not path:
        return ''

    # Parça bazlı doğrulama: '..' ve boş parça (// kalıntısı) reddedilir.
    from pathlib import PurePosixPath
    parts = PurePosixPath(path).parts
    if not parts:
        return ''
    for part in parts:
        if part in ('..', '') or part.startswith('/'):
            return ''

    # Defense-in-depth: FileSystemStorage'te MEDIA_ROOT dışına resolve oluyor mu?
    # S3/GCS gibi non-FS storage'ta MEDIA_ROOT anlamlı değil; bu kontrol atlanır.
    media_root_raw = getattr(settings, 'MEDIA_ROOT', '')
    if media_root_raw:
        try:
            media_root = Path(media_root_raw).resolve()
            candidate = (media_root / path).resolve()
            candidate.relative_to(media_root)
        except (ValueError, OSError):
            return ''

    return path


def _resolve_audio_caller(request: HttpRequest) -> Optional[Dict[str, str]]:
    """Session cookie veya JWT Bearer token üzerinden çağıran kimliği çözer.

    Audio endpoint'i iki istemci tipini taşır:
      - Tarayıcı UI (session cookie + CSRF)
      - JWT istemci (Authorization: Bearer …)
    İki yolu da burada tekleştiriyoruz; ileride mobile/native istemci eklenirse
    yine aynı endpoint kullanılabilir.
    """
    # 1) Session yolu — mevcut UI davranışı.
    if request.session.get("auth_ok") is True:
        return {
            "role": str(request.session.get("role") or ""),
            "username": str(request.session.get("user_key") or ""),
            "full_name": str(request.session.get("user_name") or ""),
        }

    # 2) JWT yolu — SimpleJWT'nin standart authenticate() çağrısı.
    auth_header = request.META.get("HTTP_AUTHORIZATION", "")
    if not auth_header.startswith("Bearer "):
        return None
    try:
        from rest_framework_simplejwt.authentication import JWTAuthentication
        jwt_auth = JWTAuthentication()
        result = jwt_auth.authenticate(request)
    except Exception:
        return None
    if not result:
        return None
    user, _validated_token = result
    return {
        "role": str(getattr(user, "role", "") or ""),
        "username": str(user.username or ""),
        # JWT'de full_name yok; FK üzerinden çekmek yerine username eşleşmesine güveniyoruz.
        "full_name": "",
    }


def _can_access_diary_audio(caller: Optional[Dict[str, str]], diary: DiaryEntry) -> bool:
    """Çözülmüş çağıran kimliğiyle diary audio erişim kuralı.

    P0 sıkılaştırması: erişim yalnızca FK üzerinden kanıtlanır. Adı (full_name)
    ile eşleşen fallback'ler kaldırıldı çünkü `Patient.full_name` UNIQUE değil
    (sadece `(doctor, full_name)` çifti); iki farklı doktorun aynı isimli
    danışanları çapraz erişim sağlayabiliyordu. `patient_key` string fallback'i
    de tekil kimlik garantisi vermediği için kaldırıldı.

    Kurallar:
      - admin: her şey.
      - doctor: diary'nin hastası ŞU AN bu doktora bağlı olmalı. `diary.doctor`
        kaydı oluşturulurkenki doktordur ve hasta yeniden atanırsa eskimiştir;
        canonical kontrol `diary.patient.doctor.username` üzerinden.
      - patient: diary'nin hastası caller olmalı (`diary.patient.username`).
    """
    if not caller:
        return False
    role = caller["role"]
    session_key = caller["username"]
    if not session_key:
        return False
    if role == "admin":
        return True
    if role == "doctor":
        if not diary.patient_id:
            return False
        patient_doctor = getattr(diary.patient, 'doctor', None)
        if not patient_doctor:
            return False
        return patient_doctor.username == session_key
    if role == "patient":
        if not diary.patient_id:
            return False
        return diary.patient.username == session_key
    return False


def _initials(name: str) -> str:
    parts = [p for p in (name or '').split() if p]
    if len(parts) >= 2:
        return (parts[0][0] + parts[1][0]).upper()
    if parts:
        return parts[0][:2].upper()
    return 'DN'


def _read_jsonl(path: str) -> List[Dict[str, Any]]:
    resolved = os.path.abspath(path)
    if resolved == os.path.abspath(HEKIM_FILE):
        return list_doctor_rows()
    if resolved == os.path.abspath(DANISAN_FILE):
        return list_patient_rows()

    if not os.path.exists(path):
        return []
    rows: List[Dict[str, Any]] = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except Exception:
                logger.warning("JSONL satırı okunamadı: %s", path)
    return rows


def _write_jsonl(path: str, rows: List[Dict[str, Any]]) -> None:
    resolved = os.path.abspath(path)
    if resolved == os.path.abspath(HEKIM_FILE):
        upsert_doctor_rows(rows)
        return
    if resolved == os.path.abspath(DANISAN_FILE):
        upsert_patient_rows(rows)
        return

    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

def _load_daily_records() -> Dict[str, Any]:
    return load_daily_records_snapshot()


def _save_daily_records(data: Dict[str, Any]) -> None:
    logger.info("Daily record snapshot write ignored; ORM is the source of truth.")


def _slugify_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (name or "").lower())


def _coerce_mood_score(label: str) -> float:
    m = (label or "").strip().lower()
    return {
        "mutlu": 0.75, "normal": 0.15, "gergin": -0.35, "üzgün": -0.55,
        "uzgun": -0.55, "kaygılı": -0.45, "kaygili": -0.45, "yorgun": -0.2,
    }.get(m, 0.0)


def _record_risk(stress_0_10: int) -> tuple[str, str]:
    if stress_0_10 >= 7:
        return "Yüksek", "warn"
    if stress_0_10 >= 4:
        return "Orta", "mid"
    return "Düşük", "ok"


def _upsert_daily_record(patient_key: str, payload: Dict[str, Any]) -> None:
    logger.info("Daily record snapshot refresh requested for %s; handled by backend ORM write.", patient_key)


def _get_latest_daily_record(patient_key: str) -> Dict[str, Any]:
    data = _load_daily_records()
    rec = data.get(patient_key)
    return rec if isinstance(rec, dict) else {}


def _get_weekly_daily_records(patient_key: str) -> List[Dict[str, Any]]:
    data = _load_daily_records()
    weekly = data.get("weekly", {})
    rows = weekly.get(patient_key)
    return rows if isinstance(rows, list) else []


def _patient_key_candidates(name: str, username: str = "") -> List[str]:
    out = []
    if username:
        out.append(username)
    if name:
        out.append(name)
        out.append(_slugify_name(name))
    # uniq preserve order
    seen = set()
    dedup = []
    for x in out:
        if x and x not in seen:
            dedup.append(x); seen.add(x)
    return dedup


def _find_latest_record_for_patient(name: str, username: str = "") -> Dict[str, Any]:
    for key in _patient_key_candidates(name, username):
        rec = _get_latest_daily_record(key)
        if rec:
            return rec
    return {}


def _find_user(role: str, username: str) -> Optional[Dict[str, Any]]:
    return find_user_row(role, username)


def _doctor_names_for_registration() -> List[str]:
    return [
        str(row.get("full_name") or "").strip()
        for row in list_doctor_rows()
        if str(row.get("full_name") or "").strip()
    ]


def _risk_label_from_level(level: str) -> str:
    normalized = str(level or "").upper()
    if normalized == "HIGH":
        return "Yüksek"
    if normalized == "MEDIUM":
        return "Orta"
    if normalized == "LOW":
        return "Düşük"
    return "Stabil"


def _risk_badge_from_level(level: str) -> str:
    normalized = str(level or "").upper()
    if normalized == "HIGH":
        return "warn"
    if normalized == "MEDIUM":
        return "mid"
    return "ok"


def _format_timestamp_label(ts: Any) -> str:
    try:
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(int(ts or 0)))
    except Exception:
        return "—"


def _theme_display_name(theme_id: str) -> str:
    lookup = {
        "main": "Main",
        "white": "Beyaz",
        "black": "Siyah/Yeşil",
        "green": "Yeşil",
        "navy": "Navy",
        "lightgray": "Light Gray",
        "calm": "Sakin",
        "sunset": "Gün Batımı",
        "lavender": "Lavanta",
        "forest": "Orman",
        "rose": "Rose",
        "aqua": "Aqua",
        "zen": "Zen",
        "focus": "Odak",
        "energy": "Enerji",
        "midnight": "Midnight",
    }
    normalized = "black" if theme_id == "dark" else str(theme_id or "").strip().lower()
    if not normalized:
        return "—"
    return lookup.get(normalized, normalized.title())


def _patient_theme_map_from_db(patient_rows: List[Dict[str, Any]]) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for row in patient_rows:
        username = str(row.get("username") or "").strip()
        full_name = str(row.get("full_name") or row.get("name") or username).strip()
        theme = _theme_display_name(str(row.get("theme_preference") or "main"))
        if username:
            out[username] = theme
        if full_name:
            out[full_name] = theme
    return out


def _doctor_patient_seed_row(
    patient_row: Dict[str, Any],
    latest_payload: Dict[str, Any],
    weekly_payloads: List[Dict[str, Any]],
) -> Dict[str, Any]:
    analysis = patient_row.get("latest_analysis") or {}
    latest = latest_payload or {}
    risk_level = str(analysis.get("risk_level") or "").upper()
    key_phrases = analysis.get("key_phrases_payload") or {}
    themes: List[str] = []
    for bucket_name in ("matched_high_keywords", "matched_medium_keywords", "matched_distress_keywords"):
        for item in key_phrases.get(bucket_name) or []:
            label = str(item or "").strip()
            if label and label not in themes:
                themes.append(label)
    if not themes:
        fallback_theme = str(latest.get("mood") or latest.get("sleep") or "—").strip() or "—"
        themes = [fallback_theme]

    mood_score = latest.get("mood_score")
    if not isinstance(mood_score, (int, float)):
        mood_score = _coerce_mood_score(str(latest.get("mood") or ""))

    return {
        "id": patient_row.get("id") or patient_row.get("username") or patient_row.get("full_name") or "patient",
        "username": patient_row.get("username") or "",
        "name": patient_row.get("full_name") or patient_row.get("username") or "Danışan",
        "last": _format_timestamp_label(latest.get("timestamp")),
        "risk": _risk_label_from_level(risk_level) if risk_level else str(latest.get("risk") or "Stabil"),
        "badge": _risk_badge_from_level(risk_level) if risk_level else str(latest.get("badge") or "ok"),
        "mood": float(mood_score or 0),
        "stress": int(latest.get("stress") or 0) * 10,
        "sleep": str(latest.get("sleep") or "—"),
        "themes": themes[:3],
        "note": str(latest.get("record_text") or "Henüz günlük kayıt yok."),
        "self_report": {
            "stress_0_10": int(latest.get("stress") or 0),
            "mood": str(latest.get("mood") or "normal"),
            "sleep": str(latest.get("sleep") or "orta"),
            "note": str(latest.get("record_text") or ""),
        },
        "latestRecord": latest,
        "latestAnalysis": analysis,
        "weeklyStress": [
            int(item.get("stress") or 0)
            for item in weekly_payloads
            if isinstance(item, dict)
        ][-7:],
    }


def _doctor_patient_runtime_context(
    doctor_name: str,
    doctor_username: str,
) -> Dict[str, Any]:
    live_snapshot = _load_daily_records()
    weekly_map = live_snapshot.get("weekly", {})
    patient_rows = list_doctor_patients_backend(doctor_name, doctor_username=doctor_username)
    live_map: Dict[str, Any] = {}
    patient_seed_rows: List[Dict[str, Any]] = []

    for patient in patient_rows:
        patient_key = str(patient.get("username") or "")
        patient_name = str(patient.get("full_name") or patient_key or "Danışan")
        latest_payload = live_snapshot.get(patient_key)
        latest_payload = dict(latest_payload) if isinstance(latest_payload, dict) else {}
        latest_analysis = patient.get("latest_analysis") or {}
        if latest_analysis:
            latest_payload.update(
                {
                    "backend_risk_level": latest_analysis.get("risk_level", ""),
                    "backend_risk_score": latest_analysis.get("risk_score", 0),
                    "backend_emotion_label": latest_analysis.get("emotion_label", ""),
                    "backend_key_phrases_payload": latest_analysis.get("key_phrases_payload", {}),
                }
            )
        weekly_payloads = weekly_map.get(patient_key)
        weekly_payloads = weekly_payloads if isinstance(weekly_payloads, list) else []
        if latest_payload:
            latest_payload["weekly"] = weekly_payloads
            live_map[patient_name] = latest_payload
        patient_seed_rows.append(
            _doctor_patient_seed_row(
                patient_row=patient,
                latest_payload=latest_payload,
                weekly_payloads=weekly_payloads,
            )
        )

    theme_map = _patient_theme_map_from_db(patient_rows)
    return {
        "patient_rows": patient_rows,
        "patient_theme_map": theme_map,
        "live_records": live_map,
        "doctor_patients_seed": patient_seed_rows,
    }


def _select_doctor_patient(
    patient_seed_rows: List[Dict[str, Any]],
    *,
    patient_key: str = "",
    patient_name: str = "",
    patient_id: str = "",
) -> Dict[str, Any]:
    if patient_key:
        selected = next((row for row in patient_seed_rows if (row.get("username") or "") == patient_key), None)
        if selected:
            return selected
    if patient_name:
        selected = next((row for row in patient_seed_rows if (row.get("name") or "") == patient_name), None)
        if selected:
            return selected
    if patient_id:
        selected = next((row for row in patient_seed_rows if str(row.get("id") or "") == patient_id), None)
        if selected:
            return selected
    return patient_seed_rows[0] if patient_seed_rows else {}


def _get_notifications(request: HttpRequest, limit: int = 8) -> List[Dict[str, Any]]:
    """Return unread notification items for header dropdown."""
    role = request.session.get("role")
    user = request.session.get("user_name")
    user_key = str(request.session.get("user_key") or "")
    if not role or not user:
        return []

    if role == "doctor":
        return list_doctor_notifications(user, doctor_username=user_key, limit=limit)

    return list_patient_notifications(user, patient_key=user_key, limit=limit)


def _get_notification_count(request: HttpRequest) -> int:
    role = request.session.get("role")
    user = request.session.get("user_name")
    user_key = str(request.session.get("user_key") or "")
    if not role or not user:
        return 0
    qs = Notification.objects.filter(read_at__isnull=True)
    if role == 'doctor':
        return qs.filter(doctor__username=user_key).count() if user_key else qs.filter(doctor_name=user).count()
    return qs.filter(patient__username=user_key).count() if user_key else qs.filter(patient_name=user).count()

def _load_prefs() -> Dict[str, Any]:
    try:
        with open(PREFS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}

def _save_prefs(prefs: Dict[str, Any]) -> None:
    try:
        with open(PREFS_FILE, "w", encoding="utf-8") as f:
            json.dump(prefs, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

def _mask_phone(phone: str) -> str:
    if not phone:
        return ""
    digits = re.sub(r"\D", "", phone)
    if len(digits) < 7:
        return phone
    return f"+{digits[:2]} ••• ••• {digits[-4:]}"

def _mask_all(value: str) -> str:
    value = (value or '').strip()
    if not value or value == '—':
        return '—'
    return '•' * len(value)


def _mask_phone_for_last2(phone: str) -> str:
    """Mask phone as: +90532***27** (show country code + first 3 digits, show the 2 digits before last2).

    Example for 11+ digits: +90 532 XXX 27 **
    """
    if not phone:
        return ""
    digits = re.sub(r"\D", "", phone)
    if len(digits) < 9:
        return phone
    prefix = digits[:5]  # e.g., 90532
    mid = "***"
    two_before_last2 = digits[-4:-2] if len(digits) >= 4 else ""
    return f"+{prefix}{mid}{two_before_last2}**"

def _only_digits(phone: str) -> str:
    return re.sub(r"\D", "", phone or "")

def _make_otp() -> str:
    return f"{random.randint(0, 999999):06d}"

def _otp_hash(code: str) -> str:
    # simple hash for demo
    import hashlib
    return hashlib.sha256(code.encode("utf-8")).hexdigest()

def _require_role(role: str):
    def decorator(view_func):
        def _wrapped(request: HttpRequest, *args, **kwargs):
            if request.session.get("auth_ok") != True:
                return redirect("/login/")
            if request.session.get("role") != role:
                # redirect to own home
                return redirect("/doctor/patients/" if request.session.get("role") == "doctor" else "/patient/record/")
            return view_func(request, *args, **kwargs)
        return _wrapped
    return decorator

@require_http_methods(["GET"])
def healthz_view(request: HttpRequest) -> JsonResponse:
    """Liveness probe — process yaşıyor mu? (K8s/Docker `livenessProbe`)

    Hiçbir bağımlılığı kontrol etmez — Django request loop'a düşebiliyorsa
    200 döner. DB/Redis hatası bu endpoint'i etkilemez (aksi halde DB
    yeniden başlarken pod restart döngüsü yaşanır).
    """
    return JsonResponse({'status': 'ok'})


@require_http_methods(["GET"])
def readyz_view(request: HttpRequest) -> JsonResponse:
    """Readiness probe — trafik almaya hazır mı? (K8s/Docker `readinessProbe`)

    Kontroller:
      - DB: `SELECT 1` ile bağlantı doğrulanır (her ortamda)
      - Redis cache: `REDIS_CACHE_URL` set edildiyse kontrol edilir; compose bunu
        rate-limit sayaçlarını worker'lar arasında paylaşmak için kullanır.
      - Redis broker: yalnız `ANALYSIS_PIPELINE_MODE=celery` iken kontrol edilir.

    Herhangi bir check fail ederse 503 + detay. Caller (nginx, ALB, K8s)
    pod'u out-of-rotation alır.
    """
    checks: Dict[str, Any] = {}
    healthy = True

    # DB check — her zaman zorunlu
    try:
        from django.db import connection
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
            cursor.fetchone()
        checks['db'] = 'ok'
    except Exception as exc:
        checks['db'] = f'fail: {exc.__class__.__name__}'
        healthy = False
        logger.warning('Readyz DB check failed: %s', exc)

    # Redis cache check — REDIS_CACHE_URL set edildiyse app ortak cache'e bağımlı.
    cache_url = str(getattr(settings, 'REDIS_CACHE_URL', '') or '').strip()
    if cache_url:
        try:
            import redis as _redis  # type: ignore
            client = _redis.from_url(cache_url, socket_connect_timeout=2, socket_timeout=2)
            client.ping()
            checks['cache'] = 'ok'
        except Exception as exc:
            checks['cache'] = f'fail: {exc.__class__.__name__}'
            healthy = False
            logger.warning('Readyz cache check failed: %s', exc)
    else:
        checks['cache'] = 'skipped (REDIS_CACHE_URL unset)'

    # Redis broker check — yalnız celery mode aktifse
    pipeline_mode = str(getattr(settings, 'ANALYSIS_PIPELINE_MODE', 'sync') or 'sync').lower()
    if pipeline_mode == 'celery':
        try:
            # Lazy import: redis paketi requirements'ta var ama settings'te
            # ANALYSIS_PIPELINE_MODE=sync iken hiç import etmeyelim.
            import redis as _redis  # type: ignore
            client = _redis.from_url(
                str(getattr(settings, 'CELERY_BROKER_URL', 'redis://127.0.0.1:6379/0')),
                socket_connect_timeout=2,
                socket_timeout=2,
            )
            client.ping()
            checks['broker'] = 'ok'
        except Exception as exc:
            checks['broker'] = f'fail: {exc.__class__.__name__}'
            healthy = False
            logger.warning('Readyz broker check failed: %s', exc)
    else:
        checks['broker'] = 'skipped (pipeline_mode=sync)'

    status_code = 200 if healthy else 503
    return JsonResponse({'status': 'ok' if healthy else 'fail', 'checks': checks}, status=status_code)


@ip_ratelimit('login')
def login_view(request: HttpRequest) -> HttpResponse:
    role = request.GET.get("role") or request.POST.get("role") or "doctor"
    role = "doctor" if role not in ("doctor","patient") else role

    ctx: Dict[str, Any] = {
        "role": role,
        "error": "",
        "username": request.POST.get("username","") if request.method=="POST" else "",
        "remember": bool(request.POST.get("remember")),
        # Two independent confirmations (enabled only after reading the texts)
        "consent_ack": bool(request.POST.get("consent_ack")),
        "kvkk_ack": bool(request.POST.get("kvkk_ack")),
    }

    if request.method == "POST":
        # P0: session-scoped brute-force lockout.
        # DRF throttle yalnız `jwt_token` scope'unu koruyor; function-based
        # login_view dışarıda kalıyordu. Aynı browser oturumunda 5 başarısız
        # denemeden sonra 60 saniye bekletmek, kazara/sıradan brute force'a
        # karşı asgari savunma. Tam koruma için IP-bazlı throttling (Redis +
        # rate-limit middleware) gerekir ama bu sprint kapsamı dışında —
        # demo/jury cybersecurity sorusu için bu yeterli kanıt.
        now_ts = int(time.time())
        locked_until = int(request.session.get("login_locked_until") or 0)
        if now_ts < locked_until:
            remaining = locked_until - now_ts
            ctx["error"] = (
                f"Çok fazla başarısız giriş denemesi. Lütfen {remaining} saniye "
                "sonra tekrar deneyin."
            )
            return render(request, "auth/login.html", ctx)

        username = (request.POST.get("username") or "").strip()
        password = (request.POST.get("password") or "").strip()
        consent_ok = (request.POST.get("consent_ack") == "on")
        kvkk_ok = (request.POST.get("kvkk_ack") == "on")
        consent_read = (request.POST.get("consent_read") == "1")
        kvkk_read = (request.POST.get("kvkk_read") == "1")

        if not username or not password:
            ctx["error"] = "Lütfen kullanıcı adı ve şifre girin."
            return render(request, "auth/login.html", ctx)

        if not (consent_read and kvkk_read):
            ctx["error"] = "Devam etmek için Açık Rıza ve KVKK metinlerini açıp sonuna kadar okumalı ve ‘Metni okudum’ düğmesine basmalısınız."
            return render(request, "auth/login.html", ctx)

        if not (consent_ok and kvkk_ok):
            ctx["error"] = "Devam etmek için Açık Rıza ve KVKK onaylarının ikisini de işaretlemelisiniz."
            return render(request, "auth/login.html", ctx)

        # P0.1: Argon2-hash'lenmiş parola doğrulaması.
        auth_user = authenticate_user(username, password, role=role)
        if auth_user is None:
            # Başarısız deneme — sayacı arttır; eşik aşılırsa kilitle.
            failed = int(request.session.get("login_failed_count") or 0) + 1
            request.session["login_failed_count"] = failed
            if failed >= LOGIN_MAX_FAILURES:
                request.session["login_locked_until"] = now_ts + LOGIN_LOCKOUT_SECONDS
                ctx["error"] = (
                    f"Çok fazla başarısız giriş. Hesabınız {LOGIN_LOCKOUT_SECONDS} "
                    "saniye boyunca kilitlendi."
                )
            else:
                ctx["error"] = "Kullanıcı adı veya şifre hatalı."
            return render(request, "auth/login.html", ctx)

        # Başarılı doğrulama — sayaç ve kilit sıfırlanır.
        request.session.pop("login_failed_count", None)
        request.session.pop("login_locked_until", None)

        # Profil okuma yalnız UI/akış için (parola alanı serializer'da yok artık).
        user_rec = _find_user(role, username) or {}
        if not user_rec:
            # Tutarsız durum: User var ama profile yok. Login'i kibarca reddet.
            logger.warning(
                "Auth OK ama profile bulunamadı: role=%s username=%s", role, username
            )
            ctx["error"] = "Hesap profili bulunamadı. Lütfen yönetici ile iletişime geçin."
            return render(request, "auth/login.html", ctx)

        if role == "patient" and not bool(user_rec.get("approved")):
            ctx["error"] = "Danışan hesabınız henüz hekim onayında. Demo için doktor panelinden onay verilebilir."
            return render(request, "auth/login.html", ctx)

        # KVKK + Açık Rıza onaylarını denetim izine yaz (NFR-2, NFR-7).
        # Login adımı SMS'i bekleyebilir ama onay zaten kullanıcı tarafından alındı.
        try:
            record_user_consent(
                user_role=role,
                user_key=user_rec.get("username") or username,
                user_full_name=user_rec.get("full_name") or username,
                source="login",
                ip_address=_client_ip(request),
                user_agent=_client_user_agent(request),
            )
        except Exception:
            logger.exception(
                "record_user_consent failed at login for role=%s username=%s",
                role,
                username,
            )

        request.session["pending_role"] = role
        request.session["pending_user"] = user_rec.get("full_name") or username
        request.session["pending_user_key"] = user_rec.get("username") or username
        request.session["pending_phone"] = user_rec.get("phone") or DEFAULT_DEMO_PHONE
        if role == "patient":
            request.session["approved_doctor_name"] = user_rec.get("doctor_name") or ""
        request.session["phone_last2_ok"] = False
        # clear any previous sms state
        for k in [
            "sms_otp_hash",
            "sms_otp_debug",
            "sms_sent_at",
            "sms_expires_at",
            "sms_resend_count",
            "sms_cooldown_until",
            "verification_channel",
        ]:
            request.session.pop(k, None)

        return redirect("/login/phone-check/")

    return render(request, "auth/login.html", ctx)


@ip_ratelimit('register')
def register_view(request: HttpRequest) -> HttpResponse:
    """Demo registration: writes to the runtime data store."""
    role = request.GET.get("role") or request.POST.get("role") or "doctor"
    role = "doctor" if role not in ("doctor", "patient") else role
    doctor_names = _doctor_names_for_registration()

    ctx: Dict[str, Any] = {
        "role": role,
        "error": "",
        "ok": "",
        "demo_doctors": doctor_names,
        "v": request.POST if request.method == "POST" else {},
    }

    if request.method == "POST":
        consent_ok = (request.POST.get("consent_ack") == "on")
        kvkk_ok = (request.POST.get("kvkk_ack") == "on")
        consent_read = (request.POST.get("consent_read") == "1")
        kvkk_read = (request.POST.get("kvkk_read") == "1")
        username = (request.POST.get("username") or "").strip()
        full_name = (request.POST.get("full_name") or "").strip()
        password = (request.POST.get("password") or "").strip()
        phone = (request.POST.get("phone") or "").strip() or DEFAULT_DEMO_PHONE

        clinic_code = (request.POST.get("clinic_code") or "").strip()
        doctor_name = (request.POST.get("doctor_name") or "").strip()

        if not username or not password or not full_name:
            ctx["error"] = "Lütfen zorunlu alanları doldurun."
            return render(request, "auth/register.html", ctx)

        if not (consent_read and kvkk_read):
            ctx["error"] = "Kayıt için Açık Rıza ve KVKK metinlerini açıp sonuna kadar okumalı ve ‘Metni okudum’ düğmesine basmalısınız."
            return render(request, "auth/register.html", ctx)

        if not (consent_ok and kvkk_ok):
            ctx["error"] = "Kayıt için Açık Rıza ve KVKK onaylarının ikisini de işaretlemelisiniz."
            return render(request, "auth/register.html", ctx)

        if _find_user("doctor", username) or _find_user("patient", username):
            ctx["error"] = "Bu kullanıcı adı zaten kayıtlı."
            return render(request, "auth/register.html", ctx)

        # P0: AUTH_PASSWORD_VALIDATORS settings.py'de tanımlıydı ama register
        # akışı bypass ediyordu — kullanıcılar `1234` gibi parolalarla kayıt
        # olabiliyordu. Burada Django'nun standart validator zincirini
        # zorluyoruz (min length 8, common password, numeric-only, user
        # attribute similarity). Bir saldırgan dictionary attack yaparken
        # ilk düşük asılı meyve bu — kapatıldı.
        from django.contrib.auth.password_validation import validate_password
        from django.core.exceptions import ValidationError
        from backend_data.models import User as _UserModel
        candidate_user = _UserModel(username=username, role=role)
        try:
            validate_password(password, user=candidate_user)
        except ValidationError as exc:
            ctx["error"] = " ".join(exc.messages)
            return render(request, "auth/register.html", ctx)

        if role == "doctor":
            if clinic_code != "BU-CLINIC":
                ctx["error"] = "Klinik kodu hatalı. Demo kodu: BU-CLINIC"
                return render(request, "auth/register.html", ctx)
            register_doctor_account(
                username=username,
                password=password,
                full_name=full_name,
                clinic_code=clinic_code,
                phone=phone,
            )
            try:
                record_user_consent(
                    user_role="doctor",
                    user_key=username,
                    user_full_name=full_name,
                    source="register",
                    ip_address=_client_ip(request),
                    user_agent=_client_user_agent(request),
                )
            except Exception:
                logger.exception("record_user_consent failed at doctor register: %s", username)
            ctx["ok"] = "Hekim kaydı oluşturuldu. Giriş yapabilirsiniz."
            return redirect(f"/login/?role=doctor")

        # patient
        if not doctor_names:
            ctx["error"] = "Önce en az bir hekim hesabı oluşturulmalı."
            return render(request, "auth/register.html", ctx)
        if doctor_name not in doctor_names:
            ctx["error"] = "Lütfen bir hekim seçin."
            return render(request, "auth/register.html", ctx)
        register_patient_account(
            username=username,
            password=password,
            full_name=full_name,
            doctor_name=doctor_name,
            phone=phone,
            approved=False,
            created_at=int(time.time()),
        )
        try:
            record_user_consent(
                user_role="patient",
                user_key=username,
                user_full_name=full_name,
                source="register",
                ip_address=_client_ip(request),
                user_agent=_client_user_agent(request),
            )
        except Exception:
            logger.exception("record_user_consent failed at patient register: %s", username)
        return redirect("/login/?role=patient&pending=1")

    return render(request, "auth/register.html", ctx)

@ip_ratelimit('otp')
def phone_check_view(request: HttpRequest) -> HttpResponse:
    """Step-2: show masked phone and ask user to enter last 2 digits."""
    role = request.session.get("pending_role") or "doctor"
    phone = request.session.get("pending_phone") or ""
    digits = _only_digits(phone)

    if not request.session.get("pending_user"):
        return redirect("/login/?role=" + role)

    ctx = {
        "role": role,
        "phone_masked": _mask_phone_for_last2(phone) or "Telefon eklenmedi",
        "error": "",
    }

    if not digits or len(digits) < 2:
        ctx["error"] = "Bu hesap için kayıtlı telefon bulunamadı. Lütfen destek ile iletişime geçin."
        return render(request, "auth/phone_last2.html", ctx)

    if request.method == "POST":
        last2_in = (request.POST.get("last2") or "").strip()
        if not re.fullmatch(r"\d{2}", last2_in or ""):
            ctx["error"] = "Lütfen yalnızca 2 hane girin."
            return render(request, "auth/phone_last2.html", ctx)
        if last2_in != digits[-2:]:
            ctx["error"] = "Girdiğiniz son 2 hane hatalı."
            return render(request, "auth/phone_last2.html", ctx)

        request.session["phone_last2_ok"] = True
        return redirect("/login/sms/")

    return render(request, "auth/phone_last2.html", ctx)


def _verification_channel() -> str:
    """Return the external OTP channel for login verification.

    WHATSAPP is the default for the final demo build because Turkey SMS
    delivery through a US long-code can be unreliable. Set
    TWILIO_VERIFICATION_CHANNEL=SMS to fall back to the previous SMS flow.
    """
    channel = str(getattr(settings, "TWILIO_VERIFICATION_CHANNEL", "WHATSAPP") or "WHATSAPP")
    channel = channel.strip().upper()
    return "SMS" if channel == "SMS" else "WHATSAPP"


def _verification_label() -> str:
    return "SMS" if _verification_channel() == "SMS" else "WhatsApp"


def _send_new_sms_code(request: HttpRequest):
    """Generate, store and send a one-time password via SMS or WhatsApp.

    In the final build the default channel is WhatsApp. If the selected channel
    is disabled in local development, the OTP is kept as a DEBUG-only fallback
    and shown on the verification page.
    """
    otp = _make_otp()
    request.session["sms_otp_hash"] = _otp_hash(otp)

    channel = _verification_channel()
    whatsapp_enabled = bool(getattr(settings, "TWILIO_WHATSAPP_ENABLED", False))
    sms_enabled = bool(getattr(settings, "TWILIO_ENABLED", False))
    active_provider_enabled = whatsapp_enabled if channel == "WHATSAPP" else sms_enabled

    if settings.DEBUG and not active_provider_enabled:
        request.session["sms_otp_debug"] = otp
    else:
        request.session.pop("sms_otp_debug", None)

    now = int(time.time())
    request.session["sms_sent_at"] = now
    request.session["sms_expires_at"] = now + 180
    request.session["verification_channel"] = channel

    phone = request.session.get("pending_phone") or ""
    if channel == "WHATSAPP":
        body = f"Hekim+ dogrulama kodunuz: {otp}. Bu kod 180 saniye gecerlidir."
        result = send_whatsapp(phone, body)
    else:
        body = f"Hekim+ doğrulama kodunuz: {otp}. Bu kod 180 saniye geçerlidir."
        result = send_sms(phone, body)

    request.session["sms_provider"] = result.provider
    request.session["sms_send_status"] = result.status or ("sent" if result.success else "failed")
    if result.message_sid:
        request.session["sms_message_sid"] = result.message_sid
    else:
        request.session.pop("sms_message_sid", None)
    if result.error:
        request.session["sms_send_error"] = result.error
    else:
        request.session.pop("sms_send_error", None)

    return otp, result

def _sms_delivery_message(request: HttpRequest) -> str:
    provider = str(request.session.get("sms_provider") or "").strip()
    status = str(request.session.get("sms_send_status") or "").strip()
    error = str(request.session.get("sms_send_error") or "").strip()
    label = "WhatsApp" if provider in {"twilio-whatsapp", "twilio-whatsapp-disabled"} or _verification_channel() == "WHATSAPP" else "SMS"

    if error:
        return f"{label} gönderimi başarısız: {error}"
    if provider in {"twilio-disabled", "twilio-whatsapp-disabled"}:
        return f"{label} sağlayıcısı kapalı. Yerel geliştirme modunda doğrulama kodu ekranda gösterilir."
    if provider == "twilio-whatsapp":
        suffix = f" Durum: {status}." if status else ""
        return "Doğrulama kodu Twilio WhatsApp ile gönderildi." + suffix
    if provider == "twilio":
        suffix = f" Durum: {status}." if status else ""
        return "Doğrulama kodu Twilio SMS ile gönderildi." + suffix
    return f"Doğrulama kodu {label} ile gönderildi."

def _sms_debug_code_for_template(request: HttpRequest) -> str:
    channel = _verification_channel()
    enabled = bool(getattr(settings, "TWILIO_WHATSAPP_ENABLED", False)) if channel == "WHATSAPP" else bool(getattr(settings, "TWILIO_ENABLED", False))
    if settings.DEBUG and not enabled:
        return str(request.session.get("sms_otp_debug") or "")
    return ""


@ip_ratelimit('otp')
def sms_verify_view(request: HttpRequest) -> HttpResponse:
    """Step-3: send WhatsApp/SMS OTP, accept code within 180s; allow resend."""
    role = request.session.get("pending_role") or "doctor"
    phone = request.session.get("pending_phone") or ""

    if not request.session.get("pending_user"):
        return redirect("/login/?role=" + role)
    if request.session.get("phone_last2_ok") is not True:
        return redirect("/login/phone-check/")

    now = int(time.time())
    cooldown_until = int(request.session.get("sms_cooldown_until") or 0)
    resend_count = int(request.session.get("sms_resend_count") or 0)

    # Initial send (only if not already sent and not in cooldown)
    if not request.session.get("sms_otp_hash") and now >= cooldown_until:
        _send_new_sms_code(request)
        request.session.setdefault("sms_resend_count", 0)

    expires_at = int(request.session.get("sms_expires_at") or 0)
    seconds_left = max(0, expires_at - now) if expires_at else 0
    cooldown_left = max(0, cooldown_until - now) if cooldown_until else 0

    sms_error_message = _sms_delivery_message(request) if request.session.get("sms_send_error") else ""
    ctx = {
        "role": role,
        "phone_masked": _mask_phone(phone) or "Telefon eklenmedi",
        "verification_channel": _verification_channel(),
        "verification_channel_label": _verification_label(),
        "error": sms_error_message,
        "info": "" if sms_error_message else _sms_delivery_message(request),
        "debug_code": _sms_debug_code_for_template(request),
        "seconds_left": seconds_left,
        "cooldown_left": cooldown_left,
        "resend_left": max(0, 3 - resend_count),
        "is_expired": seconds_left == 0,
    }

    if request.method == "POST":
        action = request.POST.get("action")

        # Refresh timing values
        now = int(time.time())
        cooldown_until = int(request.session.get("sms_cooldown_until") or 0)
        resend_count = int(request.session.get("sms_resend_count") or 0)

        if action == "resend":
            if now < cooldown_until:
                ctx["error"] = "Yeni kod isteme limitine ulaştınız. Lütfen bekleyin."
            else:
                if resend_count >= 3:
                    request.session["sms_cooldown_until"] = now + 300
                    ctx["error"] = "Maksimum 3 kez yeni kod isteyebilirsiniz. 5 dakika sonra tekrar deneyin."
                else:
                    request.session["sms_resend_count"] = resend_count + 1
                    otp, result = _send_new_sms_code(request)
                    ctx["info"] = _sms_delivery_message(request)
                    ctx["debug_code"] = _sms_debug_code_for_template(request)
                    if not result.success:
                        ctx["error"] = _sms_delivery_message(request)

            # Recompute counters after resend attempt
            now2 = int(time.time())
            expires_at2 = int(request.session.get("sms_expires_at") or 0)
            cooldown_until2 = int(request.session.get("sms_cooldown_until") or 0)
            resend_count2 = int(request.session.get("sms_resend_count") or 0)
            ctx["seconds_left"] = max(0, expires_at2 - now2) if expires_at2 else 0
            ctx["cooldown_left"] = max(0, cooldown_until2 - now2) if cooldown_until2 else 0
            ctx["resend_left"] = max(0, 3 - resend_count2)
            ctx["is_expired"] = ctx["seconds_left"] == 0
            return render(request, "auth/sms_verify.html", ctx)

        # verify action
        expires_at = int(request.session.get("sms_expires_at") or 0)
        if not expires_at or now > expires_at:
            ctx["error"] = "Kod süresi doldu. Yeni kod isteyin."
            ctx["seconds_left"] = 0
            ctx["is_expired"] = True
            return render(request, "auth/sms_verify.html", ctx)

        otp_in = (request.POST.get("otp") or "").strip()
        # P0: constant-time compare — timing leak'ı engeller.
        stored_hash = request.session.get("sms_otp_hash") or ""
        if not hmac.compare_digest(_otp_hash(otp_in), stored_hash):
            ctx["error"] = "Kod hatalı. Lütfen tekrar deneyin."
            # keep timer accurate
            ctx["seconds_left"] = max(0, expires_at - now)
            ctx["is_expired"] = ctx["seconds_left"] == 0
            return render(request, "auth/sms_verify.html", ctx)

        # success
        role = request.session.get("pending_role")
        user = request.session.get("pending_user")
        user_key = request.session.get("pending_user_key")
        request.session["auth_ok"] = True
        request.session["role"] = role
        request.session["user_name"] = user
        request.session["user_key"] = user_key

        # For patient, keep linked doctor name from the runtime record.
        if role == "patient":
            rec = _find_user("patient", user_key) or _find_user("patient", user) or {}
            request.session["doctor_name"] = (
                rec.get("doctor_name")
                or request.session.get("approved_doctor_name")
                or "Doktor"
            )

        # Load theme preference from DB first; fall back to legacy prefs only if needed.
        user_rec = _find_user(role, user_key) or _find_user(role, user) or {}
        theme = (user_rec.get("theme_preference") or "").strip() if isinstance(user_rec, dict) else ""
        if not theme:
            prefs = _load_prefs()
            key = f"{role}:{user}"
            theme = str(prefs.get(key, {}).get("theme", "main") or "main")
        if theme == "dark":
            theme = "black"
        request.session["theme"] = theme or "main"

        # clear pending + sms
        for k in [
            "pending_role",
            "pending_user",
            "pending_user_key",
            "pending_phone",
            "phone_last2_ok",
            "sms_otp_hash",
            "sms_otp_debug",
            "sms_sent_at",
            "sms_expires_at",
            "sms_resend_count",
            "sms_cooldown_until",
            "verification_channel",
        ]:
            request.session.pop(k, None)

        return redirect("/doctor/patients/" if role == "doctor" else "/patient/record/")

    return render(request, "auth/sms_verify.html", ctx)


@ip_ratelimit('otp')
def verify_view(request: HttpRequest) -> HttpResponse:
    """Backward-compatible route: redirect to the new flow."""
    return redirect("/login/sms/")

def logout_view(request: HttpRequest) -> HttpResponse:
    request.session.flush()
    return redirect("/login/")

@require_http_methods(["POST"])
def api_mental_health_chat(request: HttpRequest) -> JsonResponse:
    """Duygu asistanı: metin alır, duygu etiketi + destekleyici yanıt döner."""
    if request.session.get("auth_ok") is not True:
        return JsonResponse({"ok": False, "error": "auth"}, status=401)
    if request.session.get("role") not in ("patient", "doctor"):
        return JsonResponse({"ok": False, "error": "forbidden"}, status=403)
    body = _json_body(request)
    message = (body.get("message") or "").strip()
    if not message:
        return JsonResponse({"ok": False, "error": "empty_message"}, status=400)
    if len(message) > 8000:
        return JsonResponse({"ok": False, "error": "message_too_long"}, status=400)

    turn = process_user_message(message)
    s = turn.sentiment
    return JsonResponse(
        {
            "ok": True,
            "reply": turn.reply,
            "sentiment": {
                "label": s.label,
                "confidence": s.confidence,
                "raw_label": s.raw_label,
                "provider": s.provider,
                "model_id": s.model_id,
            },
            "flags": {
                "crisis_hint": turn.crisis_hint,
                "disclaimer_tr": turn.meta.get("disclaimer_tr", ""),
            },
        }
    )


@require_http_methods(["POST"])
def set_theme(request: HttpRequest) -> JsonResponse:
    """Tema seçimini kaydeder (session + DB).

    P0 sıkılaştırması:
      - @require_http_methods(["POST"]) eklendi: önceden tüm metotları kabul
        ediyordu; GET ile çağrılınca CsrfViewMiddleware atlanıyordu (ama JSON
        body olmadığı için tesadüfen state değişmiyordu — yine de tehlikeli).
      - `full_name` fallback'i kaldırıldı: `Patient.full_name` UNIQUE değil
        (yalnız (doctor, full_name) çifti); iki farklı doktorun aynı isimli
        danışanları yanlışlıkla birbirinin tema seçimini ezebiliyordu.
        Audio access fix'iyle aynı sınıf bug — aynı şekilde çözülür.
        Username post-login her zaman session'da set'tir; gerekli tek anahtar o.
    """
    body = _json_body(request)
    theme = body.get("theme")
    # Demo theme pack (UI showcase). Keep ids stable because they're used in CSS + templates.
    allowed = {
        "main", "white", "black", "green", "navy", "lightgray",
        "calm", "sunset", "lavender", "forest", "rose",
        "aqua", "zen", "focus", "energy", "midnight",
    }
    if theme not in allowed:
        return JsonResponse({"ok": False, "error": "invalid theme"}, status=400)

    request.session["theme"] = theme
    role = request.session.get("role")
    username = str(request.session.get("user_key") or "")
    if request.session.get("auth_ok") and role and username:
        try:
            if role == "patient":
                Patient.objects.filter(username=username).update(theme_preference=theme)
            elif role == "doctor":
                Doctor.objects.filter(username=username).update(theme_preference=theme)
        except Exception:
            logger.exception("Theme preference DB write failed for role=%s username=%s", role, username)

        prefs = _load_prefs()
        key = f"{role}:{username}"
        prefs[key] = {"theme": theme}
        _save_prefs(prefs)

    return JsonResponse({"ok": True, "theme": theme, "theme_label": _theme_display_name(theme)})




@ip_ratelimit('upload')
@require_http_methods(["POST"])
def save_daily_record(request: HttpRequest) -> JsonResponse:
    if request.session.get("auth_ok") is not True or request.session.get("role") != "patient":
        return JsonResponse({"ok": False, "error": "unauthorized"}, status=403)
    body = _daily_record_body(request)

    patient_name = request.session.get("user_name") or "Danışan"
    patient_key = request.session.get("user_key") or _slugify_name(patient_name)
    doctor_name = request.session.get("doctor_name") or request.session.get("approved_doctor_name") or "Doktor"
    try:
        stress = int(body.get("stress", 0) or 0)
    except (TypeError, ValueError):
        return JsonResponse({"ok": False, "error": "invalid_stress"}, status=400)
    stress = max(0, min(10, stress))
    mood = str(body.get("mood") or "normal")
    sleep = str(body.get("sleep") or "orta")
    free_text = str(body.get("record_text") or "")[:500]
    timestamp = int(time.time())
    audio_upload = request.FILES.get("audio") or request.FILES.get("file")
    try:
        audio_uri = _store_audio_upload(audio_upload, patient_key=patient_key, timestamp=timestamp)
    except ValueError as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=400)

    if not free_text and not audio_uri:
        return JsonResponse({"ok": False, "error": "empty_record"}, status=400)

    risk, badge = _record_risk(stress)
    payload = {
        "patient_name": patient_name,
        "patient_key": patient_key,
        "doctor_name": doctor_name,
        "stress": stress,
        "risk": risk,
        "badge": badge,
        "mood": mood,
        "mood_score": _coerce_mood_score(mood),
        "sleep": sleep.title(),
        "record_text": free_text,
        "audio_uri": audio_uri,
        "timestamp": timestamp,
    }

    if free_text:
        try:
            turn = process_user_message(free_text)
            s = turn.sentiment
            payload.update({
                "ai_sentiment_label": s.label,
                "ai_sentiment_confidence": s.confidence,
                "ai_provider": s.provider,
                "ai_model_id": s.model_id,
                "ai_reply": turn.reply,
                "ai_crisis_hint": turn.crisis_hint,
                "ai_disclaimer": turn.meta.get("disclaimer_tr", ""),
            })
        except Exception:
            payload.update({
                "ai_sentiment_label": "nötr",
                "ai_sentiment_confidence": 0.0,
                "ai_provider": "mock",
                "ai_model_id": "",
                "ai_reply": "",
                "ai_crisis_hint": False,
                "ai_disclaimer": "",
            })
    try:
        backend_result = process_daily_record_backend(
            hekim_file=str(HEKIM_FILE),
            danisan_file=str(DANISAN_FILE),
            payload=payload,
        )
        analysis_row = backend_result.get('analysis', {})
        payload['backend_risk_level'] = analysis_row.get('risk_level', 'LOW')
        payload['backend_risk_score'] = analysis_row.get('risk_score', 0)
        payload['backend_emotion_label'] = analysis_row.get('emotion_label', 'neutral')
        payload['backend_key_phrases_payload'] = analysis_row.get('key_phrases_payload', {})
    except Exception:
        logger.exception("Daily record backend persist failed for patient_key=%s", patient_key)
        return JsonResponse({"ok": False, "error": "backend_persist_failed"}, status=500)

    _upsert_daily_record(patient_key, payload)
    request.session["last_stress"] = stress
    request.session["last_risk"] = risk
    request.session["last_mood"] = mood
    # FR-6: danışana yalnız self-report tabanlı risk etiketi dönüşlür;
    # AI/risk engine çıktıları (risk_level/risk_score/emotion_label) burada sızdırılmaz.
    # Transcript artık `/api/transcribe/` üzerinden submit-öncesi FE input'una doluyor;
    # bu endpoint'in yanıtında tekrar göndermek gereksiz.
    return JsonResponse({
        "ok": True,
        "risk": risk,
        "badge": badge,
        "has_record_today": True,
    })


@ip_ratelimit('upload')
@require_http_methods(["POST"])
def transcribe_audio_view(request: HttpRequest) -> JsonResponse:
    """STT-only endpoint: hasta sesini gönderir, transkripti döner. DiaryEntry
    yaratmaz; ses dosyası `diary_audio/<patient>/<ts>_<ad>` altında persist edilir
    ve final `/api/daily-record/` POST'una kadar orphan kalır (final POST audio'yu
    yeniden yükleyip ayrı timestamp ile yazar — known trade-off, T1#R1/R2)."""
    if request.session.get("auth_ok") is not True or request.session.get("role") != "patient":
        return JsonResponse({"ok": False, "error": "unauthorized"}, status=403)
    patient_name = request.session.get("user_name") or "Danışan"
    patient_key = request.session.get("user_key") or _slugify_name(patient_name)
    timestamp = int(time.time())
    audio_upload = request.FILES.get("audio") or request.FILES.get("file")
    if audio_upload is None:
        return JsonResponse({"ok": False, "error": "audio_required"}, status=400)
    try:
        audio_uri = _store_audio_upload(audio_upload, patient_key=patient_key, timestamp=timestamp)
    except ValueError as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=400)
    try:
        from clinicui.services.stt import get_stt_backend, stt_status_from_result
        stt_result = get_stt_backend().transcribe(audio_uri)
    except Exception:
        # PII: ses içeriği / transcript metni loglanmaz; stacktrace whisper.py
        # tarafında log.exception ile zaten yazılıyor (mock_fallback path'i de dahil).
        logger.exception("Transcribe endpoint failed: audio_uri=%s", audio_uri)
        return JsonResponse({"ok": False, "error": "stt_failed"}, status=500)
    stt_status = stt_status_from_result(stt_result)
    # Log disiplini run_analysis_for_entry ile aynı — sadece metadata, hiç text.
    if stt_result.text:
        logger.info(
            'Transcribe done: patient_key=%s provider=%s status=%s latency_ms=%s text_len=%s',
            patient_key, stt_result.provider, stt_status, stt_result.latency_ms, len(stt_result.text),
        )
    else:
        logger.warning(
            'Transcribe produced empty transcript: patient_key=%s audio_uri=%s provider=%s status=%s latency_ms=%s',
            patient_key, audio_uri, stt_result.provider, stt_status, stt_result.latency_ms,
        )
    # stt_status — STT yolunun istemciye AÇIK (explicit) sağlık göstergesi.
    # "ok": True korunur (bu bir HTTP başarısı; istemci stt_status'a göre dallanır).
    # Üç durum:
    #   "ok"       — text dolu VE provider fallback/error suffix'i taşımıyor.
    #   "degraded" — mock provider veya "+..._fallback" işaretli
    #                (whisper.py: mock_fallback / error_fallback → gerçek STT düştü);
    #                istemci kullanıcıya transkripti gözden geçir/düzenle dedirtmeli.
    #   "empty"    — gerçek backend çalıştı ama text boş (konuşma yok); istemci
    #                yeniden dene / manuel giriş istemeli.
    # degraded, empty'den önceliklidir: fallback işareti varsa text boş olsa dahi
    # "degraded" döneriz — bu bir STT arızasıdır, sessiz "konuşma yok" değil.
    return JsonResponse({
        "ok": True,
        "transcript": stt_result.text or "",
        "provider": stt_result.provider,
        "model_id": stt_result.model_id,
        "language": stt_result.language,
        "duration_s": stt_result.duration_s,
        "latency_ms": stt_result.latency_ms,
        "stt_status": stt_status,
    })


@require_http_methods(["GET"])
def api_backend_doctor_patients(request: HttpRequest) -> JsonResponse:
    if request.session.get("auth_ok") is not True or request.session.get("role") != "doctor":
        return JsonResponse({"ok": False, "error": "unauthorized"}, status=403)
    doctor_name = request.session.get("user_name") or "Doktor"
    doctor_username = str(request.session.get("user_key") or "")
    try:
        rows = list_doctor_patients_backend(doctor_name, doctor_username=doctor_username)
    except Exception:
        # Eskiden burada hata sessizce yutuluyordu: gerçek bir backend arızası
        # boş listeye dönüşüp loglarda görünmez kalıyordu. Kontratı (boş liste
        # fallback) bozmadan önce en azından logla.
        logger.exception("api_backend_doctor_patients failed for doctor_name=%s", doctor_name)
        rows = []
    return JsonResponse({"ok": True, "items": rows})


@require_http_methods(["GET"])
def api_backend_patient_history(request: HttpRequest) -> JsonResponse:
    if request.session.get("auth_ok") is not True:
        return JsonResponse({"ok": False, "error": "unauthorized"}, status=403)
    role = request.session.get("role")
    requested_name = (request.GET.get("patient_name") or "").strip()
    requested_key = (request.GET.get("patient_key") or "").strip()
    session_name = (request.session.get("user_name") or "Danışan").strip()
    session_key = (request.session.get("user_key") or "").strip()
    patient_key = ""
    if role == "doctor":
        doctor_username = str(request.session.get("user_key") or "")
        patient_name = requested_name
        try:
            rows0 = list_doctor_patients_backend(session_name, doctor_username=doctor_username)
        except Exception:
            # Sessiz-yutma noktasıydı: doktorun hasta-seçim listesi arızada boş
            # dönüp seçimi görünmez biçimde bozuyordu. Fallback'i koru ama logla.
            logger.exception(
                "api_backend_patient_history patient-selection failed for doctor_name=%s",
                session_name,
            )
            rows0 = []
        selected_row = None
        if requested_key:
            selected_row = next((row for row in rows0 if (row.get("username") or "") == requested_key), None)
        elif patient_name:
            selected_row = next((row for row in rows0 if (row.get("full_name") or "") == patient_name), None)
        elif rows0:
            selected_row = rows0[0]
        if selected_row:
            patient_name = (selected_row.get("full_name") or "").strip()
            patient_key = (selected_row.get("username") or "").strip()
        if not patient_name:
            patient_name = "Danışan"
    else:
        patient_name = session_name
        patient_key = session_key
    # FR-6: analiz alanları (risk_level/risk_score/emotion_label/ai_*) yalnız doktora döner.
    include_analysis = role == "doctor"
    try:
        rows = list_patient_history(
            patient_name,
            patient_key=patient_key,
            include_analysis=include_analysis,
        )
    except Exception:
        # Sessiz-yutma noktasıydı: geçmiş sorgusu arızada boş dönüp hatayı
        # gizliyordu. Kontratı (boş liste fallback) koru ama logla.
        logger.exception(
            "api_backend_patient_history query failed for patient_name=%s patient_key=%s",
            patient_name,
            patient_key,
        )
        rows = []
    return JsonResponse({"ok": True, "patient_name": patient_name, "items": rows})


@require_http_methods(["GET"])
def api_backend_diary_audio(request: HttpRequest, diary_id: str) -> FileResponse:
    # P0-3 — FR-7 + NFR-1: audio endpoint hem session cookie'li UI hem JWT
    # Bearer token'lı API istemcilerini tek hatta toplar. Yetkisiz çağrılarda
    # kaynağın varlığı gizlenir (404), aksi halde rakip bir taraf yalnız
    # 401/403 dönüşünü timing channel olarak kullanabilir.
    caller = _resolve_audio_caller(request)
    if not caller:
        raise Http404("audio not found")
    try:
        diary = DiaryEntry.objects.select_related('patient', 'doctor').get(id=diary_id)
    except DiaryEntry.DoesNotExist:
        raise Http404("audio not found")

    if not _can_access_diary_audio(caller, diary):
        raise Http404("audio not found")

    storage_path = _audio_storage_path(diary.audio_uri)
    if not storage_path:
        raise Http404("audio not found")

    try:
        audio_file = default_storage.open(storage_path, 'rb')
    except (FileNotFoundError, OSError):
        raise Http404("audio not found")

    content_type = mimetypes.guess_type(storage_path)[0] or 'application/octet-stream'
    return FileResponse(audio_file, as_attachment=False, filename=Path(storage_path).name, content_type=content_type)




@require_http_methods(["POST"])
def api_backend_log_ai_chat(request: HttpRequest) -> JsonResponse:
    if request.session.get("auth_ok") is not True or request.session.get("role") != "patient":
        return JsonResponse({"ok": False, "error": "unauthorized"}, status=403)
    body = _json_body(request)
    try:
        row = record_ai_chat(
            hekim_file=str(HEKIM_FILE),
            danisan_file=str(DANISAN_FILE),
            patient_key=request.session.get("user_key") or _slugify_name(request.session.get("user_name") or "Danışan"),
            patient_name=request.session.get("user_name") or "Danışan",
            doctor_name=request.session.get("doctor_name") or request.session.get("approved_doctor_name") or "Doktor",
            user_message=str(body.get("message") or "")[:1000],
            ai_result=body.get("ai_result") or {},
        )
        return JsonResponse({"ok": True, "item": row})
    except Exception as e:
        return JsonResponse({"ok": False, "error": str(e)}, status=500)


def profile_view(request: HttpRequest) -> HttpResponse:
    """Profile page backed by the current runtime data store."""
    if request.session.get("auth_ok") is not True:
        return redirect("/login/")

    role = request.session.get("role")
    user_key = (request.session.get("pending_user_key") or request.session.get("user_key") or "").strip()
    # Persist user_key once login is finalized.
    if request.session.get("auth_ok") and request.session.get("pending_user_key"):
        request.session["user_key"] = request.session.get("pending_user_key")
        user_key = request.session.get("user_key") or user_key

    rec = None
    if role == "doctor":
        rec = _find_user("doctor", user_key) if user_key else None
    elif role == "patient":
        rec = _find_user("patient", user_key) if user_key else None

    full_name = request.session.get("user_name") or (rec.get("full_name") if rec else "Kullanıcı")
    phone = (rec.get("phone") if rec else "") or DEFAULT_DEMO_PHONE

    ctx = {
        "role": role,
        "tab": (request.GET.get("tab") or "profile").strip().lower(),
        "profile": {
            "full_name": full_name,
            "username": (rec.get("username") if rec else user_key) or "—",
            "phone_masked": _mask_phone(phone),
            "phone_full": phone,
            "clinic_code": (rec.get("clinic_code") if rec else "") or "—",
            "clinic_masked": _mask_all((rec.get("clinic_code") if rec else "") or "—"),
            "doctor_name": (rec.get("doctor_name") if rec else "") or "—",
            "member_since": "2025-12" if settings.DEBUG else "—",
        },
    }

    notifs = _get_notifications(request)
    ctx["notifs"] = notifs
    ctx["notif_count"] = _get_notification_count(request)
    return render(request, "account/profile.html", ctx)



@require_http_methods(["GET"])
def api_notifications(request: HttpRequest) -> JsonResponse:
    if request.session.get("auth_ok") is not True:
        return JsonResponse({"ok": False, "error": "unauthorized"}, status=403)
    items = _get_notifications(request, limit=12)
    return JsonResponse({"ok": True, "count": _get_notification_count(request), "items": items})


@require_http_methods(["POST"])
def api_notifications_mark_read(request: HttpRequest) -> JsonResponse:
    if request.session.get("auth_ok") is not True:
        return JsonResponse({"ok": False, "error": "unauthorized"}, status=403)
    body = _json_body(request)
    notif_id = str(body.get("id") or "").strip()
    if not notif_id:
        return JsonResponse({"ok": False, "error": "missing_id"}, status=400)
    role = request.session.get("role")
    user = request.session.get("user_name")
    user_key = str(request.session.get("user_key") or "")
    qs = Notification.objects.filter(id=notif_id, read_at__isnull=True)
    if role == 'doctor':
        qs = qs.filter(doctor__username=user_key) if user_key else qs.filter(doctor_name=user)
    else:
        qs = qs.filter(patient__username=user_key) if user_key else qs.filter(patient_name=user)
    updated = qs.update(read_at=timezone.now(), status=Notification.STATUS_READ)
    return JsonResponse({"ok": bool(updated), "count": _get_notification_count(request)})

@_require_role("doctor")
def doctor_record(request: HttpRequest) -> HttpResponse:
    notifs = _get_notifications(request)
    doctor_name = request.session.get("user_name") or "Doktor"
    doctor_username = str(request.session.get("user_key") or "")
    runtime_ctx = _doctor_patient_runtime_context(doctor_name, doctor_username)
    selected = _select_doctor_patient(
        runtime_ctx["doctor_patients_seed"],
        patient_key=(request.GET.get("patient_key") or "").strip(),
        patient_name=(request.GET.get("patient_name") or "").strip(),
        patient_id=(request.GET.get("pid") or "").strip(),
    )
    patient_name = str(selected.get("name") or "Danışan")
    patient_id = str(selected.get("id") or request.GET.get("pid") or "")
    return render(
        request,
        "doctor/record.html",
        {
            "notifs": notifs,
            "notif_count": _get_notification_count(request),
            "patient_name": patient_name,
            "patient_initials": _initials(patient_name),
            "patient_id": patient_id or "patient",
            "patient_key": str(selected.get("username") or ""),
        },
    )

@_require_role("doctor")
def doctor_patients(request: HttpRequest) -> HttpResponse:
    doctor_name = request.session.get("user_name") or "Doktor"
    doctor_username = str(request.session.get("user_key") or "")
    runtime_ctx = _doctor_patient_runtime_context(doctor_name, doctor_username)
    notifs = _get_notifications(request)
    return render(
        request,
        "doctor/patients.html",
        {
            **runtime_ctx,
            "notifs": notifs,
            "notif_count": _get_notification_count(request),
        },
    )
@_require_role("doctor")
def doctor_chat(request: HttpRequest) -> HttpResponse:
    """Doctor-side chat UI backed by the current doctor/patient runtime state."""
    notifs = _get_notifications(request)
    doctor_name = request.session.get("user_name") or "Doktor"
    doctor_username = str(request.session.get("user_key") or "")
    runtime_ctx = _doctor_patient_runtime_context(doctor_name, doctor_username)
    return render(
        request,
        "doctor/chat.html",
        {
            "doctor_chat_seed": runtime_ctx["doctor_patients_seed"],
            "notifs": notifs,
            "notif_count": _get_notification_count(request),
        },
    )


@_require_role("doctor")
@require_http_methods(["POST"])
def doctor_approve_patient(request: HttpRequest) -> HttpResponse:
    """Bekleyen danışan kaydını onaylar.

    Yalnız POST + CSRF: Sürüm öncesinde view `GET` da kabul ediyordu, bu da
    klinikte ciddi bir CSRF açığıydı — doktor saldırgan bir sayfayı ziyaret
    ettiğinde `<img src="/doctor/approve/?u=eve">` ile sessizce onay üretiyordu.
    POST-only + Django CsrfViewMiddleware kombinasyonu bu vektörü kapatır.

    Frontend caller: şu an UI'da onay butonu yok; doktor /admin veya manuel
    POST ile onay veriyor. UI butonu eklendiğinde forma `{% csrf_token %}` ve
    `method="post"` koymak yeterli.
    """
    u = (request.POST.get("u") or "").strip()
    if not u:
        return redirect("/doctor/patients/")
    approve_patient_account(
        username=u,
        doctor_name=request.session.get("user_name") or "",
        doctor_username=request.session.get("user_key") or "",
        approved_at=int(time.time()),
    )
    return redirect("/doctor/patients/")

@_require_role("patient")
def patient_chat(request: HttpRequest) -> HttpResponse:
    notifs = _get_notifications(request)
    doctor_name = request.session.get("doctor_name") or request.session.get("approved_doctor_name") or "Doktor"
    return render(
        request,
        "patient/chat.html",
        {"notifs": notifs, "notif_count": _get_notification_count(request), "doctor_name": doctor_name},
    )

@_require_role("patient")
def patient_record(request: HttpRequest) -> HttpResponse:
    notifs = _get_notifications(request)
    patient_name = request.session.get("user_name") or "Danışan"
    patient_key = str(request.session.get("user_key") or "")
    doctor_name = request.session.get("doctor_name") or request.session.get("approved_doctor_name") or "Doktor"
    today = timezone.localdate()
    has_record_today = DiaryEntry.objects.filter(patient__username=patient_key, created_at__date=today).exists() if patient_key else False
    return render(
        request,
        "patient/record.html",
        {
            "notifs": notifs,
            "notif_count": _get_notification_count(request),
            "patient_name": patient_name,
            "doctor_name": doctor_name,
            "patient_user_key": patient_key,
            "has_record_today": has_record_today,
        },
    )
