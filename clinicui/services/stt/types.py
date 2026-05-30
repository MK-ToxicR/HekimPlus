from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class STTResult:
    """STT çıktısı için standart sözleşme.

    text: transcript (boş string → STT atlanmıştır, mevcut transcript_text kalır)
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
