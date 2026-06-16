from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

# BounTi / BERTurk tabanlı 3-sınıf duygu uzayı ile uyumlu anahtarlar
SentimentLabel = Literal["pozitif", "nötr", "negatif"]


@dataclass(frozen=True)
class SentimentResult:
    """Standart duygu çıktısı — HF pipeline veya mock üzerinden üretilir."""

    label: SentimentLabel
    confidence: float
    raw_label: str
    provider: str
    model_id: str
