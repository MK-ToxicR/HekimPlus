from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any

from django.conf import settings

from .types import DispatchResult

logger = logging.getLogger("clinicui.services.notify")


@dataclass(frozen=True)
class SMSSendResult:
    success: bool
    provider: str
    status: str = ""
    message_sid: str = ""
    error: str = ""


def normalize_phone_number(phone: str) -> str:
    """Normalize Turkish mobile/phone inputs to E.164.

    Accepted examples:
      - 05301112233
      - 5301112233
      - +905301112233
      - 00905301112233
    """
    raw = str(phone or "").strip()
    if not raw:
        raise ValueError("Telefon numarası boş olamaz.")

    cleaned = (
        raw.replace(" ", "")
        .replace("-", "")
        .replace("(", "")
        .replace(")", "")
        .replace(".", "")
    )

    if cleaned.startswith("+") and len(cleaned) >= 8:
        return cleaned
    if cleaned.startswith("00") and len(cleaned) >= 10:
        return "+" + cleaned[2:]
    if cleaned.startswith("0") and len(cleaned) == 11:
        return "+90" + cleaned[1:]
    if cleaned.startswith("5") and len(cleaned) == 10:
        return "+90" + cleaned

    raise ValueError("Telefon numarası E.164 formatına çevrilemedi.")


def send_sms(to_phone: str, body: str) -> SMSSendResult:
    """Send an SMS through Twilio, or safely skip when disabled.

    The function never raises provider errors to the caller. Pipeline and API
    layers receive a structured result and can persist SENT/PENDING/FAILED.
    """
    if not str(body or "").strip():
        return SMSSendResult(success=False, provider="twilio", error="SMS içeriği boş olamaz.")

    try:
        normalized_to = normalize_phone_number(to_phone)
    except ValueError as exc:
        return SMSSendResult(success=False, provider="twilio", error=str(exc))

    if not getattr(settings, "TWILIO_ENABLED", False):
        logger.info("Twilio disabled; SMS skipped. to=%s", normalized_to)
        return SMSSendResult(success=True, provider="twilio-disabled", status="skipped")

    if not getattr(settings, "TWILIO_ACCOUNT_SID", "") or not getattr(settings, "TWILIO_AUTH_TOKEN", ""):
        return SMSSendResult(success=False, provider="twilio", error="Twilio credentials eksik.")

    message_kwargs = {
        "to": normalized_to,
        "body": str(body).strip(),
    }
    messaging_service_sid = getattr(settings, "TWILIO_MESSAGING_SERVICE_SID", "")
    if messaging_service_sid:
        message_kwargs["messaging_service_sid"] = messaging_service_sid
    else:
        from_number = getattr(settings, "TWILIO_FROM_NUMBER", "")
        if not from_number:
            return SMSSendResult(
                success=False,
                provider="twilio",
                error="TWILIO_FROM_NUMBER veya TWILIO_MESSAGING_SERVICE_SID eksik.",
            )
        message_kwargs["from_"] = from_number

    status_callback = getattr(settings, "TWILIO_STATUS_CALLBACK_URL", "")
    if status_callback:
        message_kwargs["status_callback"] = status_callback

    try:
        from twilio.rest import Client

        client = Client(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN)
        message = client.messages.create(**message_kwargs)
        return SMSSendResult(
            success=True,
            provider="twilio",
            status=str(getattr(message, "status", "") or "queued"),
            message_sid=str(getattr(message, "sid", "") or ""),
        )
    except Exception as exc:  # pragma: no cover - provider/network branch
        logger.warning("Twilio SMS dispatch failed: to=%s error=%s", normalized_to, exc)
        return SMSSendResult(success=False, provider="twilio", error=str(exc)[:500])


class SMSDispatcher:
    """Twilio SMS dispatcher for high/medium risk alerts.

    KVKK/PII guard: SMS body intentionally contains only the patient display
    name, risk level/score and a dashboard instruction. Transcript text is
    never sent by SMS.
    """

    channel = "SMS"

    def dispatch(
        self,
        *,
        doctor: Any,
        patient: Any,
        diary: Any,
        analysis_payload: dict,
    ) -> DispatchResult:
        doctor_phone = self._resolve_doctor_phone(doctor)
        if not doctor_phone:
            logger.info(
                "SMS skipped (doctor phone missing): doctor=%s diary=%s",
                getattr(doctor, "full_name", "") or getattr(doctor, "username", ""),
                getattr(diary, "id", ""),
            )
            return DispatchResult(channel=self.channel, status="PENDING", sent_at_ts=None)

        body = self._compose(patient=patient, diary=diary, analysis_payload=analysis_payload)
        result = send_sms(doctor_phone, body)
        if not result.success:
            return DispatchResult(channel=self.channel, status="FAILED", sent_at_ts=None, error=result.error)

        # Disabled/demo mode is not a real external delivery; keep DB row pending
        # instead of pretending that a production SMS was sent.
        if result.provider == "twilio-disabled":
            return DispatchResult(channel=self.channel, status="PENDING", sent_at_ts=None)

        return DispatchResult(channel=self.channel, status="SENT", sent_at_ts=int(time.time()))

    @staticmethod
    def _resolve_doctor_phone(doctor: Any) -> str:
        return (getattr(doctor, "phone", "") or "").strip()

    @staticmethod
    def _compose(*, patient: Any, diary: Any, analysis_payload: dict) -> str:
        risk_level = str(analysis_payload.get("risk_level") or "bilinmiyor").upper()
        risk_score = analysis_payload.get("risk_score")
        patient_label = getattr(patient, "full_name", "") or "Danışan"
        try:
            score_text = f"{float(risk_score):.2f}" if risk_score is not None else "n/a"
        except (TypeError, ValueError):
            score_text = "n/a"

        return (
            f"Hekim+ Uyarı: {patient_label} için {risk_level} risk sinyali "
            f"oluştu (skor: {score_text}). Detay için doktor panelini kontrol ediniz."
        )
