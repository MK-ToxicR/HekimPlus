"""Speech-to-Text servis paketi (FR-4).

AI ekibi gerçek Whisper backend'ini takmadan pipeline'ı bekletmemek için
hot-swap edilebilir bir factory ile çalışır. Public yüzey:
`get_stt_backend`, `STTResult` ve status sınıflandırıcıları.
"""
from .factory import get_stt_backend
from .types import STTResult, is_degraded_provider, stt_status_from_result

__all__ = ["STTResult", "get_stt_backend", "is_degraded_provider", "stt_status_from_result"]
