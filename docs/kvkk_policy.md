# HekimPlus — KVKK Veri Saklama ve İmha Politikası

## Amaç

Bu dokümanın amacı; HekimPlus uygulamasında işlenen kişisel verilerin saklama süreleri, imha mekanizmaları ve gerekçelerini, KVKK kapsamında jüri savunması ve geleceğe dönük denetim izi için yapılandırılmış şekilde belgelemektir.

Bu metin bir hukuki danışmanlık değil; akademik proje kapsamında alınan tasarım kararlarının dokümantasyonudur.

## Veri kategorileri ve saklama süreleri

| Veri kategorisi | Saklama süresi | Konfigürasyon kaynağı | İmha mekanizması |
| --- | --- | --- | --- |
| **Ses dosyaları** (diary audio) | **180 gün** | `AUDIO_RETENTION_DAYS` env (default 180) | `purge_old_audio_task` daily beat (03:00) |
| **Transcript metinleri** | Hesap silinene kadar | (politika gereği transcript korunur) | Hesap silme akışı (Sprint 3 stub) |
| **AnalysisResult kayıtları** | Hesap silinene kadar | (politika gereği analiz çıktıları korunur) | Hesap silme akışı (Sprint 3 stub) |
| **ConsentRecord (KVKK + Açık Rıza)** | Yasal denetim süresi boyunca (10 yıl önerisi, KVKK madde 16) | model `ConsentRecord.given_at` + `revoked_at` | Manuel arşivleme (henüz) |
| **Notification (in-app)** | 90 gün | (henüz beat task ile temizlenmiyor — Sprint 3 backlog) | TBD |
| **SMS OTP** | 180 saniye (geçerlilik süresi) + işlem sonu | session storage | Otomatik (session expiry / başarılı login) |
| **Login audit (`failed_login_count`, `login_locked_until`)** | Session ömrü | session storage | Otomatik (session expiry / başarılı login) |

## Ses dosyalarının 180 günlük saklama süresinin gerekçesi

`AUDIO_RETENTION_DAYS=180` değeri keyfi bir sayı değildir. Aşağıdaki üç eksende dengelenmiştir:

### 1. Yasal asgari süre

- **Sağlık Bakanlığı** ve **6698 sayılı KVKK** çerçevesinde özel nitelikli kişisel veriler (sağlık verisi dahil) için saklama süresi "işleme amacının gerektirdiği süre" ile sınırlandırılır. Açık bir yasal asgari yoktur; ancak Sağlık Bakanlığı Sağlık Hizmetleri Genel Müdürlüğü'nün "Kişisel Sağlık Verileri Hakkında Yönetmelik" çerçevesinde **klinik kayıtların yasal saklama yükümlülüğü 20 yıla kadar uzayabilir**.
- HekimPlus'ın saklama politikası bu yükümlülüğü **transcript ve analiz sonuçları üzerinden** karşılar — bunlar süresiz korunur (hesap silme akışına kadar). **Ham ses dosyası ise yalnızca STT (speech-to-text) işleminin geriye dönük doğrulanması ve modeller değiştiğinde re-transcribe edilebilmesi için 180 gün tutulur.**

### 2. Klinik fayda penceresi

- Klinik psikoloji literatüründe danışan-hekim takip seansları **3 ile 6 ay** aralığında "kısa-orta vadeli müdahale" olarak değerlendirilir. 180 gün (≈6 ay) bu pencerenin üst sınırını işaret eder.
- 6 aydan eski bir ham ses kaydının re-transcribe edilmesi senaryosu nadirdir; yeni model versiyonu çıkarsa ses yerine mevcut transcript ile yeniden analiz tetiklemek daha etkili (model tarafında ham ses tekrar işlenmez, sadece NLP/risk re-run yapılır).

### 3. Veri minimizasyonu ilkesi (KVKK madde 4/d)

- KVKK madde 4(d): *"İşleneceği amaçla bağlantılı, sınırlı ve ölçülü olma."*
- Ham ses dosyası en hassas veri kategorilerinden biridir (biometrik ses imzası, arka plan sesleri, kasıtsız üçüncü taraf kayıtları). Asgari iş gereği (180 gün) ile sınırlamak doğrudan veri minimizasyonu uygulamasıdır.

