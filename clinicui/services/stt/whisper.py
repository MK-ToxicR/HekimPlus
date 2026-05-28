from __future__ import annotations

import logging
import os
import tempfile
import threading
import time
from typing import Any, Optional

from django.conf import settings
from django.core.files.storage import default_storage

from .types import STTResult

logger = logging.getLogger("clinicui.services.stt")

# Whisper-ailesi varsayılanları. Model boyutu klinik bağlam için minimum
# `medium` olarak seçildi (Türkçe Common Voice ~%87-88 doğruluk). Değiştirmek
# için settings.WHISPER_MODEL_ID env'i kullanılır.
DEFAULT_MODEL = "medium"
DEFAULT_DEVICE = "cpu"
DEFAULT_COMPUTE_TYPE = "int8"
DEFAULT_LANGUAGE = "tr"
DEFAULT_BEAM_SIZE = 5

# Sentiment backend'leri ve diğer model wrapper'larında uygulanan pattern:
# tek bir process-wide cache + thread-safe lazy load. Worker başına model
# bir kere yüklenir, sonraki taskler sıcak modeli paylaşır.
_lock = threading.Lock()
_model_cache: Any = None
_load_error: Optional[str] = None


class FasterWhisperSTTBackend:
    """faster-whisper tabanlı yerel STT backend (FR-4).

    Why faster-whisper:
      - CTranslate2 reimplementation → openai-whisper'a göre 4-5× CPU hızı
      - INT8 quantization ile bellek yarıya iner (medium ~1.5 GB RAM)
      - Audio decoding PyAV ile yapıldığı için sistem ffmpeg dep'i şart değil
      - Path ve byte stream destekler → S3'e geçişte sözleşme bozulmaz

    Graceful degradation: paket yüklü değilse veya model load hatası varsa
    sessizce MockSTTBackend'e düşeriz; pipeline'ın analiz hattı kesilmez.
    Bu sayede CI/dev makinelerinde STT bağımlılığı zorunlu değil.
    """

    provider = "faster-whisper"

    def __init__(self) -> None:
        # Tüm ayar env-driven; container ortamına göre tek yerden değişir.
        self.model_id = getattr(settings, "WHISPER_MODEL_ID", DEFAULT_MODEL)
        self.device = getattr(settings, "WHISPER_DEVICE", DEFAULT_DEVICE)
        self.compute_type = getattr(settings, "WHISPER_COMPUTE_TYPE", DEFAULT_COMPUTE_TYPE)
        self.language = getattr(settings, "WHISPER_LANGUAGE", DEFAULT_LANGUAGE)
        self.beam_size = int(getattr(settings, "WHISPER_BEAM_SIZE", DEFAULT_BEAM_SIZE))

    def _get_model(self) -> Any:
        """Model singleton'ı thread-safe oluştur.

        İlk çağrı HF hub'dan model dosyalarını indirir (ilk warm-up cezası);
        sonraki çağrılar cache'ten okur. Hata oluşursa `_load_error` set
        edilip None döner — caller mock fallback'e geçer.
        """
        global _model_cache, _load_error
        if _model_cache is not None or _load_error is not None:
            return _model_cache
        with _lock:
            if _model_cache is not None or _load_error is not None:
                return _model_cache
            try:
                from faster_whisper import WhisperModel  # type: ignore
            except Exception as exc:  # pragma: no cover — paket yokken çalışır
                _load_error = f"faster_whisper import: {exc}"
                logger.warning(
                    "faster-whisper not installed; STT will fall back to mock. %s",
                    _load_error,
                )
                return None
            try:
                _model_cache = WhisperModel(
                    self.model_id,
                    device=self.device,
                    compute_type=self.compute_type,
                )
                logger.info(
                    "faster-whisper model loaded: model=%s device=%s compute=%s",
                    self.model_id,
                    self.device,
                    self.compute_type,
                )
            except Exception as exc:  # pragma: no cover
                _load_error = f"faster_whisper load: {exc}"
                logger.warning("faster-whisper model load failed: %s", _load_error)
                return None
        return _model_cache

    def transcribe(self, audio_storage_path: str) -> STTResult:
        started_at = time.monotonic()
        model = self._get_model()
        if model is None:
            # Kurulum eksik veya yükleme hatası → graceful mock fallback.
            # Provider'ı işaretliyoruz ki audit izinde gerçek backend'in
            # devreye girmediği belli olsun.
            from .mock import MockSTTBackend

            base = MockSTTBackend().transcribe(audio_storage_path)
            return STTResult(
                text=base.text,
                language=base.language,
                duration_s=base.duration_s,
                latency_ms=int((time.monotonic() - started_at) * 1000),
                provider=f"{self.provider}+mock_fallback",
                model_id=self.model_id,
            )

        tmp_path: Optional[str] = None
        text = ""
        duration = 0.0
        try:
            # default_storage soyutlaması: lokal FS ve S3 aynı API. Tmp
            # dosyaya yazıyoruz çünkü bazı storage backend'leri (özellikle
            # S3) full seek desteklemez; faster-whisper PyAV ile dosyayı
            # birden fazla pass'te okuyabiliyor.
            suffix = os.path.splitext(audio_storage_path)[1] or ".webm"
            with default_storage.open(audio_storage_path, "rb") as src:
                with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
                    tmp.write(src.read())
                    tmp_path = tmp.name

            # transcribe(...) hemen döner; segments bir generator, iterate
            # edildiğinde gerçek inference koşar. VAD filter sessiz blokları
            # atlar → hem hız hem temizlik kazancı.
            # vad_parameters: Silero VAD varsayılan threshold=0.5 kısa/alçak
            # sesli Türkçe kayıtlarda tüm segmentleri eleyip boş transkript
            # üretiyordu (ampirik). 0.3'e indirip min konuşma süresini de
            # düşürerek tek-heceli yanıtlar (evet/hayır/tamam) ve sessiz
            # mikrofon başlangıçları yine konuşma sayılıyor. Halüsinasyona
            # düşmemek için sıfıra inmiyor; Whisper'ın kendi no_speech_threshold
            # filtresi ikincil koruma sağlıyor.
            segments, info = model.transcribe(
                tmp_path,
                language=self.language,
                beam_size=self.beam_size,
                vad_filter=True,
                vad_parameters={
                    "threshold": 0.3,
                    "min_speech_duration_ms": 150,
                    "min_silence_duration_ms": 500,
                },
            )
            text = " ".join((segment.text or "").strip() for segment in segments).strip()
            duration = float(getattr(info, "duration", 0.0) or 0.0)
        except Exception:
            logger.exception(
                "faster-whisper transcribe failed: audio=%s", audio_storage_path,
            )
            # Hata durumunda mock fallback — pipeline DiaryEntry'yi ERROR'a
            # düşürmek yerine boş transcript'le devam etsin; risk analizi
            # mevcut alanlar (stress, sleep) üzerinden yine bir çıktı verir.
            from .mock import MockSTTBackend

            base = MockSTTBackend().transcribe(audio_storage_path)
            return STTResult(
                text=base.text,
                language=base.language,
                duration_s=base.duration_s,
                latency_ms=int((time.monotonic() - started_at) * 1000),
                provider=f"{self.provider}+error_fallback",
                model_id=self.model_id,
            )
        finally:
            if tmp_path:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass

        latency_ms = int((time.monotonic() - started_at) * 1000)
        logger.info(
            "STT transcribe ok: provider=%s model=%s lang=%s audio_dur_s=%.1f latency_ms=%s text_len=%s",
            self.provider,
            self.model_id,
            self.language,
            duration,
            latency_ms,
            len(text),
        )
        return STTResult(
            text=text,
            language=self.language,
            duration_s=duration,
            latency_ms=latency_ms,
            provider=self.provider,
            model_id=self.model_id,
        )


# Geriye dönük uyum: factory eski `WhisperSTTBackend` import'unu hâlâ kullanıyor
# olabilir. Public sembolü koruyoruz ki dış kodun sürpriz import hatası alması
# beklenmesin; her iki ad da aynı sınıfa işaret eder.
WhisperSTTBackend = FasterWhisperSTTBackend
