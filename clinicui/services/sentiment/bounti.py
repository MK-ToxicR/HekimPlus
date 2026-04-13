from __future__ import annotations

import threading
from typing import Any, Optional

from django.conf import settings

from .types import SentimentLabel, SentimentResult

# Hugging Face `akoksal/bounti` — BERTurk üzerine ince ayar (BounTi çalışması)
DEFAULT_BOUNTI_MODEL = "akoksal/bounti"

_lock = threading.Lock()
_pipeline: Any = None
_pipeline_error: Optional[str] = None


def _pick_best_score(raw: Any) -> tuple[str, float]:
    payload = raw
    if isinstance(payload, list) and payload:
        payload = payload[0]
    if isinstance(payload, dict):
        return str(payload.get("label", "")), float(payload.get("score", 0.0))
    if isinstance(payload, list) and payload and isinstance(payload[0], dict):
        best = max(payload, key=lambda x: float(x.get("score", 0.0)))
        return str(best.get("label", "")), float(best.get("score", 0.0))
    return "", 0.0


def _normalize_hf_label(label: str) -> SentimentLabel:
    u = (label or "").lower()
    if any(x in u for x in ("positive", "pozitif", "pos", "label_2")) and "neg" not in u:
        return "pozitif"
    if any(x in u for x in ("neutral", "nötr", "notr", "neut", "label_1")):
        return "nötr"
    if any(x in u for x in ("negative", "negatif", "neg", "label_0")):
        return "negatif"
    return "nötr"


class BountiSentimentAnalyzer:
    """transformers `pipeline('sentiment-analysis', model='akoksal/bounti')` sarmalayıcısı."""

    provider = "bounti"
    model_id = getattr(settings, "BOUNTI_MODEL_ID", DEFAULT_BOUNTI_MODEL)

    def _get_pipeline(self):
        global _pipeline, _pipeline_error
        if _pipeline is not None:
            return _pipeline
        with _lock:
            if _pipeline is not None:
                return _pipeline
            try:
                from transformers import pipeline  # type: ignore
            except Exception as e:  # pragma: no cover
                _pipeline_error = f"transformers import: {e}"
                return None
            try:
                _pipeline = pipeline(
                    "sentiment-analysis",
                    model=self.model_id,
                    tokenizer=self.model_id,
                )
            except Exception as e:  # pragma: no cover
                _pipeline_error = f"pipeline init: {e}"
                return None
        return _pipeline

    def analyze(self, text: str) -> SentimentResult:
        pipe = self._get_pipeline()
        if pipe is None:
            from .mock import MockSentimentAnalyzer

            fallback = MockSentimentAnalyzer()
            r = fallback.analyze(text)
            err = _pipeline_error or "pipeline unavailable"
            return SentimentResult(
                label=r.label,
                confidence=r.confidence,
                raw_label=r.raw_label + f"|fallback:{err[:80]}",
                provider=f"{self.provider}+mock_fallback",
                model_id=r.model_id,
            )
        try:
            raw = pipe(text[:2048], truncation=True, return_all_scores=True)
            label_raw, score = _pick_best_score(raw)
        except TypeError:
            out = pipe(text[:2048], truncation=True)
            label_raw, score = _pick_best_score(out)
        label = _normalize_hf_label(label_raw)
        return SentimentResult(
            label=label,
            confidence=round(min(1.0, max(0.0, score)), 4),
            raw_label=label_raw,
            provider=self.provider,
            model_id=self.model_id,
        )
