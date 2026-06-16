from __future__ import annotations

import tempfile
import time
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings

from backend_data.models import AnalysisResult, DiaryEntry, Doctor, Patient, User
from backend_data.utils import stable_id
from clinicui.backend_core.pipeline import run_analysis_pipeline_now
from clinicui.services.stt import STTResult, stt_status_from_result


TEST_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']


# T?#STT — /api/transcribe/ yanıtındaki yeni `stt_status` alanının üç durumunu
# deterministik olarak doğrular. STT degradasyonunu istemciye AÇIK eder:
# canlı demoda boş transkript "konuşma yok" sanılıp kriz alarmının sessizce
# atlanmasını engellemek için (bkz. views.transcribe_audio_view).
#
# Gerçek whisper/mock backend'i yüklenmez: view lazy olarak
# `from clinicui.services.stt import get_stt_backend` yaptığı için o sembolü
# patch'leyip elde edilmiş bir STTResult döndüren sahte backend takıyoruz.
# Provider suffix konvansiyonu whisper.py'den birebir alındı:
#   "faster-whisper"               → temiz (suffix yok)
#   "faster-whisper+mock_fallback" → model yüklenemedi, mock'a düştü
#   "faster-whisper+error_fallback"→ transcribe exception, mock'a düştü
_TMP_MEDIA = tempfile.mkdtemp(prefix="stt_status_test_media_")


class _FakeBackend:
    """get_stt_backend()'in döndürdüğü backend yerine geçer; sabit STTResult verir."""

    def __init__(self, result: STTResult) -> None:
        self._result = result
        self.paths: list[str] = []

    def transcribe(self, audio_storage_path: str) -> STTResult:  # noqa: D401
        self.paths.append(audio_storage_path)
        return self._result


@override_settings(MEDIA_ROOT=_TMP_MEDIA)
class TranscribeSttStatusTests(TestCase):
    def _patient_client(self) -> Client:
        # test_crisis_alert_pipeline.py ile aynı session-auth deseni.
        client = Client()
        session = client.session
        session["auth_ok"] = True
        session["role"] = "patient"
        session["user_key"] = "patient_stt"
        session["user_name"] = "Patient STT"
        session.save()
        return client

    def _dummy_audio(self) -> SimpleUploadedFile:
        # _validate_audio_upload'ı geçecek minimum dosya: .wav uzantısı + audio/wav
        # content-type + boş olmayan içerik (RIFF header'lı birkaç bayt yeter).
        return SimpleUploadedFile(
            name="x.wav",
            content=b"RIFF\x00\x00\x00\x00WAVEfmt ",
            content_type="audio/wav",
        )

    def _post_with_stt(self, result: STTResult) -> dict:
        client = self._patient_client()
        with patch(
            "clinicui.services.stt.get_stt_backend",
            return_value=_FakeBackend(result),
        ):
            response = client.post(
                "/api/transcribe/",
                data={"audio": self._dummy_audio()},
            )
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def _result(self, *, text: str, provider: str) -> STTResult:
        return STTResult(
            text=text,
            language="tr",
            duration_s=1.0,
            latency_ms=42,
            provider=provider,
            model_id="test",
        )

    # 1) Normal text + gerçek provider → stt_status == "ok", transcript dolu.
    def test_normal_text_real_provider_is_ok(self):
        body = self._post_with_stt(
            self._result(text="bugün kendimi iyi hissediyorum", provider="faster-whisper")
        )
        self.assertTrue(body["ok"])
        self.assertEqual(body["stt_status"], "ok")
        self.assertEqual(body["transcript"], "bugün kendimi iyi hissediyorum")
        self.assertEqual(body["provider"], "faster-whisper")

    # 2) Boş text (gerçek backend çalıştı ama konuşma yok) → stt_status == "empty".
    def test_empty_text_is_empty(self):
        body = self._post_with_stt(self._result(text="", provider="faster-whisper"))
        self.assertTrue(body["ok"])
        self.assertEqual(body["stt_status"], "empty")
        self.assertEqual(body["transcript"], "")

    # 3) Fallback/error provider (whisper.py'deki gerçek suffix) → stt_status == "degraded".
    #    Fallback path'i boş text döndürse bile (mock stand-in) "degraded" üstündür.
    def test_fallback_provider_is_degraded(self):
        body = self._post_with_stt(
            self._result(text="", provider="faster-whisper+mock_fallback")
        )
        self.assertTrue(body["ok"])
        self.assertEqual(body["stt_status"], "degraded")
        self.assertEqual(body["provider"], "faster-whisper+mock_fallback")

    def test_error_fallback_provider_is_degraded(self):
        body = self._post_with_stt(
            self._result(text="", provider="faster-whisper+error_fallback")
        )
        self.assertTrue(body["ok"])
        self.assertEqual(body["stt_status"], "degraded")

    def test_mock_provider_is_degraded_not_empty(self):
        body = self._post_with_stt(self._result(text="", provider="mock"))
        self.assertTrue(body["ok"])
        self.assertEqual(body["stt_status"], "degraded")
        self.assertEqual(body["provider"], "mock")


