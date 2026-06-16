from __future__ import annotations

from typing import Any, Dict, Literal, TypedDict


# Risk seviyesi sembolik etiketler. AnalysisResult.RISK_CHOICES ile aynı uzay;
# NONE pipeline tarafından üretilmez (varsayılan AnalysisResult.RISK_LOW).
RiskLevel = Literal["LOW", "MEDIUM", "HIGH"]


class RiskAnalysisPayload(TypedDict):
    """Risk analizi backend'inin pipeline'a döndürdüğü sözleşme.

    TypedDict tercihi: mevcut `storage.py`/dispatcher tarafı dict-based; TypedDict
    runtime'da dict'tir, mevcut `.get(...)` çağrıları kırılmaz. AI ekibi (Ali Anıl)
    teslim ettiği modülde de bu şemayı aynen döndürür — sözleşme dokümanı:
    `docs/risk_analyzer_contract.md`.

    Alanlar:
      emotion_label: "neutral" | "positive" | "negative" | "distressed" gibi serbest etiket
      risk_level: LOW/MEDIUM/HIGH — bildirim eşiği (RISK_ALERT_THRESHOLDS) ile uyumlu
      risk_score: 0.0–1.0 aralığında float; eşik karşılaştırması burada yapılır
      key_phrases_payload: backend-spesifik debug/audit JSON (anahtar kelimeler,
        sentiment, model çıktıları); UI doktorun "neden" sorusunu yanıtlamak için
        kullanır — şema dondurulmadı, backend'in genişletmesine açık
      provider: "keyword" | "ai:<model-slug>" | "ai+keyword_fallback" — AnalysisResult.source
        alanına yazılır, hangi backend ürettiği audit izinde belli olur
      model_id: AI model dosyası/versiyon işareti (örn. "bert-tr-hekim-v1");
        keyword için boş string
    """

    emotion_label: str
    risk_level: RiskLevel
    risk_score: float
    key_phrases_payload: Dict[str, Any]
    provider: str
    model_id: str
