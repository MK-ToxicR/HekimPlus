from __future__ import annotations

import threading
from typing import Any, Optional

from django.conf import settings

from .types import SentimentLabel, SentimentResult

DEFAULT_SAVASY_MODEL = "savasy/bert-base-turkish-sentiment-cased"
DEFAULT_NEUTRAL_THRESHOLD = 0.55
DEFAULT_MIN_TEXT_CHARS = 6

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


def _label_polarity(label: str) -> SentimentLabel | None:
    value = (label or "").strip().lower()
    if value in {"label_1", "1", "positive", "pozitif", "pos"}:
        return "pozitif"
    if value in {"label_0", "0", "negative", "negatif", "neg"}:
        return "negatif"
    return None


def _normalize_label(label: str, score: float, text: str, neutral_threshold: float) -> SentimentLabel:
    polarity = _label_polarity(label)
    if len((text or "").strip()) < DEFAULT_MIN_TEXT_CHARS:
        return "nötr"
    if polarity is None:
        # Unknown label space: do not force a wrong polarity.
        return "nötr"
    if score < neutral_threshold:
        return "nötr"
    return polarity


class SavasySentimentAnalyzer:
    """
    HF `savasy/bert-base-turkish-sentiment-cased` sarmalayıcısı.
    Model ikili etiket döndürür; uygulama şemasına uygun şekilde nötr eşiği uygulanır.
    """

    provider = "savasy"
    model_id = getattr(settings, "SAVASY_MODEL_ID", DEFAULT_SAVASY_MODEL)
    neutral_threshold = float(getattr(settings, "SAVASY_NEUTRAL_THRESHOLD", DEFAULT_NEUTRAL_THRESHOLD))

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
            result = fallback.analyze(text)
            err = _pipeline_error or "pipeline unavailable"
            return SentimentResult(
                label=result.label,
                confidence=result.confidence,
                raw_label=result.raw_label + f"|fallback:{err[:80]}",
                provider=f"{self.provider}+mock_fallback",
                model_id=result.model_id,
            )

        try:
            raw = pipe(text[:2048], truncation=True, return_all_scores=True)
            raw_label, score = _pick_best_score(raw)
        except TypeError:
            out = pipe(text[:2048], truncation=True)
            raw_label, score = _pick_best_score(out)

        label = _normalize_label(raw_label, score, text, self.neutral_threshold)
        return SentimentResult(
            label=label,
            confidence=round(min(1.0, max(0.0, score)), 4),
            raw_label=raw_label,
            provider=self.provider,
            model_id=self.model_id,
        )
