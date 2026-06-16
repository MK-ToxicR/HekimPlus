from __future__ import annotations

import time
from typing import Any

from .types import DispatchResult


class InAppDispatcher:
    """In-app feed dispatcher.

    DB satırı pipeline tarafından zaten yazılıyor; ek bir side-effect yok.
    `SENT` durumu doktor dropdown'ında okunmamış olarak görünmesini sağlar.
    """

    channel = "IN_APP"

    def dispatch(
        self,
        *,
        doctor: Any,
        patient: Any,
        diary: Any,
        analysis_payload: dict,
    ) -> DispatchResult:
        return DispatchResult(
            channel=self.channel,
            status="SENT",
            sent_at_ts=int(time.time()),
        )
