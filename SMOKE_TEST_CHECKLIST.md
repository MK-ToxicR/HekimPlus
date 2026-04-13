# Smoke Test Checklist

## Setup

1. `python3 manage.py migrate`
2. `python3 manage.py seed_demo_data`
3. `python3 manage.py runserver`

## Database / Seed

1. `python3 manage.py seed_demo_data` komutunu iki kez çalıştır.
2. İkinci çalıştırmada duplicate kayıt oluşmadığını doğrula.
3. Log içinde bozuk satır varsa warning olarak yazıldığını doğrula.

## Auth Flow

1. `/login/?role=doctor` ile `mehmet.dikmen / 1234` giriş akışını tamamla.
2. Telefon son 2 hane ve SMS adımları mevcut template ve session key’leriyle çalışıyor mu kontrol et.
3. `/login/?role=patient` ile `demo.danisan / 1234` girişini tamamla.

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
