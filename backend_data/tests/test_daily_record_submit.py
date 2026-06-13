from __future__ import annotations

import json
import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings

from backend_data.models import AnalysisResult, DiaryEntry, Doctor, Notification, Patient, User
from backend_data.utils import stable_id


TEST_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']

URL = '/api/daily-record/'


# Demo manşet akışı #1 — POST /api/daily-record/ (views.save_daily_record).
#
# Deterministik kılan kararlar (code review notlarıyla birebir):
#   - MENTAL_HEALTH_SENTIMENT_BACKEND="mock": free_text varsa process_user_message
#     çağrılıyor; default `savasy` transformers modelini yükler (yavaş/flaky).
#   - RISK_BACKEND=keyword + ANALYSIS_PIPELINE_MODE=sync (settings default): tüm
#     pipeline request thread'inde senkron koşar, Celery/Redis gerekmez. Kriz
#     ifadeleri keyword analyzer'dan (HIGH_RISK_KEYWORDS): 'kendime zarar'.
#   - MEDIA_ROOT temp dir: audio store eden her test izole + temizlenir
#     (setUpClass/tearDownClass deseni test_rbac_api.py'den).
@override_settings(PASSWORD_HASHERS=TEST_HASHERS, MENTAL_HEALTH_SENTIMENT_BACKEND='mock')
class DailyRecordSubmitTests(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._media_dir = tempfile.mkdtemp(prefix='hekimplus-daily-media-')
        cls._media_override = override_settings(MEDIA_ROOT=cls._media_dir)
        cls._media_override.enable()

    @classmethod
    def tearDownClass(cls):
        cls._media_override.disable()
        shutil.rmtree(cls._media_dir, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        self.password = 'Pass12345!'
        self.doctor_user = User.objects.create_user(
            username='doctor_daily',
            password=self.password,
            role=User.ROLE_DOCTOR,
        )
        self.patient_user = User.objects.create_user(
            username='patient_daily',
            password=self.password,
            role=User.ROLE_PATIENT,
        )
        self.doctor = Doctor.objects.create(
            id=stable_id('doctor', self.doctor_user.username),
            user=self.doctor_user,
            username=self.doctor_user.username,
            full_name='Dr Daily',
        )
        self.patient = Patient.objects.create(
            id=stable_id('patient', self.patient_user.username),
            user=self.patient_user,
            doctor=self.doctor,
            username=self.patient_user.username,
            full_name='Patient Daily',
            approved=True,
        )

    # test_crisis_alert_pipeline.py ile aynı session-auth deseni.
    def _session_client(self, *, role: str, username: str, full_name: str) -> Client:
        client = Client()
        session = client.session
        session['auth_ok'] = True
        session['role'] = role
        session['user_key'] = username
        session['user_name'] = full_name
        session.save()
        return client

    def _patient_client(self) -> Client:
        return self._session_client(
            role='patient',
            username=self.patient.username,
            full_name=self.patient.full_name,
        )

    def _post_json(self, client: Client, payload: dict):
        return client.post(URL, data=json.dumps(payload), content_type='application/json')

    # --- yetki ------------------------------------------------------------
    def test_unauthenticated_is_403(self):
        response = Client().post(URL, data=json.dumps({'record_text': 'x'}),
                                 content_type='application/json')
        self.assertEqual(response.status_code, 403)

    def test_doctor_role_is_403(self):
        client = self._session_client(
            role='doctor',
            username=self.doctor.username,
            full_name=self.doctor.full_name,
        )
        response = self._post_json(client, {'record_text': 'x'})
        self.assertEqual(response.status_code, 403)

    # --- giriş doğrulama --------------------------------------------------
    def test_invalid_stress_is_400(self):
        response = self._post_json(self._patient_client(), {'stress': 'abc'})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['error'], 'invalid_stress')

    def test_empty_record_is_400(self):
        # record_text yok + audio yok → empty_record.
        response = self._post_json(self._patient_client(), {'stress': 2})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['error'], 'empty_record')

    # --- audio doğrulama --------------------------------------------------
    def test_audio_empty_file_is_400(self):
        upload = SimpleUploadedFile(name='x.wav', content=b'', content_type='audio/wav')
        response = self._patient_client().post(URL, data={'audio': upload})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['error'], 'audio_empty')

    def test_audio_wrong_extension_is_400(self):
        upload = SimpleUploadedFile(name='note.txt', content=b'merhaba', content_type='text/plain')
        response = self._patient_client().post(URL, data={'audio': upload})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['error'], 'audio_type_not_allowed')

    @override_settings(DAILY_AUDIO_MAX_BYTES=10)
    def test_audio_too_large_is_400(self):
        # 15 baytlık RIFF içeriği 10 baytlık eşiği aşar.
        upload = SimpleUploadedFile(
            name='big.wav',
            content=b'RIFF\x00\x00\x00\x00WAVEfmt ',
            content_type='audio/wav',
        )
        response = self._patient_client().post(URL, data={'audio': upload})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['error'], 'audio_too_large')

    # --- self-report risk/badge eşlemesi (views._record_risk) -------------
    def test_self_report_risk_badge_mapping(self):
        cases = [
            (3, 'Düşük', 'ok'),
            (4, 'Orta', 'mid'),
            (7, 'Yüksek', 'warn'),
            (99, 'Yüksek', 'warn'),  # 99 → max 10'a clamp → Yüksek/warn
        ]
        client = self._patient_client()
        for stress, risk, badge in cases:
            with self.subTest(stress=stress):
                response = self._post_json(client, {'stress': stress, 'record_text': f'gun {stress}'})
                self.assertEqual(response.status_code, 200, response.content)
                body = response.json()
                self.assertEqual(body['risk'], risk)
                self.assertEqual(body['badge'], badge)

    # --- text success (kriz) ---------------------------------------------
    def test_crisis_text_persists_high_risk_and_alert(self):
        response = self._post_json(
            self._patient_client(),
            {'record_text': 'kendime zarar vermeyi düşünüyorum'},
        )
        self.assertEqual(response.status_code, 200, response.content)

        # DiaryEntry persist edilmeli.
        entries = list(DiaryEntry.objects.filter(patient=self.patient))
        self.assertEqual(len(entries), 1, 'tek bir DiaryEntry yazılmalı')
        entry = entries[0]

        # Senkron pipeline AnalysisResult HIGH üretmeli.
        analysis = AnalysisResult.objects.get(diary_entry=entry)
        self.assertEqual(analysis.risk_level, AnalysisResult.RISK_HIGH)

        # RISK_ALERT bildirimi var olmalı.
        self.assertTrue(
            Notification.objects.filter(
                diary_entry=entry,
                type=Notification.TYPE_RISK_ALERT,
            ).exists(),
            'kriz metni RISK_ALERT bildirimi üretmeli',
        )

    # --- text success (sakin) — negatif kontrol --------------------------
    def test_calm_text_no_high_no_alert(self):
        response = self._post_json(
            self._patient_client(),
            {'record_text': 'bugün kendimi iyi hissediyorum'},
        )
        self.assertEqual(response.status_code, 200, response.content)

        entry = DiaryEntry.objects.get(patient=self.patient)
        analysis = AnalysisResult.objects.get(diary_entry=entry)
        self.assertNotEqual(analysis.risk_level, AnalysisResult.RISK_HIGH)
        self.assertFalse(
            Notification.objects.filter(
                diary_entry=entry,
                type=Notification.TYPE_RISK_ALERT,
            ).exists(),
            'sakin metin RISK_ALERT üretmemeli',
        )

    # --- yanıt şekli (FR-6) ----------------------------------------------
    def test_success_response_shape_hides_engine_outputs(self):
        response = self._post_json(self._patient_client(), {'stress': 5, 'record_text': 'normal gun'})
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        # Yalnız self-report tabanlı alanlar dönmeli.
        self.assertEqual(set(body.keys()), {'ok', 'risk', 'badge', 'has_record_today'})
        self.assertTrue(body['ok'])
        self.assertTrue(body['has_record_today'])
        # FR-6: risk engine çıktıları danışana sızdırılmaz.
        self.assertNotIn('risk_level', body)
        self.assertNotIn('risk_score', body)

    # --- bug #1 FIX: uzantısız + content-type'sız audio REDDEDİLİR ---------
    # views.py:104-117 — suffix ve content_type'ın ikisi de boşsa dosya audio
    # olarak tanımlanamaz; artık 400 + audio_type_not_allowed ile reddedilir.
    def test_extensionless_no_contenttype_audio_is_rejected(self):
        upload = SimpleUploadedFile(
            name='recording',  # uzantı yok
            content=b'RIFF\x00\x00\x00\x00WAVEfmt ',
            content_type='',   # content-type yok
        )
        response = self._patient_client().post(URL, data={'audio': upload})
        # Tanımlanamayan dosya: 400 + audio_type_not_allowed.
        self.assertEqual(response.status_code, 400, response.content)
        self.assertEqual(response.json().get('error'), 'audio_type_not_allowed')
        self.assertFalse(
            DiaryEntry.objects.filter(patient=self.patient).exists(),
            'reddedilen audio depolanmamalı',
        )

    # Fix tarayıcı blob şeklini bozmuyor: uzantısız ama GEÇERLİ content-type'lı
    # upload (browser MediaRecorder blob'u) hâlâ kabul edilir.
    def test_extensionless_audio_with_valid_contenttype_is_accepted(self):
        upload = SimpleUploadedFile(
            name='recording',         # uzantı yok
            content=b'RIFF\x00\x00\x00\x00WAVEfmt ',
            content_type='audio/webm',  # geçerli content-type
        )
        response = self._patient_client().post(URL, data={'audio': upload})
        self.assertEqual(response.status_code, 200, response.content)
        entry = DiaryEntry.objects.get(patient=self.patient)
        self.assertNotEqual(entry.audio_uri, '', 'gecerli content-type ile audio depolanmali')
