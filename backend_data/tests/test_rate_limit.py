"""IP-bazlı rate-limit testleri (T0 — biggest-risk fix).

Eski savunma: `login_view` başarısız deneme sayacını SESSION'a yazıyordu
(`login_failed_count`/`login_locked_until`). Saldırgan session cookie'sini
göndermeyip/silip sayacı her istekte sıfırlayabiliyordu → sınırsız parola
denemesi. Yeni savunma: `clinicui.views.ip_ratelimit` IP anahtarını paylaşımlı
cache'te tutar (prod'da Redis), böylece cookie silmek limiti sıfırlamaz.

Not: rate-limit testlerde default KAPALIDIR (`'test' in sys.argv`), çünkü test
client tüm isteklerde 127.0.0.1 kullanır ve mevcut suite'i tetiklerdi. Bu sınıf
`@override_settings(RATELIMIT_ENABLE=True)` ile bilinçli olarak açar ve her test
öncesi cache'i temizler (LocMemCache, process içi).
"""
from __future__ import annotations

from django.core.cache import cache
from django.test import TestCase, override_settings


@override_settings(RATELIMIT_ENABLE=True)
class IpRateLimitTests(TestCase):
    LOGIN_URL = '/login/'
    # settings.RATELIMIT_RATES['login'] default '10/m' → 10 geçer, 11. bloklanır.
    LOGIN_LIMIT = 10

    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    def _post_login(self):
        # Bilerek `consent_ack`/`kvkk_ack` göndermiyoruz: view consent kontrolünde
        # 200 ile döner ve session-scoped lockout sayacını ARTIRMAZ (authenticate'e
        # hiç gelmez). Böylece yalnız IP rate-limit davranışını izole ederiz.
        return self.client.post(
            self.LOGIN_URL,
            {'username': 'x', 'password': 'y', 'role': 'doctor'},
        )

    def test_login_blocks_after_ip_rate_exceeded(self):
        statuses = [self._post_login().status_code for _ in range(self.LOGIN_LIMIT + 1)]
        # İlk N istek limitlenmemeli (consent hatası → 200).
        self.assertNotIn(429, statuses[:self.LOGIN_LIMIT], f'erken limit: {statuses}')
        # (N+1). istek 429.
        self.assertEqual(statuses[self.LOGIN_LIMIT], 429, f'beklenen 429: {statuses}')

    def test_clearing_session_cookie_does_not_reset_ip_limit(self):
        """Asıl güvenlik iddiası: cookie silmek artık bypass DEĞİL."""
        for _ in range(self.LOGIN_LIMIT + 1):
            self._post_login()
        # Saldırgan session cookie'sini siler — eski session-lockout'u sıfırlardı.
        self.client.cookies.clear()
        # IP anahtarı değişmediği için hâlâ bloklu.
        self.assertEqual(self._post_login().status_code, 429)

    def test_429_response_carries_retry_after(self):
        for _ in range(self.LOGIN_LIMIT + 1):
            resp = self._post_login()
        self.assertEqual(resp.status_code, 429)
        self.assertIn('Retry-After', resp.headers)

    @override_settings(RATELIMIT_ENABLE=False)
    def test_no_limit_when_flag_disabled(self):
        # Bayrak kapalıyken (testlerin default'u) hiç 429 olmamalı.
        statuses = [self._post_login().status_code for _ in range(self.LOGIN_LIMIT + 5)]
        self.assertNotIn(429, statuses)
