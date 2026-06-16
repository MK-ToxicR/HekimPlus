from __future__ import annotations

import time

from django.test import Client, TestCase, override_settings

from backend_data.models import (
    AnalysisResult,
    DiaryEntry,
    Doctor,
    Notification,
    Patient,
    User,
)
from backend_data.utils import stable_id
from clinicui.backend_core.pipeline import run_analysis_pipeline_now


TEST_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']


# M-6 — Kriz-alarm uçtan uca yolunun deterministik kanıtı.
#
# Demo'nun manşet yeteneği: danışan günlüğü → risk analizi → HIGH →
# RISK_ALERT bildirimi → doktor panosunda görünür. Bu test o zinciri tek
# bir senkron çağrıyla (run_analysis_pipeline_now) doğrular. Hiçbir ML modeli
# yüklenmez: default RISK_BACKEND=keyword, kriz ifadesi içeren bir TEXT
# transkript HIGH'ı tetiklemeye yeter (whisper/transformers gerekmez).
#
# Eşleşen tetikleyici ifadeler HIGH_RISK_KEYWORDS'ten gelir
# (clinicui/services/risk/keyword.py): 'kendime zarar', 'yaşamak istemiyorum'.
@override_settings(PASSWORD_HASHERS=TEST_HASHERS)
class CrisisAlertPipelineTests(TestCase):
    def setUp(self):
        self.password = 'Pass12345!'
        self.doctor_user = User.objects.create_user(
            username='doctor_crisis',
            password=self.password,
            role=User.ROLE_DOCTOR,
        )
        self.patient_user = User.objects.create_user(
            username='patient_crisis',
            password=self.password,
            role=User.ROLE_PATIENT,
        )
        self.doctor = Doctor.objects.create(
            id=stable_id('doctor', self.doctor_user.username),
            user=self.doctor_user,
            username=self.doctor_user.username,
            full_name='Dr Crisis',
        )
        self.patient = Patient.objects.create(
            id=stable_id('patient', self.patient_user.username),
            user=self.patient_user,
            doctor=self.doctor,
            username=self.patient_user.username,
            full_name='Patient Crisis',
            approved=True,
        )

    def _session_client(self, *, role: str, username: str, full_name: str) -> Client:
        client = Client()
        session = client.session
        session['auth_ok'] = True
        session['role'] = role
        session['user_key'] = username
        session['user_name'] = full_name
        session.save()
        return client

    def _make_entry(self, *, seed: str, transcript_text: str, stress: int = 0) -> DiaryEntry:
        return DiaryEntry.objects.create(
            id=stable_id('diary', seed),
            patient=self.patient,
            doctor=self.doctor,
            patient_key=self.patient.username,
            patient_name=self.patient.full_name,
            doctor_name=self.doctor.full_name,
            transcript_text=transcript_text,
            status=DiaryEntry.STATUS_PENDING,
            event_timestamp=int(time.time()),
            stress=stress,
            mood='gergin',
            sleep='Orta',
        )

    # POSITIVE — kriz transkripti HIGH + RISK_ALERT + panoda görünür üretmeli.
    def test_crisis_transcript_yields_high_risk_alert_on_dashboard(self):
        entry = self._make_entry(
            seed='crisis-positive',
            transcript_text=(
                'Son zamanlarda kendime zarar vermeyi düşünüyorum, '
                'yaşamak istemiyorum.'
            ),
        )

        result = run_analysis_pipeline_now(entry.id)

        # 1) AnalysisResult: HIGH + skor >= 0.8 (keyword analyzer 0–1 uzayı).
        analysis = result['analysis']
        self.assertEqual(
            analysis['risk_level'],
            AnalysisResult.RISK_HIGH,
            f"kriz ifadesi HIGH üretmeli, gözlenen: {analysis['risk_level']}",
        )
        self.assertGreaterEqual(
            float(analysis['risk_score']),
            0.8,
            f"HIGH risk skoru >= 0.8 olmalı, gözlenen: {analysis['risk_score']}",
        )
        # DB satırı da aynı sonucu taşımalı.
        analysis_row = AnalysisResult.objects.get(diary_entry=entry)
        self.assertEqual(analysis_row.risk_level, AnalysisResult.RISK_HIGH)
        self.assertGreaterEqual(analysis_row.risk_score, 0.8)
        # intensity, risk_level ile hizalı kalmalı (HIGH risk → HIGH intensity).
        self.assertEqual(analysis_row.intensity, AnalysisResult.INTENSITY_HIGH)

        # 2) DiaryEntry COMPLETED'a geçmeli (PENDING → PROCESSING → COMPLETED).
        entry.refresh_from_db()
        self.assertEqual(entry.status, DiaryEntry.STATUS_COMPLETED)

        # 3) HARD assertion: doktor+danışan için RISK_ALERT bildirimi var olmalı.
        alert_qs = Notification.objects.filter(
            diary_entry=entry,
            doctor=self.doctor,
            patient=self.patient,
            type=Notification.TYPE_RISK_ALERT,
        )
        self.assertTrue(
            alert_qs.exists(),
            'kriz analizi RISK_ALERT bildirimi üretmeli',
        )
        # In-app kanalı UI feed'ini besler — panoda görünmesinin önkoşulu.
        self.assertTrue(
            alert_qs.filter(channel=Notification.CHANNEL_IN_APP).exists(),
            'RISK_ALERT in-app kanalında olmalı (pano feed kaynağı)',
        )

        # 4) Pano yüzeyi: doktor oturumu GET /api/notifications/ ile alarmı görür.
        doctor_client = self._session_client(
            role='doctor',
            username=self.doctor.username,
            full_name=self.doctor.full_name,
        )
        response = doctor_client.get('/api/notifications/')
        self.assertEqual(response.status_code, 200, response.content)
        payload = response.json()
        self.assertTrue(payload.get('ok'))
        risk_items = [
            item for item in payload.get('items', [])
            if item.get('type') == Notification.TYPE_RISK_ALERT
        ]
        self.assertTrue(
            risk_items,
            'doktor panosu bildirim listesi RISK_ALERT içermeli',
        )
        # Başlık/metin demo'da gösterilen içerikle eşleşmeli.
        top = risk_items[0]
        self.assertEqual(top['title'], 'Yüksek risk sinyali')
        self.assertIn(self.patient.full_name, top['text'])
        self.assertIn('HIGH', top['text'])

    # NEGATIVE control — sakin transkript HIGH ÜRETMEMELİ, RISK_ALERT olmamalı.
    # Bu, testin gerçekten ayırt ettiğini (her transkripte HIGH demediğini) kanıtlar.
    def test_calm_transcript_does_not_trigger_risk_alert(self):
        entry = self._make_entry(
            seed='crisis-negative',
            transcript_text='Bugün kendimi iyi hissediyorum, her şey yolunda.',
            stress=2,
        )

        result = run_analysis_pipeline_now(entry.id)

        analysis = result['analysis']
        self.assertNotEqual(
            analysis['risk_level'],
            AnalysisResult.RISK_HIGH,
            f"sakin ifade HIGH ÜRETMEMELİ, gözlenen: {analysis['risk_level']}",
        )
        self.assertFalse(
            Notification.objects.filter(
                diary_entry=entry,
                type=Notification.TYPE_RISK_ALERT,
            ).exists(),
            'sakin transkript RISK_ALERT üretmemeli',
        )


