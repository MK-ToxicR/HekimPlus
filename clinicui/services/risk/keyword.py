from __future__ import annotations

import re
import unicodedata
from typing import List

from .types import RiskAnalysisPayload


# AI ekibi gerçek modeli takana kadar pipeline'ı düşürmeyen kural tabanlı
# baseline. Sembolik etiketler (`emotion_label`, `risk_level`) ve 0–1 skor
# uzayı sözleşmeye sabit; AI modeli bu şemayı aynen döndürmek zorunda.
HIGH_RISK_KEYWORDS = [
    'kendime zarar', 'kendime zarar vereceğim', 'intihar', 'öldürmek istiyorum', 'olmek istiyorum',
    'ölmek istiyorum', 'canıma kıymak', 'canıma kıyacağım', 'canima kiyacagim',
    'yasamak istemiyorum', 'yaşamak istemiyorum', 'kendimi öldüreceğim', 'kendimi oldurecegim',
    'kendimi kesmek', 'kendimi kesip öldüreceğim', 'kendimi kesip oldurecegim',
    'bu hayata son vereceğim', 'bu hayata son verecegim', 'suicide', 'kill myself',
]
MEDIUM_RISK_KEYWORDS = [
    'umutsuzum', 'değersizim', 'degersizim', 'boşlukta hissediyorum', 'boslukta hissediyorum',
    'yalnızım', 'yalnizim', 'her şey anlamsız', 'her sey anlamsiz', 'çok kötüyüm', 'cok kotuyum',
]
DISTRESS_KEYWORDS = [
    'mutsuzum', 'üzgünüm', 'uzgunum', 'kaygılıyım', 'kaygiliyim', 'anksiyete', 'panik',
    'yalnızım', 'yalnizim', 'tükendim', 'tukendim', 'bitkinim', 'ağlamak istiyorum',
    'aglamak istiyorum', 'değersiz', 'degersiz', 'umutsuz', 'uyuyamadım', 'uyuyamadim'
]
POSITIVE_KEYWORDS = ['mutluyum', 'iyi hissediyorum', 'umutluyum', 'rahatım', 'rahatim', 'güvendeyim', 'guvendeyim']


def _normalize_text(text: str | None) -> str:
    normalized = unicodedata.normalize('NFKD', (text or '').casefold())
    ascii_text = ''.join(ch for ch in normalized if not unicodedata.combining(ch))
    return re.sub(r'\s+', ' ', ascii_text).strip()


def _match_keywords(text: str | None, keywords: List[str]) -> List[str]:
    norm = _normalize_text(text)
    return [kw for kw in keywords if _normalize_text(kw) in norm]


def _compute_sentiment(text: str | None) -> dict:
    norm = _normalize_text(text)
    pos_hits = sum(1 for kw in POSITIVE_KEYWORDS if _normalize_text(kw) in norm)
    high_hits = sum(1 for kw in HIGH_RISK_KEYWORDS if _normalize_text(kw) in norm)
    med_hits = sum(1 for kw in MEDIUM_RISK_KEYWORDS if _normalize_text(kw) in norm)
    distress_hits = sum(1 for kw in DISTRESS_KEYWORDS if _normalize_text(kw) in norm)
    compound = max(-1.0, min(1.0, 0.22 * pos_hits - 0.38 * high_hits - 0.22 * med_hits - 0.16 * distress_hits))
    pos = max(0.0, compound)
    neg = max(0.0, -compound)
    neu = max(0.0, 1.0 - pos - neg)
    return {'neg': round(neg, 3), 'neu': round(neu, 3), 'pos': round(pos, 3), 'compound': round(compound, 4)}


class KeywordRiskAnalyzer:
    """Kural tabanlı baseline. AI yokken default; AI patlarsa el-ile fallback için kullanılır."""

    provider = "keyword"
    model_id = ""

    def assess(
        self,
        text: str | None,
        *,
        stress: int = 0,
        sleep: str = "",
        ai_label: str = "",
        ai_crisis_hint: bool = False,
    ) -> RiskAnalysisPayload:
        high = _match_keywords(text, HIGH_RISK_KEYWORDS)
        medium = _match_keywords(text, MEDIUM_RISK_KEYWORDS)
        distress = _match_keywords(text, DISTRESS_KEYWORDS)
        sentiment = _compute_sentiment(text)
        sleep_norm = _normalize_text(sleep)
        poor_sleep = sleep_norm in {'cok dusuk', 'çok düşük', 'dusuk', 'az'}
        negative_signal = max(0.0, -sentiment['compound'])

        score = 0.12 + min(max(stress, 0), 10) * 0.055
        score += min(0.18, len(distress) * 0.05)
        score += min(0.16, len(medium) * 0.08)
        if poor_sleep:
            score += 0.08
        if (ai_label or '').lower() in {'negative', 'distressed', 'negatif'}:
            score += 0.1
        if ai_crisis_hint:
            score += 0.18
        score += negative_signal * 0.18

        if high or ai_crisis_hint:
            risk_level = 'HIGH'
            risk_score = max(0.86, min(0.99, score + 0.2))
        elif medium or stress >= 7 or negative_signal >= 0.45:
            risk_level = 'MEDIUM'
            risk_score = max(0.55, min(0.82, score))
        else:
            risk_level = 'LOW'
            risk_score = max(0.12, min(0.49, score))

        emotion_label = 'neutral'
        if risk_level == 'HIGH':
            emotion_label = 'distressed'
        elif sentiment['compound'] <= -0.28 or stress >= 6:
            emotion_label = 'negative'
        elif sentiment['compound'] >= 0.3 and stress <= 3:
            emotion_label = 'positive'

        return RiskAnalysisPayload(
            emotion_label=emotion_label,
            risk_level=risk_level,  # type: ignore[typeddict-item]
            risk_score=round(risk_score, 2),
            key_phrases_payload={
                'matched_high_keywords': high,
                'matched_medium_keywords': medium,
                'matched_distress_keywords': distress,
                'sentiment': sentiment,
                'inputs': {
                    'stress': stress,
                    'sleep': sleep,
                    'ai_label': ai_label,
                    'ai_crisis_hint': bool(ai_crisis_hint),
                },
            },
            provider=self.provider,
            model_id=self.model_id,
        )
