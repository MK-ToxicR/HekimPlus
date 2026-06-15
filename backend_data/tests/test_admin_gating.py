from __future__ import annotations

from django.test import TestCase


class AdminGatingTests(TestCase):
    """Django admin yüzeyi default kapalı (DJANGO_ADMIN_ENABLE=False).

    Projede superuser yok; /admin/ bağlı kalmamalı. Flag kapalıyken route hiç
    kayıtlı değildir, dolayısıyla login redirect değil düz 404 beklenir.
    """

    def test_admin_returns_404_when_disabled_by_default(self):
        response = self.client.get('/admin/')
        self.assertEqual(response.status_code, 404)
