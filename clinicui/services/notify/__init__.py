"""Bildirim dispatcher servisi (FR-8).

Pipeline her etkin kanal için bir dispatcher çağırır. IN_APP varsayılan;
EMAIL ve WEB_PUSH şu an noop iskelet — gerçek gönderim P1-3'te eklenecek.
Dispatcher protokolü genişletmeye açık (yeni kanal eklemek için yalnız
yeni dosya + factory mapping yeter).
"""
from .factory import get_notification_dispatchers
from .types import DispatchResult

__all__ = ["DispatchResult", "get_notification_dispatchers"]
