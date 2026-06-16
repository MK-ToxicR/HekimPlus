from __future__ import annotations

import logging
import threading
from typing import Any, Optional

from .types import RiskAnalysisPayload

logger = logging.getLogger("clinicui.services.risk")


# AI adapter, AI ekibinin teslim edeceği modülü lazy-import eder. Sözleşme:
# `clinicui.services.risk.ai_impl` modülü `AIRiskAnalyzer` adında bir sınıf
# expose eder; sınıf `RiskAnalyzer` Protocol'üne uyar (provider, model_id,
# assess(...)). Detaylar: `docs/risk_analyzer_contract.md`.
#
# Fail-fast politikası: Kullanıcı kararı (RISK_BACKEND=keyword|ai, hybrid yok)
# gereği AI modülü yoksa veya init/assess hata verirse RuntimeError fırlatır
# ve pipeline DiaryEntry'yi ERROR'a düşürür. Celery retry (autoretry_for=
# Exception, max_retries=3) zaten devrede; geçici hatalar self-healing.
# Kalıcı down olursa operatör RISK_BACKEND=keyword ile kontrollü fallback yapar.
_lock = threading.Lock()
_impl_cache: Any = None
_load_error: Optional[str] = None


class AIRiskAnalyzer:
    """AI ekibinin teslim edeceği modüle adapter.

    AI ekibi `clinicui/services/risk/ai_impl.py` adıyla bir dosya teslim eder
    (veya repo'ya pip paketi olarak kurulur). Modülün public yüzeyi:

        class AIRiskAnalyzer:
            provider: str       # "ai:<model-slug>"
            model_id: str       # model dosyası/versiyonu
            def assess(self, text, *, stress, sleep, ai_label, ai_crisis_hint)
                -> RiskAnalysisPayload: ...

    Adapter sembolü modül-seviyesinde tek instance olarak cache'ler (worker
    boot'unda ağır model load'unu tek seferlik tutar; sentiment/stt
    backend'leriyle aynı pattern).
    """

    provider = "ai"
    model_id = ""

    def _get_impl(self) -> Any:
        global _impl_cache, _load_error
        if _impl_cache is not None or _load_error is not None:
            return _impl_cache
        with _lock:
            if _impl_cache is not None or _load_error is not None:
                return _impl_cache
            try:
                from clinicui.services.risk import ai_impl  # type: ignore
            except ImportError as exc:
                _load_error = f"ai_impl module not delivered: {exc}"
                logger.warning(
                    "AI risk analyzer not available; set RISK_BACKEND=keyword "
                    "for controlled fallback. Detail: %s",
                    _load_error,
                )
                return None
            try:
                _impl_cache = ai_impl.AIRiskAnalyzer()
                logger.info(
                    "AI risk analyzer loaded: provider=%s model_id=%s",
                    getattr(_impl_cache, "provider", "ai"),
                    getattr(_impl_cache, "model_id", ""),
                )
            except Exception as exc:
                _load_error = f"ai_impl init failed: {exc}"
                logger.warning("AI risk analyzer init failed: %s", _load_error)
                return None
        return _impl_cache

    def assess(
        self,
        text: str | None,
        *,
        stress: int = 0,
        sleep: str = "",
        ai_label: str = "",
        ai_crisis_hint: bool = False,
    ) -> RiskAnalysisPayload:
        impl = self._get_impl()
        if impl is None:
            # Kullanıcı kararı: AI yoksa fail-fast. Pipeline ERROR'a düşer,
            # Celery retry devrede; kalıcı hata için operatör müdahale eder.
            raise RuntimeError(
                "AI risk analyzer not available. "
                f"RISK_BACKEND=keyword for safe fallback. Detail: {_load_error}"
            )
        # AI implementation kendi provider/model_id'sini payload içinde
        # döndürmek zorunda; adapter sözleşmeyi aynen aktarır.
        return impl.assess(
            text,
            stress=stress,
            sleep=sleep,
            ai_label=ai_label,
            ai_crisis_hint=ai_crisis_hint,
        )
