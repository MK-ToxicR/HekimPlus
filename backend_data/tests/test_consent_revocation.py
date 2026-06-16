"""KVKK consent-revocation management command tests (madde 11/g).

`revoke_consent` komutu etkin (revoked_at IS NULL) `ConsentRecord` satırlarını
geri alır; zaten geri alınmışları atlar (idempotent) ve --dry-run hiçbir şey
yazmaz. ConsentRecord.id non-auto CharField PK olduğu için satırlar açık id ile
oluşturulur.
"""
from __future__ import annotations

from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from backend_data.models import ConsentRecord
from backend_data.utils import stable_id


class RevokeConsentCommandTests(TestCase):
    def _consent(self, *, username, kind, role='patient', revoked_at=None):
        seed = f"{role}|{username}|{kind}"
        return ConsentRecord.objects.create(
            id=stable_id('consent_test', seed),
            user_role=role,
            user_key=username,
            user_full_name='Test User',
            kind=kind,
            given_at=timezone.now(),
            revoked_at=revoked_at,
            source=ConsentRecord.SOURCE_LOGIN,
        )

    def test_revokes_both_active_consents(self):
        self._consent(username='alice', kind=ConsentRecord.KIND_KVKK)
        self._consent(username='alice', kind=ConsentRecord.KIND_OPEN_CONSENT)

        out = StringIO()
        call_command('revoke_consent', '--username=alice', stdout=out)

        for row in ConsentRecord.objects.filter(user_key='alice'):
            self.assertIsNotNone(row.revoked_at, f'{row.kind} should be revoked')
        self.assertIn('matched=2', out.getvalue())
        self.assertIn('revoked=2', out.getvalue())

    def test_dry_run_changes_nothing(self):
        self._consent(username='bob', kind=ConsentRecord.KIND_KVKK)
        self._consent(username='bob', kind=ConsentRecord.KIND_OPEN_CONSENT)

        out = StringIO()
        call_command('revoke_consent', '--username=bob', '--dry-run', stdout=out)

        self.assertEqual(
            ConsentRecord.objects.filter(user_key='bob', revoked_at__isnull=True).count(),
            2,
            'dry-run must not write revoked_at',
        )
        self.assertIn('revoked=0', out.getvalue())
        self.assertIn('matched=2', out.getvalue())

    def test_second_run_skips_already_revoked(self):
        self._consent(username='carol', kind=ConsentRecord.KIND_KVKK)
        self._consent(username='carol', kind=ConsentRecord.KIND_OPEN_CONSENT)

        call_command('revoke_consent', '--username=carol', stdout=StringIO())

        out = StringIO()
        call_command('revoke_consent', '--username=carol', stdout=out)

        self.assertIn('matched=0', out.getvalue())
        self.assertIn('revoked=0', out.getvalue())
        self.assertIn('skipped=2', out.getvalue())

    def test_unknown_username_is_noop(self):
        out = StringIO()
        call_command('revoke_consent', '--username=nobody', stdout=out)

        self.assertIn('matched=0', out.getvalue())
        self.assertIn('revoked=0', out.getvalue())

    def test_kind_filter_only_revokes_that_kind(self):
        self._consent(username='dave', kind=ConsentRecord.KIND_KVKK)
        self._consent(username='dave', kind=ConsentRecord.KIND_OPEN_CONSENT)

        call_command(
            'revoke_consent', '--username=dave', '--kind=KVKK', stdout=StringIO()
        )

        kvkk = ConsentRecord.objects.get(user_key='dave', kind=ConsentRecord.KIND_KVKK)
        open_consent = ConsentRecord.objects.get(
            user_key='dave', kind=ConsentRecord.KIND_OPEN_CONSENT
        )
        self.assertIsNotNone(kvkk.revoked_at)
        self.assertIsNone(open_consent.revoked_at, 'OPEN_CONSENT must stay active')
