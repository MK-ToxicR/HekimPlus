
from __future__ import annotations
import json
import logging
import os
import random
import re
import time
from typing import Any, Dict, List, Optional

from django.conf import settings
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import csrf_exempt
from django.utils import timezone

from clinicui.services.mental_health import process_user_message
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
    find_user_row,
    list_doctor_rows,
    list_patient_rows,
    load_daily_records_snapshot,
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

logger = logging.getLogger('clinicui.views')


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
        username = (request.POST.get("username") or "").strip()
        password = (request.POST.get("password") or "").strip()
        consent_ok = (request.POST.get("consent_ack") == "on")
        kvkk_ok = (request.POST.get("kvkk_ack") == "on")

        if not username or not password:
            ctx["error"] = "Lütfen kullanıcı adı ve şifre girin."
            return render(request, "auth/login.html", ctx)

        if not (consent_ok and kvkk_ok):
            ctx["error"] = "Devam etmek için Açık Rıza ve KVKK onaylarının ikisini de işaretlemelisiniz."
            return render(request, "auth/login.html", ctx)

        user_rec = _find_user(role, username)
        if not user_rec or (user_rec.get("password") or "") != password:
            ctx["error"] = "Kullanıcı adı veya şifre hatalı."
            return render(request, "auth/login.html", ctx)

        if role == "patient" and not bool(user_rec.get("approved")):
            ctx["error"] = "Danışan hesabınız henüz hekim onayında. Demo için doktor panelinden onay verilebilir."
            return render(request, "auth/login.html", ctx)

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
        ]:
            request.session.pop(k, None)

        return redirect("/login/phone-check/")

    return render(request, "auth/login.html", ctx)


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
        username = (request.POST.get("username") or "").strip()
        full_name = (request.POST.get("full_name") or "").strip()
        password = (request.POST.get("password") or "").strip()
        phone = (request.POST.get("phone") or "").strip() or DEFAULT_DEMO_PHONE

        clinic_code = (request.POST.get("clinic_code") or "").strip()
        doctor_name = (request.POST.get("doctor_name") or "").strip()

        if not username or not password or not full_name:
            ctx["error"] = "Lütfen zorunlu alanları doldurun."
            return render(request, "auth/register.html", ctx)

        if not (consent_ok and kvkk_ok):
            ctx["error"] = "Kayıt için Açık Rıza ve KVKK onaylarının ikisini de işaretlemelisiniz."
            return render(request, "auth/register.html", ctx)

        if _find_user("doctor", username) or _find_user("patient", username):
            ctx["error"] = "Bu kullanıcı adı zaten kayıtlı."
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
        return redirect("/login/?role=patient&pending=1")

    return render(request, "auth/register.html", ctx)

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


def _send_new_sms_code(request: HttpRequest) -> str:
    """Generate and store a new OTP (demo). Returns debug code."""
    otp = _make_otp()
    request.session["sms_otp_hash"] = _otp_hash(otp)
    request.session["sms_otp_debug"] = otp
    now = int(time.time())
    request.session["sms_sent_at"] = now
    request.session["sms_expires_at"] = now + 180
    return otp


