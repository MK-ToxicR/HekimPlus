from __future__ import annotations

from django.conf import settings

from .base import SentimentAnalyzer
from .bounti import BountiSentimentAnalyzer
from .mock import MockSentimentAnalyzer
from .savasy import SavasySentimentAnalyzer


def get_sentiment_analyzer() -> SentimentAnalyzer:
    """
    MENTAL_HEALTH_SENTIMENT_BACKEND:
      - mock: anahtar kelime tabanlı demo/fallback backend
      - bounti: HF `akoksal/bounti` (transformers + model indirme gerekir)
      - savasy: HF `savasy/bert-base-turkish-sentiment-cased` (ikili etiket + nötr eşiği)

    Not:
      `mock` seçimi kalıcılığı etkilemez; sonuçlar yine DB-backed akışa kaydedilir.
    """
    backend = getattr(settings, "MENTAL_HEALTH_SENTIMENT_BACKEND", "mock")
    if backend == "savasy":
        return SavasySentimentAnalyzer()
    if backend == "bounti":
        return BountiSentimentAnalyzer()
    return MockSentimentAnalyzer()
