from __future__ import annotations

import threading
from pathlib import Path
from typing import Any, List, Optional

from django.conf import settings

from .types import SentimentLabel, SentimentResult

DEFAULT_SAVASY_MODEL = "savasy/bert-base-turkish-sentiment-cased"
DEFAULT_NEUTRAL_THRESHOLD = 0.55
DEFAULT_MIN_TEXT_CHARS = 6

_lock = threading.Lock()
_pipeline: Any = None
_pipeline_error: Optional[str] = None
_loaded_model_id: Optional[str] = None


def _pick_best_score(raw: Any) -> tuple[str, float]:
    payload = raw
    if isinstance(payload, list) and payload and isinstance(payload[0], list):
        payload = payload[0]
    if isinstance(payload, list) and payload and isinstance(payload[0], dict):
        best = max(payload, key=lambda x: float(x.get("score", 0.0)))
        return str(best.get("label", "")), float(best.get("score", 0.0))
    if isinstance(payload, dict):
        return str(payload.get("label", "")), float(payload.get("score", 0.0))
    if isinstance(payload, list) and payload and isinstance(payload[0], dict):
        best = max(payload, key=lambda x: float(x.get("score", 0.0)))
        return str(best.get("label", "")), float(best.get("score", 0.0))
    return "", 0.0


def _label_polarity(label: str) -> SentimentLabel | None:
    value = (label or "").strip().lower()
    if value in {"label_2", "2", "positive", "pozitif", "pos"}:
        return "pozitif"
    if value in {"label_0", "0", "negative", "negatif", "neg"}:
        return "negatif"
    if value in {"label_1", "1", "neutral", "notr", "nötr", "nor", "neut"}:
        return "nötr"
    return None


def _normalize_label(label: str, score: float, text: str, neutral_threshold: float) -> SentimentLabel:
    if len((text or "").strip()) < DEFAULT_MIN_TEXT_CHARS:
        return "nötr"
    polarity = _label_polarity(label)
    if polarity is None:
        return "nötr"
    if polarity == "nötr":
        return "nötr"
    if score >= neutral_threshold:
        return polarity
    return "nötr"


def _local_model_has_weights(model_id: str) -> bool:
    path = Path(model_id)
    if not path.is_dir():
        return True  # HF hub id — denenecek
    names = {p.name for p in path.iterdir() if p.is_file()}
    return bool(
        names.intersection(
            {
                "model.safetensors",
                "pytorch_model.bin",
                "model.safetensors.index.json",
            }
        )
    )


def _pipeline_candidates(primary: str) -> List[str]:
    out: List[str] = []
    for mid in (primary, DEFAULT_SAVASY_MODEL):
        mid = (mid or "").strip()
        if not mid or mid in out:
            continue
        if Path(mid).is_dir() and not _local_model_has_weights(mid):
            continue
        out.append(mid)
    return out or [DEFAULT_SAVASY_MODEL]


class SavasySentimentAnalyzer:
    """
    HF sentiment pipeline sarmalayıcısı.
    Önce SAVASY_MODEL_ID (yerel fine-tune), ağırlık yoksa HF varsayılan modeli dener.
    """

    provider = "savasy"
    model_id = getattr(settings, "SAVASY_MODEL_ID", DEFAULT_SAVASY_MODEL)
    neutral_threshold = float(getattr(settings, "SAVASY_NEUTRAL_THRESHOLD", DEFAULT_NEUTRAL_THRESHOLD))

    def _get_pipeline(self):
        global _pipeline, _pipeline_error, _loaded_model_id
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
            errors: List[str] = []
            for candidate in _pipeline_candidates(self.model_id):
                try:
                    _pipeline = pipeline(
                        "sentiment-analysis",
                        model=candidate,
                        tokenizer=candidate,
                    )
                    _loaded_model_id = candidate
                    _pipeline_error = None
                    return _pipeline
                except Exception as e:  # pragma: no cover
                    errors.append(f"{candidate}: {e}")
            _pipeline_error = "; ".join(errors)[:240] if errors else "pipeline unavailable"
            return None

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
        effective_model = _loaded_model_id or self.model_id
        return SentimentResult(
            label=label,
            confidence=round(min(1.0, max(0.0, score)), 4),
            raw_label=raw_label,
            provider=self.provider,
            model_id=effective_model,
        )
