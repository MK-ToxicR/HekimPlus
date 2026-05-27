from __future__ import annotations

from django.conf import settings

from .base import STTBackend
from .mock import MockSTTBackend
from .whisper import WhisperSTTBackend


def get_stt_backend() -> STTBackend:
    """STT_BACKEND env'ine göre backend seçer.

    Kabul edilen değerler:
      - `mock` (default): kurulum eksikse veya CI'da pipeline'ı düşürmemek için
      - `whisper` / `faster-whisper`: yerel faster-whisper backend'i (FR-4)

    Yeni provider (cloud, başka lib vb.) eklemek için bu fonksiyona branch eklenir;
    pipeline çağrı tarafı (`run_analysis_for_entry`) değişmez.
    """
    backend = str(getattr(settings, "STT_BACKEND", "mock") or "mock").lower()
    if backend in {"whisper", "faster-whisper", "faster_whisper"}:
        return WhisperSTTBackend()
    return MockSTTBackend()
