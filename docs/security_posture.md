# HekimPlus — Güvenlik Duruşu (Defense Notes)

Bu doküman jüri savunmasında "güvenlik nasıl ele alındı?" sorusuna yapısal bir cevap verir. Detaylı tehdit modeli için (yapım aşamasında) `docs/threat_model.md`'a bakılabilir.

## 1. Kimlik doğrulama ve parola

- **Parola hash'leme:** `PASSWORD_HASHERS[0]` Argon2 ([settings.py:128](../clinicui/settings.py)). Migration `0006_link_users_to_profiles` mevcut plaintext parolaları (origin/main'de `Doctor.password` ve `Patient.password` CharField olarak duruyordu) tek seferde hash'ledi; migration `0007_finalize_user_auth` plaintext kolonları kaldırdı.
- **Parola karmaşıklığı:** `AUTH_PASSWORD_VALIDATORS` zinciri kayıt akışında zorunlu — `register_view` `validate_password()` çağırıyor. Reddedilen kategoriler: <8 karakter, common-password listesi, sadece sayı, kullanıcı adıyla benzer (T0#4).
- **Login brute-force:** Session-scoped sayaç; 5 başarısız denemeden sonra 60 saniye kilit (T0#5). Cookie temizleme ile sıfırlanabildiği için IP-bazlı koruma değil; aday üretim hardening'i (Redis + rate-limit middleware) ayrı bir iş.
- **JWT brute-force:** `/api/v1/auth/token/` DRF throttle `jwt_token` scope'u altında: 10/min ([settings.py:373](../clinicui/settings.py)).
- **İki adımlı doğrulama:** SMS OTP (demo; mock provider). OTP hash'i `hmac.compare_digest` ile sabit-zamanlı karşılaştırılır (P0#5). DEBUG=False iken `sms_otp_debug` session'dan scrub edilir.

## 2. CSRF duruşu

**Audit özeti (2026-05-27):**

- `MIDDLEWARE` listesinde `django.middleware.csrf.CsrfViewMiddleware` aktif ([settings.py:108](../clinicui/settings.py)).
- Tüm proje genelinde `@csrf_exempt` kullanımı **sıfır** — `grep -n "csrf_exempt" clinicui/ backend_data/` yalnız 0 sonuç döner.
- DRF endpoint'leri için `CsrfViewMiddleware` JWT yolunda (kimlik Authorization header'dan geldiğinde) atlanır — bu DRF'in `SessionAuthentication` vs `JWTAuthentication` ayrımının tasarım gereğidir ve doğrudur.
- Session-auth fonksiyon-tabanlı POST endpoint'leri (`api_mental_health_chat`, `save_daily_record`, `set_theme`, `api_backend_log_ai_chat`, `api_notifications_mark_read`) middleware tarafından korunur. JSON body kabul ettikleri için frontend `X-CSRFToken` header'ı göndermek zorundadır; göndermezse middleware 403 üretir.
- Frontend'in token gönderdiği `static/js/`'de doğrulanır — örnek pattern:
  ```js
  fetch("/api/theme/", { method:"POST",
    headers: { "Content-Type":"application/json",
               "X-CSRFToken": csrfTokenFromCookieOrTemplate },
    body: JSON.stringify({...}) });
  ```

**Açıkça kapatılan bir geçmiş açık:** `doctor_approve_patient` view'ı GET'i de kabul ediyordu (`@require_http_methods(["GET", "POST"])`). GET istekleri CSRF middleware tarafından kontrol edilmez (tanım gereği "safe method"), bu yüzden bir doktorun kötü niyetli bir sayfayı ziyaret etmesi `<img src="/doctor/approve/?u=eve">` ile sessizce onay üretiyordu. T0#1 ile POST-only'a çevrildi ve duplicate URL `/doctor/approvals/approve/` kaldırıldı. State-change üreten her GET view'i potansiyel olarak aynı zafiyettir; sürdürmek için yeni endpoint eklerken kural: **state-change → POST-only**.

## 3. RBAC

- DRF endpoint'leri için `IsAuthenticated + IsDoctorUser` permission class'ları ([permissions.py](../backend_data/permissions.py)).
- Function-based view'lar `_require_role("doctor"|"patient")` decorator'ı ile aynı ayrımı yapar.
- Audio erişimi FK üzerinden zorunlu (T eski P0#2). `*_name` fallback'leri kaldırıldı — `Patient.full_name` UNIQUE değil, isim çakışmasıyla çapraz erişim mümkündü.
- `set_theme` ve audio access aynı bug sınıfı olduğu için aynı fix uygulandı (T0#3).

## 4. Audio dosyaları

- `_audio_storage_path` aşamalı normalizasyon yapar: backslash → forward slash, double-slash temizliği, `..` parça reddi, FileSystemStorage altında `MEDIA_ROOT` dışı resolve etmesi durumunda red (`relative_to` kontrolü).
- Upload validasyonu: boyut (`DAILY_AUDIO_MAX_BYTES`, default 20 MB), uzantı whitelist, `content_type` header whitelist. Header-based MIME kontrol içerik sniffing yapmaz (defense-in-depth gap; `python-magic` ile kapatılabilir).
- Retention: `AUDIO_RETENTION_DAYS=180` (KVKK gerekçesi için `docs/kvkk_policy.md` bk.). Daily beat task `purge_old_audio_task` 03:00'te eski dosyaları siler.

## 5. Audit log ve gözlemlenebilirlik

- `ConsentRecord` her başarılı login + register'da iki satır üretir (KVKK + AÇIK_RIZA). Revocation: `revoke_consent` management command uygulandı (madde 11/g CLI yolu); self-service API + hard-delete cascade hâlâ bekliyor.
- `django-auditlog` paketi requirements'ta — mutasyonların izlenmesi için (yapım aşamasında).
- Sentry SDK entegre; `before_send` hook'unda transcript + full_name PII scrub'lanır ([settings.py](../clinicui/settings.py)).

## 6. Bilinen residual riskler (savunma slaytında belirtilecek)

| Risk | Mitigasyon durumu | Plan |
| --- | --- | --- |
| Session-scoped brute-force cookie temizleme ile reset edilebilir | IP-bazlı koruma yok | Prod hardening: Redis + django-ratelimit |
| `_otp_hash` salting yok (SHA-256 unsalted, 6-haneli OTP) | session-store leak senaryosunda rainbow attack ile çözülebilir | HMAC(SECRET_KEY) ile salt; ayrı iş |
| MIME header trust; content sniffing yok | uzantı + content_type header doğrulanır | `python-magic` ile içerik sniffing |
| KVKK revocation flow | revocation command uygulandı (`revoke_consent`); self-service API + hard-delete cascade bekliyor | Sprint 3 — `POST /api/v1/me/consent/revoke/` + madde 7 silme zinciri |
| Dev `SECRET_KEY` literal git history'de | `.env` üzerinden override edilebilir; demo zararsız | Prod'a geçişte rotate |
| `select_for_update` SQLite'ta no-op | test'ler SQLite'ta çalışır | Defense öncesi Postgres run (manuel) |

## 7. Defense soru-cevap kısayolları

- **"Argon2 mi bcrypt mi?"** → Argon2id, OWASP 2024 önerisi. `PASSWORD_HASHERS[0]`'da.
- **"Plaintext parolalar neredeydi?"** → origin/main'de Doctor/Patient modellerinde CharField olarak vardı; migration 0006 tüm mevcut satırları `set_password()` ile re-hash'ledi; 0007 plaintext kolonları kaldırdı.
- **"Neden hem JWT hem session?"** → Browser UI session-based (UX + CSRF middleware), JWT API client'ler için (Bearer header). RBAC kararı her iki yolda da DB'den okunur (token claim'i sadece bilgisel).
- **"CSRF nasıl koruyorsun?"** → Django'nun CsrfViewMiddleware'i, sıfır `@csrf_exempt`, state-change → POST-only kuralı (doctor_approve GET açığı kapatıldı).
- **"Brute force?"** → JWT 10/min throttle, session 5/60s lockout.
- **"KVKK madde 11?"** → ConsentRecord yapısı hazır; revocation **command'i uygulandı** (`revoke_consent`); self-service API + data-export flow Sprint 3 (stub planlanmış).
