from __future__ import annotations

import tempfile
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings

from clinicui.services.stt import STTResult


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

    def transcribe(self, audio_storage_path: str) -> STTResult:  # noqa: D401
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
