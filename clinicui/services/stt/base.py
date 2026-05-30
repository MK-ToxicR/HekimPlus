from __future__ import annotations

from typing import Protocol

from .types import STTResult


class STTBackend(Protocol):
    """STT backend protokolü.

    AI ekibi yeni bir model (Whisper variant'ı, harici API vb.) eklerken bu
    arayüzü uygular; pipeline yalnız `transcribe(audio_uri)` çağırır.
    """

    provider: str
    model_id: str

    def transcribe(self, audio_storage_path: str) -> STTResult: ...
