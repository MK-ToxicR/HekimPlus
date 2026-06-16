"""OTP session hardening tests (P0 #5).

`_send_new_sms_code` plaintext OTP'yi `sms_otp_debug` altında session'a
sadece DEBUG modunda yazmalı. Prod-benzeri (DEBUG=False) çalıştırmalarda
session'da kalmamalı — UI ona zaten ulaşamıyordu ama bir önceki DEBUG
session'dan kalıntı kalmamasını da garanti ediyoruz.

OTP doğrulama karşılaştırması `hmac.compare_digest` ile yapılır (constant-time);
fonksiyonel davranış değişmedi, sadece timing leak'ı kapatıldı.
"""
from __future__ import annotations

from django.test import RequestFactory, TestCase, override_settings
from django.contrib.sessions.middleware import SessionMiddleware

from clinicui.views import _send_new_sms_code


def _request_with_session() -> 'HttpRequest':
    """Minimal request with a real session dict — _send_new_sms_code'un ihtiyacı bu."""
    factory = RequestFactory()
    request = factory.get('/login/sms/')
    middleware = SessionMiddleware(get_response=lambda r: None)
    middleware.process_request(request)
    request.session.save()
    return request


class SendNewSmsCodeSessionScrubTests(TestCase):
    @override_settings(DEBUG=True)
    def test_debug_mode_writes_plaintext_otp_to_session(self):
        request = _request_with_session()
        otp, result = _send_new_sms_code(request)
        self.assertEqual(request.session.get('sms_otp_debug'), otp)
        self.assertTrue(result.success)
        # Hash field her zaman set olur.
        self.assertTrue(request.session.get('sms_otp_hash'))

    @override_settings(DEBUG=False)
    def test_non_debug_mode_does_not_write_plaintext_otp_to_session(self):
        request = _request_with_session()
        _send_new_sms_code(request)
        self.assertNotIn('sms_otp_debug', request.session)
        # Hash bilgisi yine de kaydedilir (verify akışı kullanır).
        self.assertTrue(request.session.get('sms_otp_hash'))

    @override_settings(DEBUG=False)
    def test_non_debug_mode_pops_stale_debug_value(self):
        """Prod'a DEBUG=True ile başlayıp DEBUG=False ile devam etme senaryosu —
        eski plaintext OTP session'da kalmamalı.
        """
        request = _request_with_session()
        request.session['sms_otp_debug'] = '654321'  # önceki DEBUG run kalıntısı
        request.session.save()
        _send_new_sms_code(request)
        self.assertNotIn('sms_otp_debug', request.session)
