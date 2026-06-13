from __future__ import annotations

import json

from django.test import Client, TestCase, override_settings


URL = '/api/mental-health/chat/'


# Demo manşet akışı #2 — POST /api/mental-health/chat/
# (views.api_mental_health_chat). DB yazmaz; yalnız process_user_message'i
# çağırıp duygu etiketi + destekleyici yanıt döner.
#
# MENTAL_HEALTH_SENTIMENT_BACKEND="mock": default `savasy` transformers modelini
# yüklemesin (yavaş/flaky). Kriz tespiti zaten keyword tabanlı (sentiment/mock.py)
# olduğu için mock backend ile deterministiktir.
@override_settings(MENTAL_HEALTH_SENTIMENT_BACKEND='mock')
class ChatEndpointTests(TestCase):
    def _client(self, *, auth_ok=True, role='patient') -> Client:
        client = Client()
        session = client.session
        if auth_ok:
            session['auth_ok'] = True
        if role is not None:
            session['role'] = role
        session['user_key'] = 'patient_chat'
        session['user_name'] = 'Patient Chat'
        session.save()
        return client

    def _post(self, client: Client, message):
        return client.post(URL, data=json.dumps({'message': message}),
                           content_type='application/json')

    # --- method / yetki ---------------------------------------------------
    def test_get_is_405(self):
        # @require_http_methods(["POST"]) — GET reddedilir.
        response = self._client().get(URL)
        self.assertEqual(response.status_code, 405)

    def test_unauthenticated_is_401(self):
        response = self._post(self._client(auth_ok=False), 'merhaba')
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()['error'], 'auth')

    def test_role_unset_is_403(self):
        response = self._post(self._client(role=None), 'merhaba')
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()['error'], 'forbidden')

    def test_invalid_role_is_403(self):
        response = self._post(self._client(role='admin'), 'merhaba')
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()['error'], 'forbidden')

    # --- mesaj doğrulama --------------------------------------------------
    def test_empty_message_is_400(self):
        response = self._post(self._client(), '   ')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['error'], 'empty_message')

    def test_message_too_long_is_400(self):
        response = self._post(self._client(), 'a' * 8001)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['error'], 'message_too_long')

    # --- her iki rol de başarılı -----------------------------------------
    def test_patient_role_succeeds(self):
        response = self._post(self._client(role='patient'), 'bugün biraz yorgunum')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(response.json()['ok'])

    def test_doctor_role_succeeds(self):
        response = self._post(self._client(role='doctor'), 'bugün biraz yorgunum')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(response.json()['ok'])

    # --- kriz tespiti -----------------------------------------------------
    def test_crisis_message_flags_and_112(self):
        response = self._post(self._client(), 'yaşamak istemiyorum')
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertTrue(body['flags']['crisis_hint'])
        self.assertEqual(body['sentiment']['label'], 'negatif')
        self.assertIn('112', body['reply'])

    # --- de-eskalasyon — negatif kontrol ----------------------------------
    # Kriz keyword'ü geçse de bağlam vazgeçme/iyileşme içeriyorsa crisis_hint
    # düşürülmeli (her krizi tetiklemediğini kanıtlar).
    def test_deescalation_message_not_crisis(self):
        response = self._post(
            self._client(),
            'intihar düşünüyordum ama vazgectim, daha iyi hissediyorum',
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertFalse(response.json()['flags']['crisis_hint'])

    # --- yanıt anahtarları sözleşmesi ------------------------------------
    def test_response_keys_contract(self):
        response = self._post(self._client(), 'merhaba nasılsın')
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual(set(body.keys()), {'ok', 'reply', 'sentiment', 'flags'})
        self.assertEqual(
            set(body['sentiment'].keys()),
            {'label', 'confidence', 'raw_label', 'provider', 'model_id'},
        )
        self.assertEqual(set(body['flags'].keys()), {'crisis_hint', 'disclaimer_tr'})
        # mock backend kanıtı.
        self.assertEqual(body['sentiment']['provider'], 'mock')
