from __future__ import annotations

import shutil
import tempfile
import time

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.test import Client, TestCase, override_settings
from rest_framework.test import APIClient

from backend_data.models import AnalysisResult, DiaryEntry, Doctor, Patient, User
from backend_data.utils import stable_id


TEST_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']


@override_settings(PASSWORD_HASHERS=TEST_HASHERS)
class RBACAPITests(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._media_dir = tempfile.mkdtemp(prefix='hekimplus-test-media-')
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
            username='doctor_a',
            password=self.password,
            role=User.ROLE_DOCTOR,
        )
        self.other_doctor_user = User.objects.create_user(
            username='doctor_b',
            password=self.password,
            role=User.ROLE_DOCTOR,
        )
        self.patient_user = User.objects.create_user(
            username='patient_a',
            password=self.password,
            role=User.ROLE_PATIENT,
        )
        self.other_patient_user = User.objects.create_user(
            username='patient_b',
            password=self.password,
            role=User.ROLE_PATIENT,
        )

        self.doctor = Doctor.objects.create(
            id=stable_id('doctor', self.doctor_user.username),
            user=self.doctor_user,
            username=self.doctor_user.username,
            full_name='Doctor A',
        )
        self.other_doctor = Doctor.objects.create(
            id=stable_id('doctor', self.other_doctor_user.username),
            user=self.other_doctor_user,
            username=self.other_doctor_user.username,
            full_name='Doctor B',
        )
        self.patient = Patient.objects.create(
            id=stable_id('patient', self.patient_user.username),
            user=self.patient_user,
            doctor=self.doctor,
            username=self.patient_user.username,
            full_name='Patient A',
            approved=True,
        )
        self.other_patient = Patient.objects.create(
            id=stable_id('patient', self.other_patient_user.username),
            user=self.other_patient_user,
            doctor=self.other_doctor,
            username=self.other_patient_user.username,
            full_name='Patient B',
            approved=True,
        )

        audio_path = default_storage.save(
            'diary_audio/patient_a/test.webm',
            ContentFile(b'fake-audio-bytes'),
        )
        self.diary = DiaryEntry.objects.create(
            id=stable_id('diary', 'patient-a-entry'),
            patient=self.patient,
            doctor=self.doctor,
            patient_key=self.patient.username,
            patient_name=self.patient.full_name,
            doctor_name=self.doctor.full_name,
            transcript_text='Bugün kaygılıydım ama güvendeyim.',
            audio_uri=audio_path,
            status=DiaryEntry.STATUS_COMPLETED,
            event_timestamp=int(time.time()),
            stress=5,
            mood='gergin',
            sleep='Orta',
        )
        AnalysisResult.objects.create(
            id=stable_id('analysis', self.diary.id),
            diary_entry=self.diary,
            analysis_kind='risk_v1',
            emotion_label='neutral',
            intensity=AnalysisResult.INTENSITY_MEDIUM,
            risk_level=AnalysisResult.RISK_MEDIUM,
            risk_score=45,
            key_phrases_payload={'matched_medium_keywords': ['kaygı']},
        )

    def _jwt_client(self, username: str) -> APIClient:
        client = APIClient()
        response = client.post(
            '/api/v1/auth/token/',
            {'username': username, 'password': self.password},
            format='json',
        )
        self.assertEqual(response.status_code, 200, response.content)
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.json()['access']}")
        return client

    def _session_client(self, *, role: str, username: str, full_name: str) -> Client:
        client = Client()
        session = client.session
        session['auth_ok'] = True
        session['role'] = role
        session['user_key'] = username
        session['user_name'] = full_name
        session.save()
        return client

    def test_patient_jwt_history_hides_analysis(self):
        client = self._jwt_client(self.patient_user.username)
        response = client.get('/api/v1/patient/history/')

        self.assertEqual(response.status_code, 200, response.content)
        item = response.json()['items'][0]
        self.assertNotIn('analysis', item)
        self.assertNotIn('risk_score', item)
        self.assertEqual(item['audio_url'], f'/api/backend/diary/{self.diary.id}/audio/')

    def test_doctor_jwt_sees_only_own_patient_and_analysis(self):
        client = self._jwt_client(self.doctor_user.username)

        patients_response = client.get('/api/v1/doctor/patients/')
        self.assertEqual(patients_response.status_code, 200, patients_response.content)
        usernames = {row['username'] for row in patients_response.json()['items']}
        self.assertEqual(usernames, {self.patient.username})

        history_response = client.get(f'/api/v1/patient/history/?patient_key={self.patient.username}')
        self.assertEqual(history_response.status_code, 200, history_response.content)
        self.assertEqual(history_response.json()['items'][0]['analysis']['risk_level'], AnalysisResult.RISK_MEDIUM)

        other_response = client.get(f'/api/v1/patient/history/?patient_key={self.other_patient.username}')
        self.assertEqual(other_response.status_code, 404)

    def test_patient_token_cannot_use_doctor_patient_list(self):
        client = self._jwt_client(self.patient_user.username)
        response = client.get('/api/v1/doctor/patients/')

        self.assertEqual(response.status_code, 403)

    def test_legacy_patient_history_hides_analysis(self):
        client = self._session_client(
            role='patient',
            username=self.patient.username,
            full_name=self.patient.full_name,
        )
        response = client.get('/api/backend/patient/history/')

        self.assertEqual(response.status_code, 200, response.content)
        item = response.json()['items'][0]
        self.assertNotIn('risk_level', item)
        self.assertNotIn('risk_score', item)
        self.assertNotIn('emotion_label', item)
        self.assertNotIn('ai_sentiment_label', item)

    def test_session_audio_access_is_scoped_to_owner_or_doctor(self):
        url = f'/api/backend/diary/{self.diary.id}/audio/'

        self.assertEqual(Client().get(url).status_code, 404)

        doctor_client = self._session_client(
            role='doctor',
            username=self.doctor.username,
            full_name=self.doctor.full_name,
        )
        doctor_response = doctor_client.get(url)
        self.assertEqual(doctor_response.status_code, 200)
        self.assertEqual(b''.join(doctor_response.streaming_content), b'fake-audio-bytes')

        other_doctor_client = self._session_client(
            role='doctor',
            username=self.other_doctor.username,
            full_name=self.other_doctor.full_name,
        )
        self.assertEqual(other_doctor_client.get(url).status_code, 404)

        patient_client = self._session_client(
            role='patient',
            username=self.patient.username,
            full_name=self.patient.full_name,
        )
        patient_response = patient_client.get(url)
        self.assertEqual(patient_response.status_code, 200)

    # P0-3: audio endpoint artık JWT istemcileri için de yetki kontrolü yapar.
    # Bir doktor kendi danışanının audio'sunu Bearer token ile çekebilir;
    # farklı doktora ait audio için 404 döner (kaynak varlığı sızdırılmaz).
    def test_doctor_jwt_can_access_own_patient_audio(self):
        client = self._jwt_client(self.doctor_user.username)
        url = f'/api/backend/diary/{self.diary.id}/audio/'
        response = client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(b''.join(response.streaming_content), b'fake-audio-bytes')

    def test_other_doctor_jwt_cannot_access_audio(self):
        client = self._jwt_client(self.other_doctor_user.username)
        url = f'/api/backend/diary/{self.diary.id}/audio/'
        response = client.get(url)
        self.assertEqual(response.status_code, 404)

    def test_patient_jwt_can_access_own_audio(self):
        client = self._jwt_client(self.patient_user.username)
        url = f'/api/backend/diary/{self.diary.id}/audio/'
        response = client.get(url)
        self.assertEqual(response.status_code, 200)

    def test_other_patient_jwt_cannot_access_audio(self):
        client = self._jwt_client(self.other_patient_user.username)
        url = f'/api/backend/diary/{self.diary.id}/audio/'
        response = client.get(url)
        self.assertEqual(response.status_code, 404)

    # P0 — Audio access FK-only (drop *_name fallbacks).
    #
    # Patient.full_name UNIQUE değil; yalnız (doctor, full_name) çifti unique.
    # Önceki kod `diary.patient_name == session_name` fallback'iyle aynı isimli
    # iki danışan arasında çapraz erişime izin veriyordu. Bu test o regresyonu
    # kapatır: Doctor B'nin danışanı Doctor A'nın danışanı ile aynı tam adı
    # taşısa bile, oturum/JWT kimliği FK üzerinden ayrıştırıldığı için audio
    # erişimi reddedilir.
    def test_session_audio_blocks_same_name_patient_across_doctors(self):
        # other_patient (Doctor B'nin danışanı) full_name'ini self.patient ile aynı yap.
        self.other_patient.full_name = self.patient.full_name
        self.other_patient.save(update_fields=['full_name'])

        url = f'/api/backend/diary/{self.diary.id}/audio/'

        # other_patient legacy session: full_name eşleşir, FK eşleşmez → 404.
        attacker_session = self._session_client(
            role='patient',
            username=self.other_patient.username,
            full_name=self.other_patient.full_name,
        )
        self.assertEqual(attacker_session.get(url).status_code, 404)

        # JWT yolu da aynı şekilde reddetmeli.
        attacker_jwt = self._jwt_client(self.other_patient_user.username)
        self.assertEqual(attacker_jwt.get(url).status_code, 404)

        # Sanity: gerçek sahip hâlâ erişebiliyor.
        owner_session = self._session_client(
            role='patient',
            username=self.patient.username,
            full_name=self.patient.full_name,
        )
        self.assertEqual(owner_session.get(url).status_code, 200)

    # P0#7 — Doctor/Patient lookup fallback only matches orphan profiles.
    # Önceki sürümde, başka bir User'a bağlı bir Doctor profili — username'i
    # de istek sahibi User ile aynı olursa — yanlış kişiye dönebiliyordu.
    # Yeni kural: fallback yalnız `user__isnull=True` orphan profilleri yakalar.
    def test_doctor_lookup_does_not_steal_other_users_linked_profile(self):
        from backend_data.api_views import _doctor_for_user

        # alice User'ı; hiç Doctor profili yok.
        alice = User.objects.create_user(
            username='alice_doctor',
            password=self.password,
            role=User.ROLE_DOCTOR,
        )
        # Mevcut self.doctor (Doctor A) zaten self.doctor_user'a bağlı; onu
        # alice ile aynı username'e (alice_doctor) yeniden adlandırıp
        # username collision'ı kuralım. self.doctor.user farklı User'a bağlı
        # — fallback yanlış sahibine dönmemeli.
        self.doctor.username = 'alice_doctor'
        self.doctor.save(update_fields=['username'])

        # Alice'in profili yok; fallback `user__isnull=True` aramadığı için
        # self.doctor (bob'a bağlı) ona dönmemeli.
        self.assertIsNone(
            _doctor_for_user(alice),
            'Fallback başka User\'a bağlı Doctor profilini yakalamamalı',
        )

        # Sanity: self.doctor hâlâ kendi sahibine doğru dönüyor (FK üzerinden).
        self.assertEqual(_doctor_for_user(self.doctor_user), self.doctor)

    def test_doctor_lookup_still_resolves_orphan_profile_by_username(self):
        from backend_data.api_views import _doctor_for_user

        orphan_user = User.objects.create_user(
            username='orphan_doc',
            password=self.password,
            role=User.ROLE_DOCTOR,
        )
        # Orphan Doctor (henüz hiçbir User'a bağlı değil).
        orphan_doctor = Doctor.objects.create(
            id=stable_id('doctor', 'orphan_doc'),
            user=None,
            username='orphan_doc',
            full_name='Dr Orphan',
        )
        # Fallback orphan'ı bulmalı.
        self.assertEqual(_doctor_for_user(orphan_user), orphan_doctor)

    # P0#6 — Schedule PUT atomic + select_for_update.
    # True race testing thread-pool gerektirir; burada en azından happy path'in
    # atomic blok içinde de çalıştığını doğruluyoruz (create → update aynı
    # transaction semantiğiyle hatasız akar).
    def test_doctor_schedule_put_create_then_update_is_idempotent(self):
        client = self._jwt_client(self.doctor_user.username)
        url = f'/api/v1/doctor/patients/{self.patient.username}/schedule/'

        create_resp = client.put(
            url,
            {'frequency_kind': 'DAILY', 'frequency_value': 1, 'reminder_hour': '09:00', 'active': True},
            format='json',
        )
        self.assertEqual(create_resp.status_code, 201, create_resp.content)
        self.assertTrue(create_resp.json()['created'])

        update_resp = client.put(
            url,
            {'frequency_kind': 'EVERY_N_DAYS', 'frequency_value': 3, 'reminder_hour': '10:30', 'active': True},
            format='json',
        )
        self.assertEqual(update_resp.status_code, 200, update_resp.content)
        self.assertFalse(update_resp.json()['created'])
        self.assertEqual(update_resp.json()['schedule']['frequency_value'], 3)

        # Other doctor cannot touch — should be 404 (own-resource secrecy).
        other_client = self._jwt_client(self.other_doctor_user.username)
        other_resp = other_client.put(
            url,
            {'frequency_kind': 'DAILY', 'frequency_value': 1, 'reminder_hour': '09:00', 'active': True},
            format='json',
        )
        self.assertEqual(other_resp.status_code, 404)

    # P0 — CSRF posture: session-auth JSON POST endpoint'leri token olmadan reddedilir.
    #
    # Audit özeti (docs/security_posture.md):
    #   - MIDDLEWARE'de CsrfViewMiddleware aktif
    #   - Proje genelinde @csrf_exempt sıfır
    #   - Frontend X-CSRFToken header'ı gönderir (cookie/template'den okunur)
    #
    # Bu test middleware'in gerçekten POST'ları reddettiğini (Client'i CSRF-aware
    # moda alarak) doğrular. Tek kanonik endpoint (/api/theme/) üzerinden kanıt
    # yeterli — middleware sınıf-bazlı, her endpoint için ayrı kontrol gerekmiyor.
    def test_csrf_middleware_rejects_session_post_without_token(self):
        csrf_client = Client(enforce_csrf_checks=True)
        # Önce session'a auth_ok ve role ekle (CSRF kontrolü auth'tan ÖNCE çalışır
        # ama view body session check yapıyor; auth+csrf birlikte test edilebilir).
        session = csrf_client.session
        session['auth_ok'] = True
        session['role'] = 'patient'
        session['user_key'] = self.patient.username
        session['user_name'] = self.patient.full_name
        session.save()

        response = csrf_client.post(
            '/api/theme/',
            data='{"theme": "calm"}',
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 403,
                         "CSRF middleware must reject POSTs without X-CSRFToken")

    # P0 — login_view session-scoped brute-force lockout.
    #
    # Önceki sürüm: function-based login_view DRF throttle scope'unun dışında
    # kalıyordu; sınırsız parola denemesi mümkündü. Şimdi LOGIN_MAX_FAILURES (5)
    # başarısız denemeden sonra LOGIN_LOCKOUT_SECONDS (60) saniye boyunca aynı
    # browser oturumu bloklanır. IP-bazlı koruma değil (cookie temizleme sıfırlar)
    # ama jüri/temel brute-force vektörünü kapatır.
    def test_login_lockout_after_max_failures(self):
        client = Client()
        wrong = {
            'role': 'doctor',
            'username': self.doctor_user.username,
            'password': 'wrong-password',
            'consent_ack': 'on',
            'kvkk_ack': 'on',
        }

        # İlk LOGIN_MAX_FAILURES (5) yanlış denemeyi yap. Her biri 200 + error.
        from clinicui.views import LOGIN_MAX_FAILURES, LOGIN_LOCKOUT_SECONDS
        for i in range(LOGIN_MAX_FAILURES):
            resp = client.post('/login/', wrong)
            self.assertEqual(resp.status_code, 200, f"attempt {i+1} should re-render")

        # Eşik aşıldı: doğru parola bile gelse kilit dolayı reddedilmeli.
        correct = dict(wrong, password=self.password)
        locked_resp = client.post('/login/', correct)
        self.assertEqual(locked_resp.status_code, 200)
        # Kilit mesajı kullanıcıya görünür ("çok fazla başarısız" + "saniye" her iki
        # kilit dalında da geçer — locked-at-top ve threshold-hit dallarında).
        body = locked_resp.content.decode('utf-8').lower()
        self.assertIn('çok fazla başarısız', body)
        self.assertIn('saniye', body)
        # Session'da gerçekten lock var.
        session = client.session
        self.assertGreater(int(session.get('login_locked_until') or 0), 0,
                           "login_locked_until must be set after max failures")

        # Kilidi manuel temizle (gerçek hayatta 60s bekleme); başarılı login sayacı sıfırlamalı.
        session['login_locked_until'] = 0
        session.save()
        success_resp = client.post('/login/', correct)
        # 302 → phone-check'e yönlendirme (login başarılı).
        self.assertEqual(success_resp.status_code, 302)
        session = client.session
        self.assertNotIn('login_failed_count', session,
                         "failed counter should be cleared after successful login")
        self.assertNotIn('login_locked_until', session,
                         "lockout should be cleared after successful login")
        # Sanity: sabitler beklenen değerler.
        self.assertEqual(LOGIN_MAX_FAILURES, 5)
        self.assertEqual(LOGIN_LOCKOUT_SECONDS, 60)

    # P0 — Kayıt akışı AUTH_PASSWORD_VALIDATORS'i zorlar.
    #
    # Önceki sürüm: AUTH_PASSWORD_VALIDATORS settings'te tanımlıydı ama
    # register_view validate_password() çağırmıyordu — "1234" gibi parolalarla
    # kayıt mümkündü. Bu test üç kötü parolayı reddedip bir güçlü parolayı
    # kabul ettiğini doğrular.
    def test_register_rejects_weak_passwords(self):
        # Demo doktor seçimi için bir doktor zaten setUp'ta var (self.doctor).
        weak_cases = [
            ('1234', 'numeric'),     # NumericPasswordValidator + MinLength
            ('abc', 'too short'),    # MinimumLengthValidator (default 8)
            ('password', 'common'),  # CommonPasswordValidator
        ]
        client = Client()
        for pwd, label in weak_cases:
            with self.subTest(password=pwd, label=label):
                response = client.post('/register/', {
                    'role': 'patient',
                    'username': f'weakpw_{label.replace(" ", "_")}',
                    'full_name': 'Test User',
                    'password': pwd,
                    'phone': '+905321112742',
                    'doctor_name': self.doctor.full_name,
                    'consent_ack': 'on',
                    'kvkk_ack': 'on',
                })
                # Form yeniden render edilir (200), kullanıcı oluşturulmaz.
                self.assertEqual(response.status_code, 200, f"weak password {pwd!r} should re-render form")
                self.assertFalse(
                    User.objects.filter(username=f'weakpw_{label.replace(" ", "_")}').exists(),
                    f"weak password {pwd!r} ({label}) should NOT create a user",
                )

        # Sanity: güçlü parola kabul edilir, register başarılı.
        strong_response = client.post('/register/', {
            'role': 'patient',
            'username': 'strongpw_user',
            'full_name': 'Strong User',
            'password': 'Str0ngP@ssw0rd!',
            'phone': '+905321112742',
            'doctor_name': self.doctor.full_name,
            'consent_ack': 'on',
            'kvkk_ack': 'on',
        })
        # Başarılı register login sayfasına redirect eder.
        self.assertIn(strong_response.status_code, (302, 200))
        self.assertTrue(
            User.objects.filter(username='strongpw_user').exists(),
            "strong password should create a user",
        )

    # P0 — doctor_approve_patient artık yalnız POST kabul eder.
    #
    # Önceki sürüm GET kabul ediyordu, bu da klasik CSRF/clickjack vektörü:
    # `<img src="/doctor/approve/?u=eve">` ile doktor bilgisi olmadan onay
    # üretiliyordu. POST-only + CsrfViewMiddleware kombinasyonu vektörü kapatır.
    # Bu test üç şeyi kanıtlar:
    #   1) GET → 405 Method Not Allowed
    #   2) POST + doctor session + CSRF → 302 redirect ve approved=True
    #   3) Duplicate URL /doctor/approvals/approve/ kaldırıldı (404)
    def test_doctor_approve_rejects_get_requires_post(self):
        from backend_data.utils import stable_id as _sid
        # Onaylanmamış bir patient yarat (varolanları setUp approved=True olarak kuruyor).
        pending_user = User.objects.create_user(
            username='patient_pending',
            password=self.password,
            role=User.ROLE_PATIENT,
        )
        pending_patient = Patient.objects.create(
            id=_sid('patient', pending_user.username),
            user=pending_user,
            doctor=self.doctor,
            username=pending_user.username,
            full_name='Patient Pending',
            approved=False,
        )

        doctor_client = self._session_client(
            role='doctor',
            username=self.doctor.username,
            full_name=self.doctor.full_name,
        )

        # 1) GET reddedilir.
        get_response = doctor_client.get(f'/doctor/approve/?u={pending_patient.username}')
        self.assertEqual(get_response.status_code, 405)
        pending_patient.refresh_from_db()
        self.assertFalse(pending_patient.approved, "GET request should NOT approve")

        # 2) POST onaylar (Django test Client CSRF enforcement default off; middleware'in
        #    POST'larda token kontrolü ayrı bir CSRF testinde doğrulanır.)
        post_response = doctor_client.post('/doctor/approve/', {'u': pending_patient.username})
        self.assertEqual(post_response.status_code, 302)
        pending_patient.refresh_from_db()
        self.assertTrue(pending_patient.approved, "POST should approve the patient")

        # 3) Duplicate path kaldırıldı.
        legacy_response = doctor_client.post(
            '/doctor/approvals/approve/',
            {'u': pending_patient.username},
        )
        self.assertEqual(legacy_response.status_code, 404)

    # P0 — set_theme: POST-only + username-only (drop full_name fallback).
    #
    # Önceki sürüm:
    #   1) Hiçbir method restriction yoktu (GET/PUT/DELETE hepsi açıktı).
    #   2) username yoksa full_name ile Patient/Doctor güncelliyordu —
    #      Patient.full_name UNIQUE değil; aynı isimli iki danışan birbirinin
    #      tema seçimini ezebiliyordu (audio access bug'ının aynısı).
    #
    # Test üç şeyi doğrular:
    #   1) GET → 405
    #   2) POST + username → kendi tema'sı güncellenir, başkasının tema'sı dokunulmaz
    #   3) full_name eşleşse bile (username session'da yoksa) tema yazılmaz
    def test_set_theme_rejects_get_and_requires_username(self):
        from backend_data.utils import stable_id as _sid
        # Aynı full_name'li bir patient daha (farklı doctor altında).
        twin_user = User.objects.create_user(
            username='patient_twin',
            password=self.password,
            role=User.ROLE_PATIENT,
        )
        twin_patient = Patient.objects.create(
            id=_sid('patient', twin_user.username),
            user=twin_user,
            doctor=self.other_doctor,
            username=twin_user.username,
            full_name=self.patient.full_name,  # SAME name as self.patient
            approved=True,
            theme_preference='main',
        )
        self.patient.theme_preference = 'main'
        self.patient.save(update_fields=['theme_preference'])

        patient_client = self._session_client(
            role='patient',
            username=self.patient.username,
            full_name=self.patient.full_name,
        )

        # 1) GET reddedilir.
        get_response = patient_client.get('/api/theme/')
        self.assertEqual(get_response.status_code, 405)

        # 2) POST kendi tema'sını günceller.
        post_response = patient_client.post(
            '/api/theme/',
            data='{"theme": "calm"}',
            content_type='application/json',
        )
        self.assertEqual(post_response.status_code, 200)
        self.patient.refresh_from_db()
        twin_patient.refresh_from_db()
        self.assertEqual(self.patient.theme_preference, 'calm')
        # Twin'in tema'sı dokunulmamış olmalı (önceki bug: aynı full_name'li
        # iki patient varsa yanlış satıra yazıyordu).
        self.assertEqual(twin_patient.theme_preference, 'main',
                         "twin patient with same full_name should NOT be affected")

        # 3) username olmayan bir session full_name fallback ile yazamamalı.
        no_key_client = Client()
        session = no_key_client.session
        session['auth_ok'] = True
        session['role'] = 'patient'
        session['user_key'] = ''  # username YOK
        session['user_name'] = self.patient.full_name
        session.save()

        no_key_response = no_key_client.post(
            '/api/theme/',
            data='{"theme": "sunset"}',
            content_type='application/json',
        )
        # 200 döner (theme valid + session'a yazıldı) ama DB UPDATE yapılmamalı.
        self.assertEqual(no_key_response.status_code, 200)
        self.patient.refresh_from_db()
        self.assertEqual(self.patient.theme_preference, 'calm',
                         "without username, DB write must NOT happen via full_name fallback")

    # P0 — Audio storage path normalization rejects traversal attempts.
    # `_audio_storage_path` default_storage.open()'a vermeden önce path'i
    # sterilize eder. Aşağıdaki vektörler ('', backslash, '..', double-slash,
    # absolute, scheme'li URL) hepsi boş string ile reddedilmelidir.
    def test_audio_storage_path_rejects_traversal_vectors(self):
        from clinicui.views import _audio_storage_path

        bad_inputs = [
            '../../../etc/passwd',
            '/etc/passwd',
            'diary_audio/../../etc/passwd',
            'diary_audio/..\\..\\etc\\passwd',
            '\\..\\..\\etc\\passwd',
            'http://evil.example/payload',
            'https://evil.example/payload',
            '',
            '   ',
            '/',
            '//',
        ]
        for bad in bad_inputs:
            with self.subTest(input=bad):
                self.assertEqual(_audio_storage_path(bad), '', f"traversal not rejected: {bad!r}")

        # Sanity — beklenen geçerli path normalize olur ve aynen döner.
        self.assertEqual(
            _audio_storage_path('diary_audio/patient_a/test.webm'),
            'diary_audio/patient_a/test.webm',
        )
        # MEDIA_URL prefix'i stripped.
        self.assertEqual(
            _audio_storage_path('/media/diary_audio/patient_a/test.webm'),
            'diary_audio/patient_a/test.webm',
        )
