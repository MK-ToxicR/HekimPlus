from __future__ import annotations

from django.conf import settings

from .ai import AIRiskAnalyzer
from .base import RiskAnalyzer
from .keyword import KeywordRiskAnalyzer


def get_risk_analyzer() -> RiskAnalyzer:
    """RISK_BACKEND env'ine göre risk analyzer seçer.

    Kabul edilen değerler:
      - `keyword` (default): kural tabanlı baseline (`KeywordRiskAnalyzer`)
      - `ai`: AI ekibinin teslim ettiği adapter (`AIRiskAnalyzer`); modül
        yoksa pipeline runtime'da RuntimeError ile ERROR durumuna düşer
        — bilinçli fail-fast (hybrid mod tanımsız).

    STT/sentiment factory'leriyle aynı pattern; yeni provider eklemek için
    yalnız bu fonksiyona branch eklenir, pipeline çağrı tarafı değişmez.
    """
    backend = str(getattr(settings, "RISK_BACKEND", "keyword") or "keyword").lower()
    if backend == "ai":
        return AIRiskAnalyzer()
    return KeywordRiskAnalyzer()
