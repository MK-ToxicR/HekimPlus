from __future__ import annotations

from typing import Protocol

from .types import RiskAnalysisPayload


class RiskAnalyzer(Protocol):
    """Risk analizi backend protokolü (FR-5, M-8).

    AI ekibi (Ali Anıl) yeni bir model (BERTurk variant'ı, RAG, vb.) eklerken
    bu arayüzü uygular; pipeline (`run_analysis_for_entry`) yalnız `assess(...)`
    çağırır ve dönüş şemasını DB'ye yazar. STT/sentiment factory'leriyle aynı
    pattern (hot-swap, env-driven).

    Sözleşme detayları: `docs/risk_analyzer_contract.md`.
    """

    # AnalysisResult.source alanına yazılır; audit izinde hangi backend'in
    # ürettiğini görmek için kullanılır. Değer kuralı: "keyword" |
    # "ai:<model-slug>" | "ai+keyword_fallback" gibi.
    provider: str

    # AI model dosyası/versiyonu (örn. "bert-tr-hekim-v1"). Keyword için boş.
    # Pipeline log'larına yazılır; ileride DiaryEntry.ai_model_id'ye persist
    # edilebilir (P1-5 latency persist iş kalemiyle birlikte).
    model_id: str

    def assess(
        self,
        text: str | None,
        *,
        stress: int = 0,
        sleep: str = "",
        ai_label: str = "",
        ai_crisis_hint: bool = False,
    ) -> RiskAnalysisPayload: ...
