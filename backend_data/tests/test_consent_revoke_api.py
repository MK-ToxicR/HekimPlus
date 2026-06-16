"""KVKK self-service açık rıza geri-alma API testleri (madde 11/g).

`POST /api/v1/consent/revoke/` kullanıcının KENDİ etkin (revoked_at IS NULL)
`ConsentRecord` satırlarını geri alır. Kimlik yalnız request.user'dan türetilir
(IDOR koruması — gövdeden user_key/role okunmaz); audit izi için satır SİLİNMEZ,
yalnız `revoked_at` damgalanır; idempotenttir (no-op da HTTP 200).

ConsentRecord.id non-auto CharField PK olduğu için satırlar açık id ile kurulur
(bk. test_consent_revocation._consent helper'ı).
"""
from __future__ import annotations

from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from backend_data.models import ConsentRecord, User
from backend_data.utils import stable_id


# Parola doğrulaması test edilmiyor (force_authenticate kullanılıyor); create_user
# hash'ini hızlandırmak için MD5'e düşülür (test_rbac_api.py ile aynı yaklaşım).
@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class ConsentRevokeAPITests(TestCase):
    URL = '/api/v1/consent/revoke/'

    def setUp(self):
        # DRF throttle sayaçları (consent_write 12/min) testler arası paylaşılan
        # cache'te birikmesin diye her test temiz başlasın.
        cache.clear()
        self.password = 'Pass12345!'
        self.patient_user = User.objects.create_user(
            username='patient_a',
            password=self.password,
            role=User.ROLE_PATIENT,
        )
        self.other_user = User.objects.create_user(
            username='patient_b',
            password=self.password,
            role=User.ROLE_PATIENT,
        )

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

    def _seed_active_pair(self, username, role='patient'):
        """Bir kullanıcı için etkin KVKK + Açık Rıza çifti kurar."""
        return (
            self._consent(username=username, kind=ConsentRecord.KIND_KVKK, role=role),
            self._consent(username=username, kind=ConsentRecord.KIND_OPEN_CONSENT, role=role),
        )

    def _client(self, user):
        client = APIClient()
        client.force_authenticate(user=user)
        return client

    def test_empty_body_revokes_all_active_consents(self):
        kvkk, open_consent = self._seed_active_pair('patient_a')
        client = self._client(self.patient_user)

        response = client.post(self.URL, {}, format='json')

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json(), {'revoked': 2, 'kind': 'ALL'})
        kvkk.refresh_from_db()
        open_consent.refresh_from_db()
        self.assertIsNotNone(kvkk.revoked_at, 'KVKK onayı geri alınmalı')
        self.assertIsNotNone(open_consent.revoked_at, 'Açık rıza geri alınmalı')

    def test_second_post_is_idempotent_noop(self):
        self._seed_active_pair('patient_a')
        client = self._client(self.patient_user)

        first = client.post(self.URL, {}, format='json')
        self.assertEqual(first.status_code, 200, first.content)
        self.assertEqual(first.json()['revoked'], 2)

        # İlk geri-almadan sonra damgalanan revoked_at değerlerini sakla.
        stamped = {
            row.id: row.revoked_at
            for row in ConsentRecord.objects.filter(user_key='patient_a')
        }

        second = client.post(self.URL, {}, format='json')
        self.assertEqual(second.status_code, 200, second.content)
        self.assertEqual(second.json(), {'revoked': 0, 'kind': 'ALL'})

        # İkinci çağrı no-op: revoked_at değişmemeli, satır eklenip silinmemeli.
        rows = ConsentRecord.objects.filter(user_key='patient_a')
        self.assertEqual(rows.count(), 2)
        for row in rows:
            self.assertEqual(row.revoked_at, stamped[row.id], 'revoked_at değişmemeli')

    def test_kind_filter_revokes_only_that_kind(self):
        kvkk, open_consent = self._seed_active_pair('patient_a')
        client = self._client(self.patient_user)

        response = client.post(self.URL, {'kind': 'KVKK'}, format='json')

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json(), {'revoked': 1, 'kind': 'KVKK'})
        kvkk.refresh_from_db()
        open_consent.refresh_from_db()
        self.assertIsNotNone(kvkk.revoked_at, 'KVKK satırı geri alınmalı')
        self.assertIsNone(open_consent.revoked_at, 'OPEN_CONSENT etkin kalmalı')

    def test_revoke_does_not_touch_other_users_consent(self):
        # IDOR/isolation: A kendi onayını geri alırken B'nin satırlarına
        # dokunamamalı. Kimlik yalnız request.user'dan türetildiği için B'nin
        # user_key'i filtrenin dışında kalır.
        self._seed_active_pair('patient_a')
        b_kvkk, b_open = self._seed_active_pair('patient_b')
        client = self._client(self.patient_user)

        response = client.post(self.URL, {}, format='json')

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['revoked'], 2)
        b_kvkk.refresh_from_db()
        b_open.refresh_from_db()
        self.assertIsNone(b_kvkk.revoked_at, 'B kullanıcısının KVKK onayı dokunulmamalı')
        self.assertIsNone(b_open.revoked_at, 'B kullanıcısının açık rızası dokunulmamalı')

    def test_invalid_kind_returns_400(self):
        self._seed_active_pair('patient_a')
        client = self._client(self.patient_user)

        response = client.post(self.URL, {'kind': 'NOPE'}, format='json')

        self.assertEqual(response.status_code, 400, response.content)
        # Geçersiz istek hiçbir satırı geri almamalı.
        self.assertEqual(
            ConsentRecord.objects.filter(user_key='patient_a', revoked_at__isnull=True).count(),
            2,
            'Geçersiz kind sonrası onaylar etkin kalmalı',
        )

    def test_unauthenticated_returns_401(self):
        self._seed_active_pair('patient_a')

        response = APIClient().post(self.URL, {}, format='json')

        self.assertEqual(response.status_code, 401, response.content)
        # Kimliksiz istek hiçbir satırı geri almamalı.
        self.assertEqual(
            ConsentRecord.objects.filter(user_key='patient_a', revoked_at__isnull=True).count(),
            2,
        )
