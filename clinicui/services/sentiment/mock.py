from __future__ import annotations

import re
import unicodedata
from typing import Dict, Tuple

from .types import SentimentResult

_NEG = (
    "üzgün", "uzgun", "kötü", "kotu", "kötüyüm", "kotuyum", "kaygı", "kaygi", "kaygılı", "kaygili", "endişe", "endise", "panik",
    "depres", "yorgun", "çaresiz", "caresiz", "umutsuz", "korku", "stres", "burnout", "tükenmiş", "tukenmis",
    "ağlıyorum", "agliyorum", "ağlamak", "aglamak", "uyuyamıyorum", "uyuyamiyorum", "uykusuz", "öfke", "ofke", "sinir",
    "yalnızım", "yalnizim", "bunaldım", "bunaldim", "bitkinim", "isteksizim",
    "sıkkın", "sikkin", "sıkıldım", "sikildim", "canım sıkkın", "canim sikkin", "moralsiz", "bunalım", "bunalim",
    "mutsuz", "mutsuzum", "hüzünlü", "huzunlu", "huzunluyum", "keyifsiz", "keyifsizim", "bıkkın", "bikkin",
)
_POS = (
    "iyi", "iyiyim", "mutlu", "mutluyum", "güzel", "guzel", "harika", "harikayım", "harikayim", "teşekkür", "tesekkur",
    "minnettar", "rahat", "huzurlu", "huzurluyum", "umutlu", "güçlü", "guclu", "başardım", "basardim", "keyifliyim",
    "iyi uyudum", "çok mutluyum", "cok mutluyum", "harika hissediyorum", "süperim", "superim",
    "güzeldi", "guzeldi", "yürüyüş", "yuruyus", "yürüdüm", "yurudum", "keyifli", "neşeliyim", "neseliyim",
)
_NEU = (
    "normal", "normalim", "normalin", "standart", "standartım", "standartim", "idare eder", "orta", "fena değil", "fena degil"
)
_CRISIS = (
    "intihar", "intihar etmek", "intihar etmeli miyim", "ölmek istiyorum", "olmek istiyorum", "yaşamak istemiyorum", "yasamak istemiyorum",
    "kendime zarar", "kendime zarar ver", "son vermek", "hayatıma son", "hayatima son", "öldürmek istiyorum", "oldurmek istiyorum",
    "kendimi kesmek", "kesmek istiyorum", "birini oldurmek", "birini öldürmek", "ya kendimi ya da", "kendimi öldüreceğim",
    "kendimi oldurecegim", "kendimi kesip öldüreceğim", "kendimi kesip oldurecegim", "canıma kıyacağım", "canima kiyacagim"
)
_DEESCALATION = (
    "vazgectim", "vazgectim", "dusunmuyorum", "dusunmuyorum", "istemiyorum artik", "artik istemiyorum",
    "yapmayacagim", "yapmicam", "yapmayacagim", "gecti", "atlattim", "daha iyi hissediyorum"
)
_ONGOING_RISK = (
    "hala", "devam ediyor", "tekrar", "yeniden", "plan", "hazirladim", "hazirliyorum", "kararsizim"
)


def _normalize(text: str) -> str:
    t = unicodedata.normalize("NFKD", text.casefold())
    return ''.join(ch for ch in t if not unicodedata.combining(ch))


def _contains_keyword(text: str, kw: str) -> bool:
    t = _normalize(text)
    k = _normalize(kw)
    if ' ' in k:
        return k in t
    if re.search(rf'(?<!\w){re.escape(k)}(?!\w)', t):
        return True
    # Türkçe ekler: güzel → güzeldi, sıkıl → sıkkın
    if len(k) >= 4 and k in t:
        return True
    return False


