from __future__ import annotations

from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from backend_data.models import User


TEST_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']


@override_settings(PASSWORD_HASHERS=TEST_HASHERS)
class JWTLogoutTests(TestCase):
    """JWT logout = refresh token blacklist (server-side oturum yok).

    Logout sonrası aynı refresh ile token yenileme reddedilmeli (blacklisted).
    """

    def setUp(self):
        self.password = 'Pass12345!'
        self.user = User.objects.create_user(
            username='patient_logout',
            password=self.password,
            role=User.ROLE_PATIENT,
        )

    def _obtain_tokens(self) -> dict:
        client = APIClient()
        response = client.post(
            '/api/v1/auth/token/',
            {'username': self.user.username, 'password': self.password},
            format='json',
        )
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def test_logout_blacklists_refresh_token(self):
        tokens = self._obtain_tokens()
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")

        logout = client.post(
            '/api/v1/auth/logout/',
            {'refresh': tokens['refresh']},
            format='json',
        )
        self.assertEqual(logout.status_code, 205, logout.content)

        # Blacklist'lenmiş refresh ile yenileme reddedilmeli.
        refresh = APIClient().post(
            '/api/v1/auth/token/refresh/',
            {'refresh': tokens['refresh']},
            format='json',
        )
        self.assertEqual(refresh.status_code, 401, refresh.content)

    def test_logout_without_access_token_still_blacklists(self):
        # AllowAny: revokasyonun kimliği refresh'in kendisidir, canlı access
        # gerekmez. Access süresi dolsa bile kullanıcı refresh'ini öldürebilmeli.
        tokens = self._obtain_tokens()
        logout = APIClient().post(
            '/api/v1/auth/logout/',
            {'refresh': tokens['refresh']},
            format='json',  # Authorization header YOK.
        )
        self.assertEqual(logout.status_code, 205, logout.content)

        # Blacklist'lenmiş refresh ile yenileme yine de reddedilmeli.
        refresh = APIClient().post(
            '/api/v1/auth/token/refresh/',
            {'refresh': tokens['refresh']},
            format='json',
        )
        self.assertEqual(refresh.status_code, 401, refresh.content)

    def test_logout_with_missing_refresh_returns_400(self):
        # Boş gövde → 400 (auth header olsun olmasın aynı).
        response = APIClient().post('/api/v1/auth/logout/', {}, format='json')
        self.assertEqual(response.status_code, 400, response.content)

    def test_logout_with_invalid_refresh_returns_400(self):
        # Çöp string TokenError'a düşer → 400 (TokenError branch'i).
        response = APIClient().post(
            '/api/v1/auth/logout/',
            {'refresh': 'not-a-real-token'},
            format='json',
        )
        self.assertEqual(response.status_code, 400, response.content)

    def test_refresh_token_rotation_blacklists_old(self):
        # ROTATE_REFRESH_TOKENS + BLACKLIST_AFTER_ROTATION end-to-end:
        # her refresh yeni token üretir, eskiyi blacklist'e atar → replay yok.
        tokens = self._obtain_tokens()
        refresh1 = tokens['refresh']

        rotated = APIClient().post(
            '/api/v1/auth/token/refresh/',
            {'refresh': refresh1},
            format='json',
        )
        self.assertEqual(rotated.status_code, 200, rotated.content)
        refresh2 = rotated.json().get('refresh')
        self.assertIsNotNone(refresh2, rotated.content)
        self.assertNotEqual(refresh2, refresh1)

        # refresh1 rotasyondan sonra blacklist'li: tekrar kullanım 401.
        replay = APIClient().post(
            '/api/v1/auth/token/refresh/',
            {'refresh': refresh1},
            format='json',
        )
        self.assertEqual(replay.status_code, 401, replay.content)
