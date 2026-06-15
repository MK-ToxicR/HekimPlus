from __future__ import annotations

import logging

from django.core.management.base import BaseCommand

from backend_data.models import ConsentRecord
from clinicui.backend_core.storage import revoke_user_consent

logger = logging.getLogger('clinicui.revoke_consent')


class Command(BaseCommand):
    """KVKK madde 11/g — açık rızanın geri alınması (revocation).

    Bir kullanıcının etkin (revoked_at IS NULL) `ConsentRecord` satırlarını
    bulup `revoked_at = timezone.now()` ile geri alır. Zaten geri alınmış
    satırlar atlanır (idempotent). Audit izi için satırın kendisi SİLİNMEZ;
    yalnız `revoked_at` damgalanır.

    Bu komut madde 11/g'nin yalnızca CLI girişini kapatır. Self-service API
    endpoint'i ve geri alma sonrası veri silme (madde 7) zinciri hâlâ stub —
    bk. docs/kvkk_policy.md.

    Kullanım:
      python manage.py revoke_consent --username X                  # KVKK + Açık Rıza
      python manage.py revoke_consent --username X --kind KVKK       # sadece KVKK
      python manage.py revoke_consent --username X --role patient     # role ile filtrele
      python manage.py revoke_consent --username X --dry-run          # eşleşenleri listele
    """

    help = "Bir kullanıcının etkin KVKK/Açık Rıza onaylarını geri alır (madde 11/g)."

    def add_arguments(self, parser):
        parser.add_argument(
            '--username',
            required=True,
            help='Onayı geri alınacak kullanıcının user_key değeri (zorunlu).',
        )
        parser.add_argument(
            '--kind',
            choices=[ConsentRecord.KIND_KVKK, ConsentRecord.KIND_OPEN_CONSENT],
            default=None,
            help='Sadece bu onay türünü geri al (varsayılan: her ikisi).',
        )
        parser.add_argument(
            '--role',
            choices=['doctor', 'patient', 'admin'],
            default=None,
            help='Yalnız bu role ait satırları filtrele (opsiyonel).',
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Hiçbir şey yazma; geri alınacak satırları listele.',
        )

    def handle(self, *args, **options):
        username = (options['username'] or '').strip()
        kind = options['kind']
        role = options['role']
        dry_run = bool(options['dry_run'])

        # Etkin onay = revoked_at IS NULL. Zaten geri alınmışlar baştan dışarıda.
        active = ConsentRecord.objects.filter(user_key=username, revoked_at__isnull=True)
        if kind:
            active = active.filter(kind=kind)
        if role:
            # user_role storage'da lowercase tutuluyor (record_user_consent).
            active = active.filter(user_role=role)

        matched = 0
        revoked = 0

        if dry_run:
            for row in active.iterator(chunk_size=100):
                matched += 1
                self.stdout.write(
                    f"[dry-run] {row.id}  role={row.user_role}  kind={row.kind}  "
                    f"given_at={row.given_at.isoformat()}"
                )
        else:
            # Gerçek geri-alma yolu paylaşılan çekirdeğe delege edilir (DRY);
            # self-service API endpoint'i de aynı fonksiyonu çağırır. Etkin
            # satırların tümü geri alındığı için matched == revoked.
            revoked = revoke_user_consent(
                user_key=username, user_role=role, kind=kind
            )['revoked']
            matched = revoked

        # Zaten geri alınmış (skipped) satırlar = kullanıcının toplam onayları - eşleşen etkinler.
        total = ConsentRecord.objects.filter(user_key=username)
        if kind:
            total = total.filter(kind=kind)
        if role:
            total = total.filter(user_role=role)
        skipped = total.count() - matched

        summary = (
            f"revoke_consent summary: username={username} kind={kind or 'ALL'} "
            f"role={role or 'ALL'} matched={matched} revoked={revoked} "
            f"skipped={skipped} dry_run={dry_run}"
        )
        logger.info(summary)
        self.stdout.write(self.style.SUCCESS(summary))
