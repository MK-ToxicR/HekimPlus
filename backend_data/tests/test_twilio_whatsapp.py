from __future__ import annotations

from django.test import SimpleTestCase, override_settings

from clinicui.services.notify.whatsapp import WhatsAppDispatcher, send_whatsapp


class TwilioWhatsAppIntegrationTests(SimpleTestCase):
    @override_settings(TWILIO_WHATSAPP_ENABLED=False)
    def test_send_whatsapp_disabled_mode_does_not_require_twilio_credentials(self):
        result = send_whatsapp('05301112233', 'Hekim+ WhatsApp test')
        self.assertTrue(result.success)
        self.assertEqual(result.provider, 'twilio-whatsapp-disabled')
        self.assertEqual(result.status, 'skipped')

    @override_settings(TWILIO_WHATSAPP_ENABLED=True, TWILIO_ACCOUNT_SID='', TWILIO_AUTH_TOKEN='')
    def test_send_whatsapp_requires_credentials_when_enabled(self):
        result = send_whatsapp('+905301112233', 'Hekim+ WhatsApp test')
        self.assertFalse(result.success)
        self.assertEqual(result.provider, 'twilio-whatsapp')
        self.assertIn('credentials', result.error)


    @override_settings(TWILIO_WHATSAPP_ENABLED=False)
    def test_whatsapp_dispatcher_persists_pending_when_twilio_disabled(self):
        class DoctorStub:
            phone = '05301112233'
            full_name = 'Dr Test'
            username = 'dr-test'

        class PatientStub:
            full_name = 'Hasta Test'

        class DiaryStub:
            id = 'diary-test'

        result = WhatsAppDispatcher().dispatch(
            doctor=DoctorStub(),
            patient=PatientStub(),
            diary=DiaryStub(),
            analysis_payload={'risk_level': 'HIGH', 'risk_score': 0.91},
        )
        self.assertEqual(result.channel, 'WHATSAPP')
        self.assertEqual(result.status, 'PENDING')
