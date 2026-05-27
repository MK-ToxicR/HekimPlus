from __future__ import annotations

import logging
import os
import time

from celery import Celery
from celery.signals import worker_ready

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'clinicui.settings')

app = Celery('clinicui')
app.config_from_object('django.conf:settings', namespace='CELERY')
app.autodiscover_tasks()

logger = logging.getLogger('clinicui.celery')


@worker_ready.connect
def warm_up_models(**_kwargs):
    """Worker boot'unda ağır modelleri preload — ilk task cold-start cezasını
    önler. M-4 (STT+NLP<120s) ve M-6 (kritik bildirim<60s) SLA için kritik.

    Kapsam:
      - STT (faster-whisper): `STT_BACKEND=mock` değilse modeli sıcak yükler
      - Sentiment (savasy/bounti): `MENTAL_HEALTH_SENTIMENT_BACKEND=mock`
        değilse pipeline'ı sıcak yükler

    Fail-soft politikası: hata olursa WARNING log + devam et. Worker boot'unu
    blocklamak runtime davranışıyla tutarsız olur — STT/sentiment runtime'da
    zaten mock_fallback'e düşüyor; warm-up hatası da production'ı durdurmamalı.
    `RISK_BACKEND=ai` için preload bilinçli dışarıda: AI ekibi `ai_impl`'i
    teslim ettiğinde bu hook'a satır eklenir (P0-8 sözleşme dokümanı kapsamı).

    Tetiklenme: `celery -A clinicui worker -l info` ile başlatılınca worker
    READY olduğunda bir kez çalışır. Beat process bu hook'u tetiklemez —
    beat task'ları (`send_missed_record_reminders`) worker'a queue edilir.
    """
    from django.conf import settings

    stt_backend = str(getattr(settings, 'STT_BACKEND', 'mock') or 'mock').lower()
    if stt_backend != 'mock':
        try:
            from clinicui.services.stt import get_stt_backend
            backend = get_stt_backend()
            # WhisperSTTBackend._get_model() lazy load'u tetikler.
            # Mock fallback'e düşerse hata fırlatmaz — provider etiketinde belli olur.
            getter = getattr(backend, '_get_model', None)
            t0 = time.monotonic()
            if callable(getter):
                getter()
            # P1-8: warm-up süresini ölç ki ilk request cold-start cezasını
                # üstlenmediğini doğrulayabilelim (M-4 SLA bütçesi için kritik).
            model_load_ms = int((time.monotonic() - t0) * 1000)
            logger.info(
                'STT model preloaded: backend=%s model_load_ms=%s',
                stt_backend,
                model_load_ms,
            )
        except Exception:
            logger.warning('STT warm-up failed; runtime will use fallback', exc_info=True)
    else:
        logger.info('STT warm-up skipped (STT_BACKEND=mock)')

    sentiment_backend = str(
        getattr(settings, 'MENTAL_HEALTH_SENTIMENT_BACKEND', 'mock') or 'mock'
    ).lower()
    if sentiment_backend != 'mock':
        try:
            from clinicui.services.sentiment.factory import get_sentiment_analyzer
            analyzer = get_sentiment_analyzer()
            # `analyze("warm-up")` pipeline init'i tetikler; <1 s.
            t0 = time.monotonic()
            analyzer.analyze('warm-up')
            model_load_ms = int((time.monotonic() - t0) * 1000)
            logger.info(
                'Sentiment model preloaded: backend=%s model_load_ms=%s',
                sentiment_backend,
                model_load_ms,
            )
        except Exception:
            logger.warning('Sentiment warm-up failed; runtime will use fallback', exc_info=True)
    else:
        logger.info('Sentiment warm-up skipped (MENTAL_HEALTH_SENTIMENT_BACKEND=mock)')