### Neden 90 gün değil de 180?

90 gün de savunulabilir bir değer olurdu (KVKK perspektifinden daha sıkı, daha az ses depolama maliyeti). 180 seçildi çünkü:
- Klinik takip pencereleri 6 aya kadar uzayabiliyor; danışanın eski bir kaydı re-değerlendirilmesi gerekirse 90 gün dar kalır.
- Sprint kapsamında demo verisinin kaybolmaması da pratik bir kaygı.

### Neden 365 gün değil de 180?

365 (1 yıl) de yaygın bir endüstri varsayılanı. Reddedildi çünkü:
- Yıllık takip pencereleri klinik psikolojide standart değil; istisnai durumlar transcript üzerinden zaten sağlanabilir.
- KVKK madde 4(d) "ölçülü olma" ilkesine ters — 6 ay sonra kayda ihtiyaç duyulma olasılığı %5 altı.

## Geri alma (revocation) ve silme akışı

**Mevcut durum:** `ConsentRecord.revoked_at` alanı modelde mevcut (`backend_data/models.py:425`) ancak bu alanı set eden bir kod yolu yok. KVKK madde 11/g danışanın açık rızayı **geri alma hakkını** garanti eder; bu akış şu an stub.

**Sprint 3 planı:** İki giriş noktası:
1. Management command: `python manage.py revoke_consent --username=X --kind=KVKK`
2. API endpoint: `POST /api/v1/me/consent/revoke/` — kullanıcı kendi rızasını UI üzerinden geri alabilir.

İki yol da `ConsentRecord.revoked_at = timezone.now()` set eder. Veri silme tetiği bu kayıtta zincirleme bir iş olarak henüz tanımlanmadı — KVKK madde 7'de "kişisel verilerin re'sen silinmesi" gerekliliği vardır; demo kapsamında bu adım stub olarak işaretlenmiştir.

## Veri taşınabilirliği (madde 11/h)

**Sprint 3 planı:** `GET /api/v1/me/data-export/` endpoint'i kullanıcının kendi profili + diary entries + analysis results + notifications + consent records'unu JSON olarak indirir.

## İmha mekanizması — `purge_old_audio_task`

```
File: backend_data/management/commands/purge_old_audio.py
Task: clinicui/tasks.py::purge_old_audio_task
Beat: clinicui/celery.py → daily @ 03:00 UTC
```

Görev:
1. `DiaryEntry.objects.filter(created_at__lt=now - AUDIO_RETENTION_DAYS days, audio_uri__gt='')` ile eski kayıtları bulur.
2. Her satırın `audio_uri`'sini `default_storage.delete()` ile siler (FileSystemStorage default; S3 backend takılırsa aynı API).
3. `DiaryEntry.audio_uri` alanını `''` yapar; satırın kendisi ve transcript/AnalysisResult dokunulmaz.
4. Sentry'e silinen kayıt sayısı metrik olarak gönderilir.

İdempotency: `audio_uri=''` kayıtlar atlanır; aynı task tekrar koşsa da çoğaltma/yan etki olmaz.

## Bilinen boşluklar

| Boşluk | Sprint |
| --- | --- |
| Consent revocation API/command | Sprint 3 |
| Data export endpoint | Sprint 3 |
| Notification 90-day cleanup beat | Sprint 3 backlog |
| Hesap silme akışı (transcript + analysis + audio'yu birlikte siler) | Stub (Sprint 3+) |
| ConsentRecord'un User'a FK ile bağlanması (denormalized `(user_role, user_key)` → user_id) | Sprint 3 backlog |

## İlgili dokümanlar

- [security_posture.md](./security_posture.md) — Genel güvenlik duruşu, RBAC, CSRF, brute-force.
- [risk_analyzer_contract.md](./risk_analyzer_contract.md) — AI ekibi sözleşmesi (analiz çıktıları nasıl üretilir).
- `templates/auth/login.html` ve `templates/auth/register.html` — kullanıcıya gösterilen aydınlatma metni ve açık rıza beyanları (UI tarafı).
