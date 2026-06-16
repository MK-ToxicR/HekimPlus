from __future__ import annotations

import logging
from typing import Any

from .types import DispatchResult

logger = logging.getLogger("clinicui.services.notify")


class WebPushDispatcher:
    """PyWebPush + VAPID dispatcher iskeleti (P1-3).

    Şu an noop: VAPID anahtarları, subscriber tablosu ve `pywebpush` paketi
    gelmedi. Bildirim DB'de `PENDING` olarak kalır; subscriber kurulduğunda
    bu sınıfın gövdesi gerçek `webpush(...)` çağrısına çevrilir, sözleşme
    aynı kalır.
    """

    channel = "WEB_PUSH"

    def dispatch(
        self,
        *,
        doctor: Any,
        patient: Any,
        diary: Any,
        analysis_payload: dict,
    ) -> DispatchResult:
        logger.info(
            "WebPush dispatch deferred (noop): doctor=%s diary=%s",
            getattr(doctor, "username", ""),
            getattr(diary, "id", ""),
        )
        return DispatchResult(channel=self.channel, status="PENDING", sent_at_ts=None)