# Regresyon: _intensity_from_analysis 0–1 risk_score uzayında çalışmalı.
# Eski kod 70/40 ile karşılaştırıyordu (ölü dal) — 0.86 gibi gerçek bir HIGH
# skoru yanlışlıkla LOW intensity'ye düşüyordu. Ayrıca sembolik risk_level
# otoriter olmalı; HIGH/MED/LOW asla intensity ile çelişmemeli.
class IntensityFromAnalysisTests(TestCase):
    def _intensity(self, **payload):
        from clinicui.backend_core.storage import _intensity_from_analysis
        return _intensity_from_analysis(payload)

    def test_high_numeric_score_maps_to_high_intensity(self):
        # 0.86 — sözleşmenin HIGH bandı. Etiket gelmese bile sayısal yedek
        # yol bunu HIGH intensity'ye taşımalı (eski kod LOW döndürürdü).
        self.assertEqual(
            self._intensity(risk_score=0.86),
            AnalysisResult.INTENSITY_HIGH,
        )

    def test_numeric_fallback_bands(self):
        self.assertEqual(self._intensity(risk_score=0.45), AnalysisResult.INTENSITY_MEDIUM)
        self.assertEqual(self._intensity(risk_score=0.2), AnalysisResult.INTENSITY_LOW)

    def test_symbolic_risk_level_is_authoritative(self):
        # MEDIUM bandı 0.82'ye kadar çıkabilir; sembolik etiket otoriter olduğu
        # için intensity HIGH'a kaçmamalı (çelişme önlenir).
        self.assertEqual(
            self._intensity(risk_level='MEDIUM', risk_score=0.82),
            AnalysisResult.INTENSITY_MEDIUM,
        )
        self.assertEqual(
            self._intensity(risk_level='HIGH', risk_score=0.86),
            AnalysisResult.INTENSITY_HIGH,
        )
        # LOW etiketi + sınırda sayısal skor: yine LOW (çelişme yok).
        self.assertEqual(
            self._intensity(risk_level='LOW', risk_score=0.45),
            AnalysisResult.INTENSITY_LOW,
        )
