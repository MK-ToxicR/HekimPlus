from __future__ import annotations

import logging
from typing import Any, Dict

from django.conf import settings

from backend_data.models import DiaryEntry
from .storage import run_analysis_for_entry, serialize_analysis, serialize_notification

logger = logging.getLogger('clinicui.backend_core.pipeline')


def run_analysis_pipeline_now(diary_id: str) -> Dict[str, Any]:
    # Worker ve sync fallback aynı fonksiyonu kullanır; davranış farkı yalnız çalıştırma biçimidir.
    entry = (
        DiaryEntry.objects
        .select_related('patient', 'doctor')
        .get(id=diary_id)
    )
    result = run_analysis_for_entry(entry, source='pipeline')
    # P0-5: kanal başına Notification üretiliyor. Geriye dönük uyum için
    # 'notification' (öncelik IN_APP — UI'nin tükettiği kanal) ve yeni
    # 'notifications' listesi birlikte sunulur.
    notifications = result.get('notifications') or []
    primary = result.get('notification')
    return {
        'diary_id': entry.id,
        'status': entry.status,
        'analysis': serialize_analysis(result['analysis']),
        'notification': serialize_notification(primary) if primary else {},
        'notifications': [serialize_notification(n) for n in notifications],
        'latency_ms': result['latency_ms'],
        'stt_status': result.get('stt_status', 'skipped'),
        'stt_provider': result.get('stt_provider', ''),
        'stt_model_id': result.get('stt_model_id', ''),
        'stt_latency_ms': result.get('stt_latency_ms', 0),
        'stt_duration_s': result.get('stt_duration_s', 0.0),
    }


def enqueue_diary_analysis(diary_id: str) -> Dict[str, Any]:
    mode = getattr(settings, 'ANALYSIS_PIPELINE_MODE', 'sync')
    if mode == 'celery':
        try:
            from clinicui.tasks import run_analysis_pipeline
        except Exception:
            logger.exception('Celery task import failed; falling back to sync pipeline')
        else:
            delay = getattr(run_analysis_pipeline, 'delay', None)
            if callable(delay):
                task = delay(diary_id)
                return {'queued': True, 'task_id': getattr(task, 'id', ''), 'diary_id': diary_id}
            logger.warning('Celery is not installed or task is not bound; falling back to sync pipeline')

    logger.info('Running diary analysis synchronously: diary_id=%s mode=%s', diary_id, mode)
    result = run_analysis_pipeline_now(diary_id)
    result['queued'] = False
    return result
