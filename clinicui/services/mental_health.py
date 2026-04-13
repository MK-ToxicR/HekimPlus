from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict

from .sentiment.factory import get_sentiment_analyzer
from .sentiment.mock import (
    detect_crisis_keywords,
    detect_deescalation_context,
    detect_ongoing_risk_context,
)
from .sentiment.types import SentimentResult


@dataclass
class MentalHealthTurn:
    reply: str
    sentiment: SentimentResult
    crisis_hint: bool
    meta: Dict[str, Any]


def _reply_for_sentiment(text: str, s: SentimentResult, crisis: bool) -> str:
    normalized = (text or "").casefold()
    if crisis:
        return (
            "Paylaştığınız ifadeler ciddi sıkıntı işareti taşıyabilir. "
            "Lütfen yalnız kalmayın: Türkiye’de acil durum için 112, "
            "Aile ve Sosyal Hizmetler Bakanlığı’nın 183 Sosyal Destek Hattı ve "
            "ruhsal sıkıntı için 182 gibi hatlardan yardım alabilirsiniz. "
            "Güvendiğiniz bir yakınınızla veya hekiminizle hemen iletişime geçmeniz önemlidir. "
            "Bu sohbet tıbbi tanı veya acil müdahale yerine geçmez."
        )
    if s.label == "negatif":
        if "uyku" in normalized:
            return (
                "Bunun seni zorladığını duyuyorum. Uyku bozulduğunda gün içi yük daha ağır gelebilir. "
                "Bugün seni biraz rahatlatabilecek tek bir küçük adımı seçmek ister misin? "
                "Bu sohbet destek amaçlıdır; tanı koymaz."
            )
        return (
            "Duygularını paylaştığın için teşekkür ederim; zorlandığını duyuyorum. "
            "Bugün seni biraz rahatlatan tek bir şeyi düşünmek ister misin? "
            "Kısa bir mola, nefes egzersizi veya güvendiğin biriyle kısa bir konuşma bazen iyi gelebilir. "
            "Bu sohbet destek amaçlıdır; tanı koymaz."
        )
    if s.label == "pozitif":
        return (
            "Olumlu duygu sinyalleri görüyorum. Bunu duymak güzel. "
            "İstersen bunu koruyan bir şeyi not edebiliriz: bugün sana iyi gelen tek şey neydi? "
            "Bu yanıtlar destek amaçlıdır; tıbbi tavsiye niteliği taşımaz."
        )
    return (
        "Anladım. Dengede bir gün geçiriyor gibi görünüyorsun. "
        "İstersen bugün seni biraz zorlayan ya da iyi hissettiren tek bir detayı paylaşabilirsin; "
        "böylece daha uygun bilgilendirici öneriler sunabilirim. Bu sohbet tanı koymaz."
    )


def process_user_message(text: str) -> MentalHealthTurn:
    text = (text or "").strip()
    crisis_raw = detect_crisis_keywords(text)
    deescalated = detect_deescalation_context(text)
    ongoing_risk = detect_ongoing_risk_context(text)
    crisis = bool(crisis_raw and not (deescalated and not ongoing_risk))
    analyzer = get_sentiment_analyzer()
    sentiment = analyzer.analyze(text if text else " ")

    if crisis and sentiment.label != "negatif":
        sentiment = SentimentResult(
            label="negatif",
            confidence=0.99,
            raw_label="CRISIS_OVERRIDE_NEGATIF",
            provider=sentiment.provider,
            model_id=sentiment.model_id,
        )

    reply = _reply_for_sentiment(text, sentiment, crisis)
    return MentalHealthTurn(
        reply=reply,
        sentiment=sentiment,
        crisis_hint=crisis,
        meta={"disclaimer_tr": "Bu asistan tıbbi tanı/tedavi önermez; acil durumda 112’yi arayın."},
    )