def sms_verify_view(request: HttpRequest) -> HttpResponse:
    """Step-3: send SMS, accept code within 180s; allow resend with limits."""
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

    ctx = {
        "role": role,
        "phone_masked": _mask_phone(phone) or "Telefon eklenmedi",
        "error": "",
        "info": "Kod SMS ile gönderildi. (Demo: gönderim simüle edilir.)",
        "debug_code": request.session.get("sms_otp_debug") if settings.DEBUG else "",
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
                    otp = _send_new_sms_code(request)
                    ctx["info"] = "Yeni doğrulama kodu gönderildi."
                    ctx["debug_code"] = otp if settings.DEBUG else ""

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
        if _otp_hash(otp_in) != request.session.get("sms_otp_hash"):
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
        ]:
            request.session.pop(k, None)

        return redirect("/doctor/patients/" if role == "doctor" else "/patient/record/")

    return render(request, "auth/sms_verify.html", ctx)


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
    try:
        body = json.loads(request.body.decode("utf-8"))
    except Exception:
        body = {}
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
    try:
        body = json.loads(request.body.decode("utf-8"))
    except Exception:
        body = {}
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
    full_name = str(request.session.get("user_name") or "")
    if request.session.get("auth_ok") and role:
        try:
            if role == "patient":
                if username:
                    Patient.objects.filter(username=username).update(theme_preference=theme)
                elif full_name:
                    Patient.objects.filter(full_name=full_name).update(theme_preference=theme)
            elif role == "doctor":
                if username:
                    Doctor.objects.filter(username=username).update(theme_preference=theme)
                elif full_name:
                    Doctor.objects.filter(full_name=full_name).update(theme_preference=theme)
        except Exception:
            logger.exception("Theme preference DB write failed for role=%s username=%s", role, username)

        prefs = _load_prefs()
        key = f"{role}:{full_name or username}"
        prefs[key] = {"theme": theme}
        _save_prefs(prefs)

    return JsonResponse({"ok": True, "theme": theme, "theme_label": _theme_display_name(theme)})




@csrf_exempt
@require_http_methods(["POST"])
def save_daily_record(request: HttpRequest) -> JsonResponse:
    if request.session.get("auth_ok") is not True or request.session.get("role") != "patient":
        return JsonResponse({"ok": False, "error": "unauthorized"}, status=403)
    try:
        body = json.loads(request.body.decode("utf-8"))
    except Exception:
        body = {}

    patient_name = request.session.get("user_name") or "Danışan"
    patient_key = request.session.get("user_key") or _slugify_name(patient_name)
    doctor_name = request.session.get("doctor_name") or request.session.get("approved_doctor_name") or "Doktor"
    stress = int(body.get("stress", 0) or 0)
    mood = str(body.get("mood") or "normal")
    sleep = str(body.get("sleep") or "orta")
    free_text = str(body.get("record_text") or "")[:500]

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
        "timestamp": int(time.time()),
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
        payload['backend_risk_level'] = 'LOW'
        payload['backend_risk_score'] = 0
        payload['backend_emotion_label'] = 'neutral'
        payload['backend_key_phrases_payload'] = {}

    _upsert_daily_record(patient_key, payload)
    request.session["last_stress"] = stress
    request.session["last_risk"] = risk
    request.session["last_mood"] = mood
    backend_level = payload.get("backend_risk_level", "LOW")
    backend_badge = _risk_badge_from_level(backend_level)
    backend_label = _risk_label_from_level(backend_level)
    return JsonResponse({
        "ok": True,
        "risk": backend_label,
        "badge": backend_badge,
        "risk_level": backend_level,
        "risk_score": payload.get("backend_risk_score", 0),
        "emotion_label": payload.get("backend_emotion_label", "neutral"),
        "has_record_today": True,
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
    try:
        rows = list_patient_history(patient_name, patient_key=patient_key)
    except Exception:
        rows = []
    return JsonResponse({"ok": True, "patient_name": patient_name, "items": rows})




@csrf_exempt
@require_http_methods(["POST"])
def api_backend_log_ai_chat(request: HttpRequest) -> JsonResponse:
    if request.session.get("auth_ok") is not True or request.session.get("role") != "patient":
        return JsonResponse({"ok": False, "error": "unauthorized"}, status=403)
    try:
        body = json.loads(request.body.decode("utf-8"))
    except Exception:
        body = {}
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


@csrf_exempt
@require_http_methods(["POST"])
def api_notifications_mark_read(request: HttpRequest) -> JsonResponse:
    if request.session.get("auth_ok") is not True:
        return JsonResponse({"ok": False, "error": "unauthorized"}, status=403)
    try:
        body = json.loads(request.body.decode("utf-8"))
    except Exception:
        body = {}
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
    updated = qs.update(read_at=timezone.now(), status='READ')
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
@require_http_methods(["GET", "POST"])
def doctor_approve_patient(request: HttpRequest) -> HttpResponse:
    """Approve a pending patient record in the runtime data store."""
    u = (request.GET.get("u") or request.POST.get("u") or "").strip()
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
