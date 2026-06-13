"""Notification retention management command tests (KVKK veri minimizasyonu).

`purge_old_notifications` komutu eşikten (default 90 gün) eski bildirimleri
siler; yeni olanlara dokunmaz; --dry-run hiçbir şey silmez. Notification.id
non-auto CharField PK ve created_at default=timezone.now (otomatik atanır)
olduğu için eski kayıtlar oluşturulduktan sonra `.update(created_at=...)` ile
geriye damgalanır.
"""
from __future__ import annotations

from datetime import timedelta
from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from backend_data.models import Notification


class PurgeOldNotificationsCommandTests(TestCase):
    def _notification(self, nid):
        return Notification.objects.create(
            id=nid,
            type=Notification.TYPE_SYSTEM_INFO,
            channel=Notification.CHANNEL_IN_APP,
            status=Notification.STATUS_SENT,
            title='Test bildirimi',
            text='gövde',
        )

    def _backdate(self, nid, days):
        old = timezone.now() - timedelta(days=days)
        Notification.objects.filter(pk=nid).update(created_at=old)

    def test_deletes_only_old_notifications(self):
        self._notification('notif_old')
        self._backdate('notif_old', days=120)
        self._notification('notif_recent')  # created_at = now

        out = StringIO()
        call_command('purge_old_notifications', stdout=out)

        self.assertFalse(Notification.objects.filter(pk='notif_old').exists())
        self.assertTrue(Notification.objects.filter(pk='notif_recent').exists())
        self.assertIn('deleted=1', out.getvalue())

    def test_dry_run_deletes_nothing(self):
        self._notification('notif_old')
        self._backdate('notif_old', days=120)

        out = StringIO()
        call_command('purge_old_notifications', '--dry-run', stdout=out)

        self.assertTrue(Notification.objects.filter(pk='notif_old').exists())
        self.assertIn('matched=1', out.getvalue())
        self.assertIn('deleted=0', out.getvalue())

    def test_custom_days_threshold(self):
        self._notification('notif_45d')
        self._backdate('notif_45d', days=45)

        # default 90 gün → 45 günlük kayıt korunur.
        call_command('purge_old_notifications', stdout=StringIO())
        self.assertTrue(Notification.objects.filter(pk='notif_45d').exists())

        # --days 30 → 45 günlük kayıt artık eşiğin ötesinde, silinir.
        call_command('purge_old_notifications', '--days', '30', stdout=StringIO())
        self.assertFalse(Notification.objects.filter(pk='notif_45d').exists())