class SttStatusClassifierTests(TestCase):
    def _result(self, *, text: str, provider: str) -> STTResult:
        return STTResult(
            text=text,
            language="tr",
            duration_s=1.0,
            latency_ms=42,
            provider=provider,
            model_id="test",
        )

    def test_mock_and_fallback_are_degraded(self):
        self.assertEqual(stt_status_from_result(self._result(text="", provider="mock")), "degraded")
        self.assertEqual(
            stt_status_from_result(self._result(text="", provider="faster-whisper+mock_fallback")),
            "degraded",
        )

    def test_real_empty_is_empty_and_real_text_is_ok(self):
        self.assertEqual(stt_status_from_result(self._result(text="", provider="faster-whisper")), "empty")
        self.assertEqual(stt_status_from_result(self._result(text="merhaba", provider="faster-whisper")), "ok")


@override_settings(PASSWORD_HASHERS=TEST_HASHERS, MENTAL_HEALTH_SENTIMENT_BACKEND="mock")
class SttPipelinePersistenceTests(TestCase):
    def setUp(self):
        self.doctor_user = User.objects.create_user(
            username="doctor_stt_pipeline",
            password="Pass12345!",
            role=User.ROLE_DOCTOR,
        )
        self.patient_user = User.objects.create_user(
            username="patient_stt_pipeline",
            password="Pass12345!",
            role=User.ROLE_PATIENT,
        )
        self.doctor = Doctor.objects.create(
            id=stable_id("doctor", self.doctor_user.username),
            user=self.doctor_user,
            username=self.doctor_user.username,
            full_name="Dr STT Pipeline",
        )
        self.patient = Patient.objects.create(
            id=stable_id("patient", self.patient_user.username),
            user=self.patient_user,
            doctor=self.doctor,
            username=self.patient_user.username,
            full_name="Patient STT Pipeline",
            approved=True,
        )

    def _entry(self, *, seed: str, transcript_text: str = "", audio_uri: str = "diary_audio/patient/audio.wav"):
        return DiaryEntry.objects.create(
            id=stable_id("diary", seed),
            patient=self.patient,
            doctor=self.doctor,
            patient_key=self.patient.username,
            patient_name=self.patient.full_name,
            doctor_name=self.doctor.full_name,
            transcript_text=transcript_text,
            audio_uri=audio_uri,
            status=DiaryEntry.STATUS_PENDING,
            event_timestamp=int(time.time()),
            stress=1,
            mood="normal",
            sleep="Orta",
        )

    def _result(self, *, text: str, provider: str = "faster-whisper") -> STTResult:
        return STTResult(
            text=text,
            language="tr",
            duration_s=3.5,
            latency_ms=77,
            provider=provider,
            model_id="medium",
        )

    def test_audio_only_entry_persists_stt_text_before_risk_analysis(self):
        transcript = "kendime zarar vermeyi düşünüyorum"
        entry = self._entry(seed="stt-persist-text")
        fake_backend = _FakeBackend(self._result(text=transcript))

        with patch("clinicui.services.stt.get_stt_backend", return_value=fake_backend):
            result = run_analysis_pipeline_now(entry.id)

        entry.refresh_from_db()
        self.assertEqual(fake_backend.paths, [entry.audio_uri])
        self.assertEqual(entry.transcript_text, transcript)
        self.assertEqual(result["stt_status"], "ok")
        self.assertEqual(result["stt_provider"], "faster-whisper")
        self.assertEqual(result["stt_model_id"], "medium")
        self.assertEqual(result["stt_latency_ms"], 77)
        self.assertEqual(result["stt_duration_s"], 3.5)
        self.assertEqual(result["analysis"]["risk_level"], AnalysisResult.RISK_HIGH)
        self.assertEqual(
            AnalysisResult.objects.get(diary_entry=entry).risk_level,
            AnalysisResult.RISK_HIGH,
        )

    def test_audio_only_mock_stt_is_visible_as_degraded_and_pipeline_completes(self):
        entry = self._entry(seed="stt-mock-degraded")
        fake_backend = _FakeBackend(self._result(text="", provider="mock"))

        with patch("clinicui.services.stt.get_stt_backend", return_value=fake_backend):
            result = run_analysis_pipeline_now(entry.id)

        entry.refresh_from_db()
        self.assertEqual(fake_backend.paths, [entry.audio_uri])
        self.assertEqual(entry.transcript_text, "")
        self.assertEqual(entry.status, DiaryEntry.STATUS_COMPLETED)
        self.assertEqual(result["stt_status"], "degraded")
        self.assertEqual(result["stt_provider"], "mock")
        self.assertTrue(AnalysisResult.objects.filter(diary_entry=entry).exists())

    def test_existing_transcript_skips_stt_and_is_not_overwritten(self):
        entry = self._entry(
            seed="stt-skip-existing",
            transcript_text="mevcut manuel metin",
            audio_uri="diary_audio/patient/should_not_transcribe.wav",
        )
        fake_backend = _FakeBackend(self._result(text="bu metin yazılmamalı"))

        with patch("clinicui.services.stt.get_stt_backend", return_value=fake_backend):
            result = run_analysis_pipeline_now(entry.id)

        entry.refresh_from_db()
        self.assertEqual(fake_backend.paths, [])
        self.assertEqual(entry.transcript_text, "mevcut manuel metin")
        self.assertEqual(result["stt_status"], "skipped")
        self.assertEqual(result["stt_provider"], "")


