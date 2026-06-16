from __future__ import annotations

from django.test import SimpleTestCase, override_settings

from clinicui.services.notify.sms import SMSDispatcher, normalize_phone_number, send_sms


class TwilioSMSIntegrationTests(SimpleTestCase):
    def test_normalize_turkish_phone_numbers_to_e164(self):
        self.assertEqual(normalize_phone_number('0530 111 22 33'), '+905301112233')
        self.assertEqual(normalize_phone_number('5301112233'), '+905301112233')
        self.assertEqual(normalize_phone_number('00905301112233'), '+905301112233')
        self.assertEqual(normalize_phone_number('+905301112233'), '+905301112233')

    @override_settings(TWILIO_ENABLED=False)
    def test_send_sms_disabled_mode_does_not_require_twilio_credentials(self):
        result = send_sms('05301112233', 'Hekim+ test SMS bildirimi.')
        self.assertTrue(result.success)
        self.assertEqual(result.provider, 'twilio-disabled')
        self.assertEqual(result.status, 'skipped')

    @override_settings(TWILIO_ENABLED=False)
    def test_sms_dispatcher_persists_pending_when_twilio_disabled(self):
        class DoctorStub:
            phone = '05301112233'
            full_name = 'Dr Test'
            username = 'dr-test'

        class PatientStub:
            full_name = 'Hasta Test'

        class DiaryStub:
            id = 'diary-test'

        result = SMSDispatcher().dispatch(
            doctor=DoctorStub(),
            patient=PatientStub(),
            diary=DiaryStub(),
            analysis_payload={'risk_level': 'HIGH', 'risk_score': 0.91},
        )
        self.assertEqual(result.channel, 'SMS')
        self.assertEqual(result.status, 'PENDING')
