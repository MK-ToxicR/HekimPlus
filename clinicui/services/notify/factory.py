from __future__ import annotations

from django.conf import settings

from .base import NotificationDispatcher
from .email import EmailDispatcher
from .in_app import InAppDispatcher
from .sms import SMSDispatcher
from .web_push import WebPushDispatcher
from .whatsapp import WhatsAppDispatcher


# Kanal adı → dispatcher sınıfı. Yeni kanal eklemek için yalnız bu map'i
# büyütmek yeterli; pipeline tarafı genişletmeyi otomatik görür.
_DISPATCHER_REGISTRY: dict[str, type] = {
    "IN_APP": InAppDispatcher,
    "EMAIL": EmailDispatcher,
    "WEB_PUSH": WebPushDispatcher,
    "SMS": SMSDispatcher,
    "WHATSAPP": WhatsAppDispatcher,
}


def get_notification_dispatchers() -> list[NotificationDispatcher]:
    """settings.NOTIFICATION_CHANNELS'a göre etkin dispatcher listesi.

    Yanlış konfigürasyona karşı koruma: bilinmeyen kanal atlanır, hiç kanal
    kalmazsa IN_APP varsayılan olarak döner (pipeline her zaman en az bir
    bildirim üretebilsin).
    """
    enabled = list(getattr(settings, "NOTIFICATION_CHANNELS", ["IN_APP"]) or ["IN_APP"])
    out: list[NotificationDispatcher] = []
    for channel in enabled:
        cls = _DISPATCHER_REGISTRY.get(str(channel).upper())
        if cls is not None:
            out.append(cls())
    if not out:
        out.append(InAppDispatcher())
    return out
