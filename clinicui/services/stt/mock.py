from __future__ import annotations

import logging
import time

from .types import STTResult

logger = logging.getLogger("clinicui.services.stt")


class MockSTTBackend:
    """STT yokken pipeline'ı düşürmemek için no-op backend.

    Boş `text` döner; run_analysis_for_entry mevcut `transcript_text`
    üstünden devam eder. Audio var ama transcript yoksa AnalysisResult
    yine üretilir (sadece keyword'lü kısmı boş cümleyle çalışır).
    """

    provider = "mock"
    model_id = "noop"

    def transcribe(self, audio_storage_path: str) -> STTResult:
        started_at = time.monotonic()
        logger.info("STT skipped (mock): audio=%s", audio_storage_path)
        return STTResult(
            text="",
            language="tr",
            duration_s=0.0,
            latency_ms=int((time.monotonic() - started_at) * 1000),
            provider=self.provider,
            model_id=self.model_id,
        )
