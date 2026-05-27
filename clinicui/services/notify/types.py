from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class DispatchResult:
    """Dispatcher çıktısı.

    status: PENDING (gönderim ertelendi) | SENT (kanal teslim etti) | FAILED.
    Pipeline buna göre Notification satırının status/sent_at alanlarını set eder.
    error mesajı debug için tutulur; UI'da gösterilmez.
    """

    channel: str
    status: str
    sent_at_ts: Optional[int] = None
    error: str = ""
