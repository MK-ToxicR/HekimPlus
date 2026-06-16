from __future__ import annotations

from unittest import mock

from django.test import Client, TestCase


class LegacyBackendViewLoggingTests(TestCase):
    """Legacy backend view'leri arızada artık sessizce yutmuyor.

    Önceki davranış: backend fonksiyonu patlarsa `except Exception: rows = []`
    hatayı tamamen gizliyordu. Yeni davranış: graceful boş-liste kontratı
    (`{"ok": True, ...}`) korunur AMA logger.exception ile iz bırakılır.
    """

    def _doctor_session(self) -> Client:
        client = Client()
        session = client.session
        session['auth_ok'] = True
        session['role'] = 'doctor'
        session['user_key'] = 'doctor_x'
        session['user_name'] = 'Doctor X'
        session.save()
        return client

    def _patient_session(self) -> Client:
        client = Client()
        session = client.session
        session['auth_ok'] = True
        session['role'] = 'patient'
        session['user_key'] = 'patient_x'
        session['user_name'] = 'Patient X'
        session.save()
        return client

    def test_doctor_patients_logs_and_keeps_contract_on_failure(self):
        client = self._doctor_session()
        with mock.patch(
            'clinicui.views.list_doctor_patients_backend',
            side_effect=RuntimeError('boom'),
        ):
            with self.assertLogs('clinicui.views', level='ERROR') as logs:
                response = client.get('/api/backend/doctor/patients/')

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json(), {'ok': True, 'items': []})
        self.assertTrue(
            any('api_backend_doctor_patients failed' in line for line in logs.output),
            logs.output,
        )

    def test_patient_history_selection_logs_on_failure(self):
        client = self._doctor_session()
        with mock.patch(
            'clinicui.views.list_doctor_patients_backend',
            side_effect=RuntimeError('boom'),
        ), mock.patch('clinicui.views.list_patient_history', return_value=[]):
            with self.assertLogs('clinicui.views', level='ERROR') as logs:
                response = client.get('/api/backend/patient/history/')

        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertTrue(body['ok'])
        self.assertEqual(body['items'], [])
        self.assertTrue(
            any('patient-selection failed' in line for line in logs.output),
            logs.output,
        )

    def test_patient_history_query_logs_and_keeps_contract_on_failure(self):
        client = self._patient_session()
        with mock.patch(
            'clinicui.views.list_patient_history',
            side_effect=RuntimeError('boom'),
        ):
            with self.assertLogs('clinicui.views', level='ERROR') as logs:
                response = client.get('/api/backend/patient/history/')

        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertTrue(body['ok'])
        self.assertEqual(body['items'], [])
        self.assertTrue(
            any('api_backend_patient_history query failed' in line for line in logs.output),
            logs.output,
        )
