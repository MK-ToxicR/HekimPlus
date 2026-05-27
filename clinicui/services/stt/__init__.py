"""Speech-to-Text servis paketi (FR-4).

AI ekibi gerçek Whisper backend'ini takmadan pipeline'ı bekletmemek için
hot-swap edilebilir bir factory ile çalışır. Public yüzey iki sembol:
`get_stt_backend` ve `STTResult`.
"""
from .factory import get_stt_backend
from .types import STTResult

__all__ = ["STTResult", "get_stt_backend"]
