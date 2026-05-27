# Smoke Test Checklist

## Setup

1. `.env.example` dosyasını `.env` olarak kopyala ve **DJANGO_DEBUG=True** ayarla.
   - Aksi halde DJANGO_SECRET_KEY zorunluluğu nedeniyle uygulama başlamaz (P0.4 davranışı).
2. `pip install -r requirements.txt`
   - **argon2-cffi** paketinin kurulduğunu doğrula (P0.1 — Argon2 hasher gerekli).
3. `python3 manage.py migrate`
   - Migration 0005-0007 sonunda `Doctor.password` ve `Patient.password` kolonlarının kaldırıldığını doğrula.
4. `python3 manage.py seed_demo_data`
   - Seed sonunda `User` tablosu doldurulmuş ve parolaların Argon2 ile hash'lendiğini doğrula (`select password from backend_data_user limit 1;` → `argon2$argon2id$...` ile başlamalı).
5. `python3 manage.py runserver`

## Environment / Security

1. `.env` içinde `DJANGO_DEBUG=False` ve `DJANGO_SECRET_KEY=` (boş) bırakıp uygulamayı başlatmayı dene.
   - Beklenen: **RuntimeError: DJANGO_SECRET_KEY environment variable is required** (P0.4).
2. `.env` içinde sadece `DJANGO_DEBUG=True` ile aç → çalışmalı.

## Database / Seed

1. `python3 manage.py seed_demo_data` komutunu iki kez çalıştır.
2. İkinci çalıştırmada duplicate kayıt oluşmadığını doğrula.
3. Log içinde bozuk satır varsa warning olarak yazıldığını doğrula.

## Auth Flow

