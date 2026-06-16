from __future__ import annotations

import logging

from django.conf import settings

from .sms import SMSSendResult, normalize_phone_number

logger = logging.getLogger("clinicui.services.notify")


def _whatsapp_address(phone: str) -> str:
    return "whatsapp:" + normalize_phone_number(phone)


def send_whatsapp(to_phone: str, body: str) -> SMSSendResult:
    """Send a WhatsApp message through Twilio Sandbox/WhatsApp sender.

    Uses the same structured result contract as send_sms so the existing OTP
    flow can switch channels without changing verification semantics.
    """
    if not str(body or "").strip():
        return SMSSendResult(success=False, provider="twilio-whatsapp", error="WhatsApp içeriği boş olamaz.")

    try:
        normalized_to = _whatsapp_address(to_phone)
    except ValueError as exc:
        return SMSSendResult(success=False, provider="twilio-whatsapp", error=str(exc))

    if not getattr(settings, "TWILIO_WHATSAPP_ENABLED", False):
        logger.info("Twilio WhatsApp disabled; message skipped. to=%s", normalized_to)
        return SMSSendResult(success=True, provider="twilio-whatsapp-disabled", status="skipped")

    if not getattr(settings, "TWILIO_ACCOUNT_SID", "") or not getattr(settings, "TWILIO_AUTH_TOKEN", ""):
        return SMSSendResult(success=False, provider="twilio-whatsapp", error="Twilio credentials eksik.")

    from_number = getattr(settings, "TWILIO_WHATSAPP_FROM", "")
    if not from_number:
        return SMSSendResult(success=False, provider="twilio-whatsapp", error="TWILIO_WHATSAPP_FROM eksik.")

    if not str(from_number).startswith("whatsapp:"):
        from_number = "whatsapp:" + str(from_number).strip()

    try:
        from twilio.rest import Client

        client = Client(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN)
        message = client.messages.create(
            from_=from_number,
            to=normalized_to,
            body=str(body).strip(),
        )
        return SMSSendResult(
            success=True,
            provider="twilio-whatsapp",
            status=str(getattr(message, "status", "") or "queued"),
            message_sid=str(getattr(message, "sid", "") or ""),
        )
    except Exception as exc:  # pragma: no cover - provider/network branch
        logger.warning("Twilio WhatsApp dispatch failed: to=%s error=%s", normalized_to, exc)
        return SMSSendResult(success=False, provider="twilio-whatsapp", error=str(exc)[:500])



class WhatsAppDispatcher:
    """Twilio WhatsApp dispatcher for red/high-risk clinical alerts.

    KVKK/PII guard: WhatsApp body intentionally contains only the patient
    display name, risk level/score and a dashboard instruction. Transcript
    text and self-report content are never sent through WhatsApp.
    """

    channel = "WHATSAPP"

    def dispatch(
        self,
        *,
        doctor,
        patient,
        diary,
        analysis_payload: dict,
    ):
        import time

        from .types import DispatchResult

        doctor_phone = self._resolve_doctor_phone(doctor)
        if not doctor_phone:
            logger.info(
                "WhatsApp skipped (doctor phone missing): doctor=%s diary=%s",
                getattr(doctor, "full_name", "") or getattr(doctor, "username", ""),
                getattr(diary, "id", ""),
            )
            return DispatchResult(channel=self.channel, status="PENDING", sent_at_ts=None)

        body = self._compose(patient=patient, diary=diary, analysis_payload=analysis_payload)
        result = send_whatsapp(doctor_phone, body)
        if not result.success:
            return DispatchResult(channel=self.channel, status="FAILED", sent_at_ts=None, error=result.error)

        # Disabled/demo mode is not a real external delivery; keep DB row pending
        # instead of pretending that production WhatsApp delivery happened.
        if result.provider == "twilio-whatsapp-disabled":
            return DispatchResult(channel=self.channel, status="PENDING", sent_at_ts=None)

        return DispatchResult(channel=self.channel, status="SENT", sent_at_ts=int(time.time()))

    @staticmethod
    def _resolve_doctor_phone(doctor) -> str:
        return (getattr(doctor, "phone", "") or "").strip()

    @staticmethod
    def _compose(*, patient, diary, analysis_payload: dict) -> str:
        risk_level = str(analysis_payload.get("risk_level") or "bilinmiyor").upper()
        risk_score = analysis_payload.get("risk_score")
        patient_label = getattr(patient, "full_name", "") or "Danışan"
        try:
            score_text = f"{float(risk_score):.2f}" if risk_score is not None else "n/a"
        except (TypeError, ValueError):
            score_text = "n/a"

        return (
            f"Hekim+ Kritik Uyarı: {patient_label} için {risk_level} risk sinyali "
            f"oluştu (skor: {score_text}). Detay için doktor panelini kontrol ediniz."
        )