@override_settings(MEDIA_ROOT=_TMP_MEDIA)
class VerifySttCommandTests(TestCase):
    def _audio_path(self) -> str:
        path = tempfile.NamedTemporaryFile(prefix="verify-stt-", suffix=".wav", delete=False)
        with path:
            path.write(b"RIFF\x00\x00\x00\x00WAVEfmt ")
        return path.name

    def _result(self, *, text: str, provider: str) -> STTResult:
        return STTResult(
            text=text,
            language="tr",
            duration_s=1.0,
            latency_ms=42,
            provider=provider,
            model_id="medium",
        )

    def test_verify_stt_command_passes_for_real_transcript(self):
        audio_path = self._audio_path()
        with patch(
            "backend_data.management.commands.verify_stt.get_stt_backend",
            return_value=_FakeBackend(self._result(text="merhaba dünya", provider="faster-whisper")),
        ):
            call_command(
                "verify_stt",
                audio_path,
                "--expect-real",
                "--expect-transcript",
                stdout=StringIO(),
            )

    def test_verify_stt_command_fails_when_mock_is_used(self):
        audio_path = self._audio_path()
        with patch(
            "backend_data.management.commands.verify_stt.get_stt_backend",
            return_value=_FakeBackend(self._result(text="", provider="mock")),
        ):
            with self.assertRaises(CommandError):
                call_command("verify_stt", audio_path, "--expect-real", stdout=StringIO())