1. `/login/?role=doctor` ile `mehmet.dikmen / 1234` giriş akışını tamamla. (Argon2 ile karşılaştırma yapılacak — seed sırasında hash'lendi.)
2. Telefon son 2 hane ve SMS adımları mevcut template ve session key’leriyle çalışıyor mu kontrol et.
3. `/login/?role=patient` ile `demo.danisan / 1234` girişini tamamla.
4. Yanlış parola ile login dener → "Kullanıcı adı veya şifre hatalı." görmelisin (P0.1).
5. `/login/?role=doctor` ile `demo.danisan / 1234` (yanlış role) dener → "Kullanıcı adı veya şifre hatalı." (authenticate_user role check'i).

## KVKK Consent Audit

1. Başarılı login sonrası DB kontrolü:
   `select count(*) from backend_data_consentrecord where user_key='mehmet.dikmen' and source='login';`
   → 1+ satır olmalı (P0.7).
2. Her login için 2 satır oluştuğunu doğrula (KVKK + OPEN_CONSENT).
3. `ip_address` ve `user_agent` doldurulmuş olmalı.
4. Yeni kayıt oluştur (`/register/`) → consent satırı `source='register'` ile oluşmalı.

## CSRF Enforcement (P0.3)

1. `curl -X POST http://localhost:8000/api/daily-record/` (CSRF token'sız) → **403 Forbidden** dönmeli.
2. Aynı çağrıyı geçerli session + X-CSRFToken header ile dener → 200/JSON dönmeli.

## JWT API (P0.7)

1. `POST /api/v1/auth/token/` username/password ile `access`, `refresh`, `user.role` döndürmeli.
2. `Authorization: Bearer <access>` ile `GET /api/v1/me/` → `user` + role'a göre `profile` dönmeli.
3. Doktor token ile `GET /api/v1/doctor/patients/` → yalnız kendi onaylı danışanları dönmeli.
4. Danışan token ile `GET /api/v1/patient/history/` → analiz alanı olmadan kendi kayıt geçmişi dönmeli.
5. Doktor token ile `GET /api/v1/patient/history/?patient_key=<kendi_danışanı>` → analiz alanıyla kayıt geçmişi dönmeli.

## RBAC Automated Tests (P0.8)

1. `DJANGO_DEBUG=True python3 manage.py test backend_data.tests` komutu başarılı olmalı.
2. Testler şu kuralları kapsar: danışan analiz göremez, doktor yalnız kendi danışanını görür, hasta token'ı doktor listesine erişemez, audio endpoint yetkisiz erişimde 404 döner.

## Doctor Flow

1. `/doctor/patients/` sayfasının açıldığını doğrula.
2. `GET /api/backend/doctor/patients/` çağrısında response shape’in `{"ok": true, "items": [...]}` olarak kaldığını doğrula.
3. `items[*]` içinde `id`, `username`, `full_name`, `approved`, `phone`, `latest_record`, `latest_analysis` anahtarlarını doğrula.
4. Bildirim dropdown’ında doktor bildirimlerinin dolduğunu doğrula.

## Patient Flow

1. `/patient/record/` sayfasında günlük kayıt gönder.
2. `POST /api/daily-record/` response shape’inin `{"ok": true, "risk": "...", "badge": "...", "has_record_today": true}` olarak kaldığını doğrula.
   - **`risk_level`, `risk_score`, `emotion_label` ANAHTARLARININ ARTIK DÖNMEDİĞİNİ doğrula** (P0.2 — FR-6).
3. Yeni kayıt sonrası doktor tarafında hasta kartı ve risk bilgisi güncelleniyor mu kontrol et.
4. `GET /api/backend/patient/history/` (patient session ile) → response `items[*]` içinde **`risk_level`, `risk_score`, `emotion_label`, `ai_sentiment_*` anahtarları OLMAMALI** (P0.2 — FR-6).
5. Aynı endpoint doktor session ile → analiz alanları dolu olmalı.
6. Sesli kayıt gönderildiyse history item içinde `audio_url` `/api/backend/diary/<id>/audio/` formatında dönmeli.
7. `audio_url` doktor veya ilgili danışan session'ı olmadan açıldığında 404 dönmeli.

## AI Chat Flow

1. `/patient/chat/` ekranından mesaj gönder.
2. `POST /api/mental-health/chat/` response shape’inin değişmediğini doğrula.
3. `POST /api/backend/ai-chat/log/` endpoint’inin `{"ok": true, "item": {...}}` döndürdüğünü doğrula.

## DiaryEntry State Machine (P0.6)

1. Yeni günlük kayıt sonrası DB:
   `select status from backend_data_diaryentry order by created_at desc limit 1;` → `COMPLETED` olmalı (text-only flow).
2. Manuel olarak geçersiz status set etmeyi dene (örn. `UPDATE backend_data_diaryentry SET status='XYZ' WHERE id=...;`)
   → CheckConstraint hatası vermeli.

## Doctor Flow

1. `/doctor/patients/` sayfasının açıldığını doğrula.
2. `GET /api/backend/doctor/patients/` çağrısında response shape’in `{"ok": true, "items": [...]}` olarak kaldığını doğrula.
3. `items[*]` içinde `id`, `username`, `full_name`, `approved`, `phone`, `latest_record`, `latest_analysis` anahtarlarını doğrula.
4. Bildirim dropdown’ında doktor bildirimlerinin dolduğunu doğrula.

## Patient Flow

1. `/patient/record/` sayfasında günlük kayıt gönder.
2. `POST /api/daily-record/` response shape’inin `{"ok": true, "risk": "...", "badge": "..."}` olarak kaldığını doğrula.
3. Yeni kayıt sonrası doktor tarafında hasta kartı ve risk bilgisi güncelleniyor mu kontrol et.
4. `GET /api/backend/patient/history/` response shape’inin `{"ok": true, "patient_name": "...", "items": [...]}` olarak kaldığını doğrula.

## AI Chat Flow

1. `/patient/chat/` ekranından mesaj gönder.
2. `POST /api/mental-health/chat/` response shape’inin değişmediğini doğrula.
3. `POST /api/backend/ai-chat/log/` endpoint’inin `{"ok": true, "item": {...}}` döndürdüğünü doğrula.

## Approval Flow

1. Doktor hesabı ile `/doctor/approve/?u=ayse.pending` akışını tetikle.
2. `ayse.pending` hesabının sonrasında patient login akışından geçebildiğini doğrula.

## Non-Contract Checks

1. URL path’lerinin değişmediğini doğrula.
2. Template isimlerinin değişmediğini doğrula.
3. Session key adlarının (`auth_ok`, `role`, `user_name`, `user_key`, `doctor_name`) aynı kaldığını doğrula.
4. Uygulama PostgreSQL env ayarlarıyla ayağa kalkarken, env yoksa local fallback ile de açılabildiğini doğrula.
