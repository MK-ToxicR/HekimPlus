from __future__ import annotations

import logging
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from backend_data.models import Notification

logger = logging.getLogger('clinicui.purge_old_notifications')


class Command(BaseCommand):
    """KVKK veri saklama politikası — eski in-app bildirimleri siler.

    `Notification.created_at` eşiğinden eski (default 90 gün) satırları tamamen
    siler. Bildirimler kalıcı klinik kayıt değil; risk/sistem uyarıları okunma
    penceresi geçtikten sonra veri minimizasyonu gereği temizlenir.

    Kullanım:
      python manage.py purge_old_notifications                # default 90 gün
      python manage.py purge_old_notifications --days 30       # özel eşik
      python manage.py purge_old_notifications --dry-run       # silinecek sayı
    """

    help = "90+ gün önce oluşturulmuş in-app bildirimleri siler."

    def add_arguments(self, parser):
        parser.add_argument(
            '--days',
            type=int,
            default=int(getattr(settings, 'NOTIFICATION_RETENTION_DAYS', 90)),
            help='Saklama süresi (gün). Bu eşikten ESKİ kayıtlar temizlenir.',
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Hiçbir şey silme; sadece etkilenecek kayıt sayısını bildir.',
        )

    def handle(self, *args, **options):
        days = max(int(options['days']), 0)
        dry_run = bool(options['dry_run'])
        threshold = timezone.now() - timedelta(days=days)

        queryset = Notification.objects.filter(created_at__lt=threshold)
        matched = queryset.count()

        if dry_run:
            deleted = 0
        else:
            deleted, _ = queryset.delete()

        summary = (
            f"purge_old_notifications summary: matched={matched} deleted={deleted} "
            f"threshold_days={days} dry_run={dry_run}"
        )
        logger.info(summary)
        self.stdout.write(self.style.SUCCESS(summary))
