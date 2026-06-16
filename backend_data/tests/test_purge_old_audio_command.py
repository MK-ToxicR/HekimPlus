from __future__ import annotations

import io
import shutil
import tempfile
import time as _time
from datetime import timedelta
from unittest.mock import patch

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from backend_data.models import DiaryEntry, Doctor, Patient, User
from backend_data.utils import stable_id


TEST_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']


# KVKK audio retention — `purge_old_audio` management komutu. Eşikten eski
# DiaryEntry'lerin ham ses dosyasını siler + audio_uri'yi boşaltır; transcript
# korunur. MEDIA_ROOT temp dir'e alınır (gerçek dosya store edilir, izole +
# temizlenir — test_rbac_api.py deseni).
@override_settings(PASSWORD_HASHERS=TEST_HASHERS)
class PurgeOldAudioCommandTests(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._media_dir = tempfile.mkdtemp(prefix='hekimplus-purge-media-')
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
            username='doctor_purge',
            password=self.password,
            role=User.ROLE_DOCTOR,
        )
        self.patient_user = User.objects.create_user(
            username='patient_purge',
            password=self.password,
            role=User.ROLE_PATIENT,
        )
        self.doctor = Doctor.objects.create(
            id=stable_id('doctor', self.doctor_user.username),
            user=self.doctor_user,
            username=self.doctor_user.username,
            full_name='Dr Purge',
        )
        self.patient = Patient.objects.create(
            id=stable_id('patient', self.patient_user.username),
            user=self.patient_user,
            doctor=self.doctor,
            username=self.patient_user.username,
            full_name='Patient Purge',
            approved=True,
        )

    def _store_audio(self, name: str) -> str:
        return default_storage.save(f'diary_audio/{self.patient.username}/{name}',
                                    ContentFile(b'fake-audio-bytes'))

    def _make_entry(self, *, seed: str, audio_uri: str, days_old: int) -> DiaryEntry:
        return DiaryEntry.objects.create(
            id=stable_id('diary', seed),
            patient=self.patient,
            doctor=self.doctor,
            patient_key=self.patient.username,
            patient_name=self.patient.full_name,
            doctor_name=self.doctor.full_name,
            transcript_text='korunan transkript',
            audio_uri=audio_uri,
            status=DiaryEntry.STATUS_COMPLETED,
            event_timestamp=int(_time.time()),
            created_at=timezone.now() - timedelta(days=days_old),
        )

    def _run(self, **kwargs) -> str:
        out = io.StringIO()
        call_command('purge_old_audio', stdout=out, **kwargs)
        return out.getvalue()

    # --- eşikten eski + dosya var → silinir ------------------------------
    def test_old_entry_with_file_is_purged(self):
        path = self._store_audio('old.webm')
        entry = self._make_entry(seed='old', audio_uri=path, days_old=200)
        self.assertTrue(default_storage.exists(path))

        self._run()

        self.assertFalse(default_storage.exists(path), 'dosya silinmeli')
        entry.refresh_from_db()
        self.assertEqual(entry.audio_uri, '', 'audio_uri boşaltılmalı')

    # --- yeni kayıt → dokunulmaz -----------------------------------------
    def test_recent_entry_untouched(self):
        path = self._store_audio('recent.webm')
        entry = self._make_entry(seed='recent', audio_uri=path, days_old=0)

        self._run()

        self.assertTrue(default_storage.exists(path), 'yeni dosya silinmemeli')
        entry.refresh_from_db()
        self.assertEqual(entry.audio_uri, path, 'yeni kaydın audio_uri korunmalı')

    # --- --days 7 ile 10 günlük kayıt silinir ----------------------------
    def test_custom_days_threshold(self):
        path = self._store_audio('ten-day.webm')
        entry = self._make_entry(seed='ten-day', audio_uri=path, days_old=10)

        self._run(days=7)

        self.assertFalse(default_storage.exists(path))
        entry.refresh_from_db()
        self.assertEqual(entry.audio_uri, '')

    # --- --dry-run → hiçbir şey silmez -----------------------------------
    def test_dry_run_deletes_nothing(self):
        path = self._store_audio('dry.webm')
        entry = self._make_entry(seed='dry', audio_uri=path, days_old=200)

        summary = self._run(dry_run=True)

        self.assertTrue(default_storage.exists(path), 'dry-run dosyayı silmemeli')
        entry.refresh_from_db()
        self.assertEqual(entry.audio_uri, path, 'dry-run audio_uri değiştirmemeli')
        self.assertIn('dry_run=True', summary)

    # --- bozuk/http URI → audio_uri boşaltılır, hata yok -----------------
    def test_broken_http_uri_is_blanked(self):
        entry = self._make_entry(
            seed='broken',
            audio_uri='http://x/y.webm',
            days_old=200,
        )

        # İstisna fırlatmamalı.
        self._run()

        entry.refresh_from_db()
        self.assertEqual(entry.audio_uri, '', 'bozuk URI alanı boşaltılmalı')

    # --- bug #2 FIX: eksik dosya yalnız missing sayar --------------------
    # purge_old_audio.py:84-89 — `purged += 1` artık `if exists:` bloğunun
    # içinde; diskte OLMAYAN bir dosya yalnız missing'i artırır (missing=1,
    # purged=0). Alan yine boşaltılır — bozuk-URI dalıyla tutarlı.
    def test_missing_file_counts_missing_only(self):
        # Geçerli path ama dosya hiç store edilmedi → diskte yok.
        entry = self._make_entry(
            seed='ghost',
            audio_uri=f'diary_audio/{self.patient.username}/ghost.webm',
            days_old=200,
        )

        summary = self._run()

        # Tek sayım: yalnız missing artar, purged artmaz.
        self.assertIn('missing=1', summary)
        self.assertIn('purged=0', summary)
        entry.refresh_from_db()
        self.assertEqual(entry.audio_uri, '')

    # --- delete istisnası → errors artar, alan korunur -------------------
    def test_delete_exception_increments_errors(self):
        entry = self._make_entry(
            seed='boom',
            audio_uri=f'diary_audio/{self.patient.username}/boom.webm',
            days_old=200,
        )

        with patch(
            'backend_data.management.commands.purge_old_audio.default_storage'
        ) as mock_storage:
            mock_storage.exists.return_value = True
            mock_storage.delete.side_effect = OSError('boom')
            summary = self._run()

        self.assertIn('errors=1', summary)
        entry.refresh_from_db()
        # Silme başarısız → alan korunur (veri kaybı yok).
        self.assertNotEqual(entry.audio_uri, '')
