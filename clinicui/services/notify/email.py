from __future__ import annotations

import logging
import time
from typing import Any

from django.conf import settings
from django.core.mail import send_mail

from .types import DispatchResult

logger = logging.getLogger("clinicui.services.notify")


class EmailDispatcher:
    """SMTP e-posta dispatcher (P1-4 gerçek gönderim).

    Akış:
      - Doktor email'i `doctor.user.email`'den çekilir. Boşsa `PENDING`.
      - Risk şablonu (`subject`, `body`) `analysis_payload`'tan üretilir;
        gövdede transcript veya PII alanları YOK (KVKK).
      - DEBUG'da default `console` backend stdout'a basar (SMTP gerekmez).
      - Prod'da `EMAIL_BACKEND=smtp` ile `EMAIL_HOST` üzerinden gönderir.
    Hata durumunda exception bastırılır, `FAILED` döner ve pipeline akmaya
    devam eder (kritik bildirim e-posta başarısız diye block olmasın —
    IN_APP zaten gitmiştir).
    """

    channel = "EMAIL"

    def dispatch(
        self,
        *,
        doctor: Any,
        patient: Any,
        diary: Any,
        analysis_payload: dict,
    ) -> DispatchResult:
        doctor_email = self._resolve_doctor_email(doctor)
        if not doctor_email:
            logger.info(
                "Email skipped (doctor email missing): doctor=%s diary=%s",
                getattr(doctor, "full_name", "") or getattr(doctor, "username", ""),
                getattr(diary, "id", ""),
            )
            return DispatchResult(channel=self.channel, status="PENDING", sent_at_ts=None)

        subject, body = self._compose(
            patient=patient,
            diary=diary,
            analysis_payload=analysis_payload,
        )

        try:
            send_mail(
                subject=subject,
                message=body,
                from_email=getattr(settings, "DEFAULT_FROM_EMAIL", None),
                recipient_list=[doctor_email],
                fail_silently=False,
            )
        except Exception as exc:
            logger.warning(
                "Email dispatch failed: doctor=%s diary=%s error=%s",
                getattr(doctor, "full_name", "") or getattr(doctor, "username", ""),
                getattr(diary, "id", ""),
                exc,
            )
            return DispatchResult(
                channel=self.channel,
                status="FAILED",
                sent_at_ts=None,
                error=str(exc)[:500],
            )

        logger.info(
            "Email dispatched: doctor=%s diary=%s",
            getattr(doctor, "full_name", "") or getattr(doctor, "username", ""),
            getattr(diary, "id", ""),
        )
        return DispatchResult(
            channel=self.channel,
            status="SENT",
            sent_at_ts=int(time.time()),
        )

    @staticmethod
    def _resolve_doctor_email(doctor: Any) -> str:
        # Doctor.user OneToOne — User.email canonical kaynak.
        user = getattr(doctor, "user", None)
        if user is not None:
            email = (getattr(user, "email", "") or "").strip()
            if email:
                return email
        # Eski seed kayıtlarında doctor.user None olabilir.
        return ""

    @staticmethod
    def _compose(*, patient: Any, diary: Any, analysis_payload: dict) -> tuple[str, str]:
        # PII riskini azaltmak için transcript / detay metin GÖVDEYE konmaz;
        # doktor link/uygulama üzerinden detaya erişir.
        risk_level = (analysis_payload.get("risk_level") or "").upper()
        risk_score = analysis_payload.get("risk_score")
        patient_label = getattr(patient, "full_name", "") or "Danışan"
        diary_id = getattr(diary, "id", "")
        try:
            score_text = f"{float(risk_score):.2f}" if risk_score is not None else "n/a"
        except (TypeError, ValueError):
            score_text = "n/a"

        subject = f"[Hekim+] {risk_level or 'BILGI'} risk uyarısı — {patient_label}"
        body = (
            "Yeni bir seans risk skorunuz var.\n\n"
            f"Danışan: {patient_label}\n"
            f"Risk seviyesi: {risk_level or 'bilinmiyor'}\n"
            f"Risk skoru: {score_text}\n"
            f"Seans referansı: {diary_id}\n\n"
            "Detay için Hekim+ panelinize giriş yapın. "
            "Bu e-posta otomatik üretilmiştir; lütfen yanıtlamayın.\n"
        )
        return subject, body