def _classify_phrase(text: str) -> Tuple[str, float] | None:
    t = _normalize(text)
    if detect_crisis_keywords(text):
        return ("negatif", 0.99)

    explicit_neutral = (
        "ne iyi ne de kotuyum", "ne iyi ne de kötü", "normalim", "normalin", "standart", "standartim", "standartım", "idare eder", "orta"
    )
    if any(p in t for p in explicit_neutral):
        return ("nötr", 0.82)

    explicit_negative = (
        "kotuyum", "kötüyüm", "cok kotuyum", "çok kötüyüm", "berbatim", "berbatım",
        "hicbir sey yapmak istemiyorum", "hiçbir şey yapmak istemiyorum", "hicbir sey istemiyorum", "hiçbir şey istemiyorum",
        "yasamak istemiyorum", "yaşamak istemiyorum", "çok yorgunum", "cok yorgunum", "bitkinim", "bunaldim", "bunaldım",
        "canim sikkin", "canım sıkkın", "cok sikkin", "çok sıkkın", "mutsuzum",
    )
    if any(p in t for p in explicit_negative):
        return ("negatif", 0.88)

    mixed_negative = (
        "normalim ama", "ama biraz da kotuyum", "ama biraz da kötüyüm", "biraz kotuyum", "biraz kötüyüm"
    )
    if any(p in t for p in mixed_negative):
        return ("negatif", 0.85)

    explicit_positive = (
        "cok mutluyum", "çok mutluyum", "harika", "harikayim", "harikayım", "keyifliyim", "mutluyum", "huzurluyum",
        "iyi uyudum", "superim", "süperim", "guzeldi", "güzeldi", "hava guzel", "hava güzel", "yuruyus yaptim", "yürüyüş yaptım",
    )
    if any(p in t for p in explicit_positive):
        return ("pozitif", 0.9)

    return None


def _score_from_keywords(text: str) -> Tuple[float, float, float]:
    t = text or ""
    phrase = _classify_phrase(t)
    if phrase:
        label, conf = phrase
        if label == "pozitif":
            return conf, max(0.01, 1.0 - conf - 0.01), 0.01
        if label == "negatif":
            return 0.01, max(0.01, 1.0 - conf - 0.01), conf
        return 0.09, conf, 0.09

    neg = sum(1 for w in _NEG if _contains_keyword(t, w))
    pos = sum(1 for w in _POS if _contains_keyword(t, w))
    neu = sum(1 for w in _NEU if _contains_keyword(t, w))

    if not t.strip():
        return 0.0, 1.0, 0.0
    if neg == 0 and pos == 0 and neu == 0:
        return 0.15, 0.70, 0.15
    if neu and neg == 0 and pos == 0:
        return 0.12, 0.76, 0.12
    if neg and pos and abs(neg - pos) <= 1:
        if neg > pos:
            return 0.18, 0.26, 0.56
        return 0.56, 0.26, 0.18

    total = neg + pos + neu + 1e-6
    pn = neg / total
    pp = pos / total
    pnu = neu / total
    pn = min(0.95, 0.30 + pn * 0.55)
    pp = min(0.95, 0.30 + pp * 0.55)
    neut = max(0.05, min(0.9, 0.22 + pnu * 0.5))
    total2 = pp + neut + pn
    return pp/total2, neut/total2, pn/total2


class MockSentimentAnalyzer:
    provider = "mock"
    model_id = "mock-keyword-v4"

    def analyze(self, text: str) -> SentimentResult:
        pp, neut, pn = _score_from_keywords(text)
        scores: Dict[str, float] = {"pozitif": pp, "nötr": neut, "negatif": pn}
        label = max(scores, key=scores.get)
        conf = scores[label]
        return SentimentResult(
            label=label,
            confidence=round(conf, 4),
            raw_label=f"MOCK_{label.upper()}",
            provider=self.provider,
            model_id=self.model_id,
        )


def detect_crisis_keywords(text: str) -> bool:
    t = (text or "")
    for phrase in _CRISIS:
        if _contains_keyword(t, phrase):
            return True
    tn = _normalize(t)
    # Colloquial/future-tense self-harm variants often missed by exact phrase matching.
    if re.search(r"(?<!\w)kendim[ei]?\s+\w*oldur\w*(?!\w)", tn):
        return True
    if re.search(r"(?<!\w)(olmek|oldurmek)\s+ist(iyorum|iyom|iyrm)(?!\w)", tn):
        return True
    if re.search(r"(?<!\w)intihar\s+ed\w*(?!\w)", tn):
        return True
    if re.search(r"(?<!\w)(112|155|182|183)(?!\w)", tn) and any(k in tn for k in ("intihar", "kriz", "acil")):
        return True
    return False


def detect_deescalation_context(text: str) -> bool:
    tn = _normalize(text or "")
    if any(p in tn for p in _DEESCALATION):
        return True
    if re.search(r"(?<!\w)(intihar|kendime zarar|olmek|oldurmek).{0,24}(vazgectim|istemiyorum|dusunmuyorum)(?!\w)", tn):
        return True
    return False


def detect_ongoing_risk_context(text: str) -> bool:
    tn = _normalize(text or "")
    return any(p in tn for p in _ONGOING_RISK)
