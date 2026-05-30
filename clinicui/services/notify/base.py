from __future__ import annotations

from typing import Any, Protocol

from .types import DispatchResult


class NotificationDispatcher(Protocol):
    """Kanal başına bildirim dispatcher protokolü.

    Pipeline her etkin dispatcher için `dispatch(...)` çağırır ve kanal
    başına bir Notification satırı persist eder. Dispatcher gerçek
    side-effect'inden (SMTP, web push…) bağımsız olarak yalnız sonuç
    durumunu döndürür — DB ve audit izinin sahibi pipeline kalır.
    """

    channel: str

    def dispatch(
        self,
        *,
        doctor: Any,
        patient: Any,
        diary: Any,
        analysis_payload: dict,
    ) -> DispatchResult: ...
