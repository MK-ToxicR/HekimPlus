from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class STTResult:
    """STT çıktısı için standart sözleşme.

    text: transcript; boş string `stt_status_from_result(...)` ile mock/fallback
        degradasyonundan veya gerçek backend'in boş konuşma sonucundan ayrılır.
    duration_s: ses uzunluğu; 0 ise bilgi yok
    latency_ms: STT çağrısı süresi (M-4 SLA ölçümünde kullanılır)
    provider/model_id: hangi backend hangi variant ile döndürdüğünü işaretler
    """

    text: str
    language: str
    duration_s: float
    latency_ms: int
    provider: str
    model_id: str


def is_degraded_provider(provider: str) -> bool:
    """Mock/fallback provider etiketlerini tek yerde sınıflandır."""
    provider = (provider or "").strip().lower()
    if provider == "mock":
        return True
    return "+" in provider and provider.rsplit("+", 1)[-1].endswith("_fallback")


def stt_status_from_result(result: STTResult) -> str:
    """API/pipeline görünürlüğü için standart STT sağlık durumu.

    Durumlar:
      - ok: transcript dolu ve gerçek provider/fallback yok
      - degraded: mock veya faster-whisper fallback devrede
      - empty: gerçek provider çalıştı ama transcript üretmedi
    """
    if is_degraded_provider(result.provider):
        return "degraded"
    if not result.text:
        return "empty"
    return "ok"
