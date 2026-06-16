"""Template context helpers.

Why this exists:
Some browsers cache static images aggressively (even in local demo runs).
If you replace an image file but keep the same filename, the UI may continue
to show the old version until a hard refresh.

We provide simple cache-busting versions for the demo avatar images.
"""

from __future__ import annotations

from typing import Any, Dict, List
import os
from pathlib import Path

from django.conf import settings

from clinicui.backend_core import list_doctor_patients_backend


def _mtime(path: Path) -> int:
    """Return file mtime as an int (seconds). 0 if missing."""
    try:
        return int(os.path.getmtime(path))
    except OSError:
        return 0


def static_versions(request):
    """Expose version numbers for demo static assets."""
    img_dir = Path(settings.BASE_DIR) / "static" / "img"
    return {
        "DOCTOR_AVATAR_V": _mtime(img_dir / "doctor_avatar.png"),
        "PATIENT_AVATAR_V": _mtime(img_dir / "patient_avatar.png"),
    }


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


def _latest_label(latest_record: Dict[str, Any]) -> str:
    raw = str(latest_record.get("created_at_iso") or "").strip()
    if not raw:
        return "Kayıt yok"
    return raw.replace("T", " ")[:16]


def _latest_preview(latest_record: Dict[str, Any]) -> str:
    preview = str(latest_record.get("transcript_text") or "").strip()
    if preview:
        return preview[:120]
    return "Henüz günlük kayıt bırakılmadı."


def _doctor_shell_patients(request) -> Dict[str, Any]:
    if request.session.get("auth_ok") is not True or request.session.get("role") != "doctor":
        return {
            "shell_doctor_patients": [],
            "shell_doctor_patient_count": 0,
            "shell_doctor_active_count": 0,
            "shell_doctor_alert_count": 0,
        }

    doctor_name = str(request.session.get("user_name") or "").strip()
    doctor_username = str(
        request.session.get("user_key")
        or request.session.get("pending_user_key")
        or ""
    ).strip()

    try:
        patient_rows = list_doctor_patients_backend(doctor_name, doctor_username=doctor_username)
    except Exception:
        patient_rows = []

    items: List[Dict[str, Any]] = []
    active_count = 0
    alert_count = 0
    for row in patient_rows:
        latest_record = row.get("latest_record") or {}
        latest_analysis = row.get("latest_analysis") or {}
        risk_level = str(latest_analysis.get("risk_level") or "").upper()
        badge = _risk_badge_from_level(risk_level)
        if latest_record:
            active_count += 1
        if badge in {"warn", "mid"}:
            alert_count += 1
        items.append(
            {
                "id": row.get("id") or row.get("username") or row.get("full_name") or "patient",
                "username": row.get("username") or "",
                "name": row.get("full_name") or row.get("username") or "Danışan",
                "risk": _risk_label_from_level(risk_level),
                "badge": badge,
                "latest_label": _latest_label(latest_record),
                "latest_preview": _latest_preview(latest_record),
                "has_record": bool(latest_record),
            }
        )

    return {
        "shell_doctor_patients": items,
        "shell_doctor_patient_count": len(items),
        "shell_doctor_active_count": active_count,
        "shell_doctor_alert_count": alert_count,
    }


def runtime_shell_context(request):
    """Expose shared DB-backed shell data for drawers and support surfaces."""
    return _doctor_shell_patients(request)
