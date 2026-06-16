from __future__ import annotations

import logging
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand
from django.utils import timezone

from backend_data.models import DiaryEntry

logger = logging.getLogger('clinicui.purge_old_audio')


class Command(BaseCommand):
    """KVKK veri saklama politikası — eski audio dosyalarını siler.

    Transcript ve AnalysisResult satırları KORUNUR; yalnız ham ses dosyası
    (`DiaryEntry.audio_uri`) silinir ve alan boşaltılır. Doktor doğrudan
    audio'ya tekrar erişemez ama analiz çıktıları (risk, sentiment) sağlam
    kalır — uzun vadeli takip için yeterli, ham PII (ses) için minimum
    saklama süresi uygulanır.

    Kullanım:
      python manage.py purge_old_audio                 # default 180 gün
      python manage.py purge_old_audio --days 90        # özel eşik
      python manage.py purge_old_audio --dry-run        # silinecek listesi
    """

    help = "180+ gün önce kaydedilmiş audio dosyalarını siler (transcript korunur)."

    def add_arguments(self, parser):
        parser.add_argument(
            '--days',
            type=int,
            default=int(getattr(settings, 'AUDIO_RETENTION_DAYS', 180)),
            help='Saklama süresi (gün). Bu eşikten ESKİ kayıtlar temizlenir.',
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Hiçbir şey silme; sadece etkilenecek kayıtları listele.',
        )

    def handle(self, *args, **options):
        days = max(int(options['days']), 0)
        dry_run = bool(options['dry_run'])
        threshold = timezone.now() - timedelta(days=days)

        # audio_uri boş olanları (zaten temizlenmiş) filtrele.
        queryset = (
            DiaryEntry.objects
            .filter(created_at__lt=threshold)
            .exclude(audio_uri='')
            .only('id', 'audio_uri', 'created_at')
        )

        scanned = 0
        purged = 0
        missing = 0
        errors = 0

        for entry in queryset.iterator(chunk_size=100):
            scanned += 1
            storage_path = self._normalize_path(entry.audio_uri)
            if not storage_path:
                # Bozuk URI — alanı yine de boşalt, dosya yok varsay.
                missing += 1
                if not dry_run:
                    DiaryEntry.objects.filter(pk=entry.pk).update(audio_uri='')
                continue

            exists = default_storage.exists(storage_path)
            if dry_run:
                self.stdout.write(
                    f"[dry-run] {entry.id}  created={entry.created_at.isoformat()}  "
                    f"path={storage_path}  exists={exists}"
                )
                continue

            try:
                if exists:
                    default_storage.delete(storage_path)
                    purged += 1
                else:
                    missing += 1
                DiaryEntry.objects.filter(pk=entry.pk).update(audio_uri='')
            except Exception:
                errors += 1
                logger.exception(
                    'purge_old_audio failed: diary_id=%s path=%s',
                    entry.id,
                    storage_path,
                )

        summary = (
            f"purge_old_audio summary: scanned={scanned} purged={purged} "
            f"missing={missing} errors={errors} threshold_days={days} "
            f"dry_run={dry_run}"
        )
        logger.info(summary)
        self.stdout.write(self.style.SUCCESS(summary))

    @staticmethod
    def _normalize_path(audio_uri: str) -> str:
        """`views._audio_storage_path` davranışını birebir taklit eder.

        MEDIA_URL/'/media/' prefix'i soyup default_storage'a uyumlu rölatif
        path döner. http(s) tam URL'ler veya `..` traversal denemeleri boş
        string'le bayraklanır.
        """
        raw = (audio_uri or '').strip()
        media_url = str(getattr(settings, 'MEDIA_URL', '/media/') or '/media/')
        if raw.startswith(media_url):
            raw = raw[len(media_url):]
        if raw.startswith('/media/'):
            raw = raw[len('/media/'):]
        if raw.startswith(('http://', 'https://')):
            return ''
        path = raw.lstrip('/')
        if '..' in Path(path).parts:
            return ''
        return path
