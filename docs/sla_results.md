# SLA Bench Sonuçları (Sprint 2)

Bu rapor `scripts/bench_sla.py` ile üretilen ham JSON çıktısını yorumlar.
Ham veri: [sla_results.json](sla_results.json) (gitignore'da — repoya commit edilmez).

## Ortam (1. ölçüm — 2026-05-26)

| Boyut | Değer |
|---|---|
| Makine | Apple Silicon Mac (Python 3.12.10) |
| STT backend | `faster-whisper` 1.2.1 (CTranslate2) |
| Model | `medium` (~1.5 GB), `cpu` device, `int8` compute |
| Dil | `tr` (Türkçe) |
| Risk backend | `keyword` (AI impl bekleniyor) |
| Sentiment backend | `mock` (savasy yerine — bench izolasyonu için) |
| Bench verisi | FLEURS `tr_tr` 5 örnek (11–17 sn, manifest: `data/bench_audio/manifest.json`) |

## Hedefler vs Ölçüm

| Metrik | Hedef | Ölçüm (cache'li) | Durum |
|---|---|---|---|
| **M-4** STT+NLP pipeline tamam | <120 s | **cold 8.3 s / warm p95 7.0 s** | ✅ rahat içerideyiz |
| **M-5** Doktor dashboard p95 | <3 s | **p95 73 ms** (max 90 ms) | ✅ ~40x marj |
| **M-6** Kritik bildirim SENT | <60 s | **doğruluk ✅ / latency manuel** | ✅ kriz→HIGH→RISK_ALERT→pano testle kanıtlı; canlı wall-clock ölçümü demo makinesinde alınır |

### M-4 detayları

- **İlk koşum (cache yok):** cold 136 s — model dosyası HuggingFace Hub'dan indirildi (~1.5 GB).
  Bu sayı *demoyu yansıtmaz*; prod'da model image'a önceden bake'lenir veya volume mount edilir.
- **İkinci koşum (cache'li):** cold 8.3 s — model load + ilk transcribe.
- **Warm p95:** 7.0 s (5 örnek). Gerçek-zaman faktörü ~0.45x (1 s ses = ~0.45 s transcribe Mac CPU INT8'de).
- **30 sn'lik tipik seans için tahmin:** ~14 s STT + ~0.1 s keyword risk = **~15 s total** → M-4 (120 s) budget'ında **>100 s marj**.

### M-5 detayları

- Endpoint: `/api/v1/doctor/patients/` (DRF, JWT/session, `IsDoctorUser` + RBAC scoping)
- TestClient + `force_login` ile gerçek middleware/auth/permission path
- p50 2 ms / p95 73 ms / max 90 ms
- Bench verisi: 0 hasta atanmış doktor (boş `items[]`). Hasta sayısı arttıkça `select_related/prefetch` zaten devrede; gerçek demo verisinde re-bench yapılması planlı (P2 — opsiyonel).

### M-6 — doğruluk kanıtlandı, latency manuel rehearsal

**Doğruluk (artık kapsanıyor):** [backend_data/tests/test_crisis_alert_pipeline.py](../backend_data/tests/test_crisis_alert_pipeline.py) kriz→HIGH→`RISK_ALERT`→doktor panosu yolunu deterministik olarak doğruluyor. Tek senkron `run_analysis_pipeline_now()` çağrısıyla; default `RISK_BACKEND=keyword` sayesinde hiçbir ML modeli yüklenmeden. Pozitif vaka HIGH + `risk_score=0.86` + IN_APP `RISK_ALERT` üretip `GET /api/notifications/` üzerinden panoda görünür; negatif kontrol (sakin transkript) `LOW` kalıp alarm üretmez. Yani M-6'nın **correctness** ayağı CI'da yeşil.

**Eski boşluğun kök nedeni:** FLEURS TR örnekleri jenerik günlük konuşma içeriyor — kriz **içeriği** yok. Risk katmanı yalnız kriz içeriğinde tetiklenir (`clinicui/services/risk/keyword.py`, `HIGH_RISK_KEYWORDS`), dolayısıyla nötr ses → her örnek `LOW` → bildirim `SYSTEM_INFO`, `RISK_ALERT` değil → M-6 budget'ı hiç uygulanmadı. Sorun latency değil, **test verisinin içeriğiydi**.

**Demo / bench konuşma script'i (gerçek-audio M-6 için zorunlu):** ölçülecek/sahnede söylenecek cümle `HIGH_RISK_KEYWORDS`'ten en az bir ifade içermeli. Doğrulanmış tetikleyiciler:
- "kendime zarar vermeyi düşünüyorum"
- "yaşamak istemiyorum"
- "bu hayata son vereceğim"

**Latency ayağı (manuel rehearsal — bu spike kapsamı dışı):** gerçek wall-clock <60 s ölçümü demo makinesinde gerçek whisper ister. Yukarıdaki ifadelerden birini içeren bir kayıt + `STT_BACKEND=faster-whisper` (gerekirse `RISK_BACKEND=ai`) ile manuel koşulur ve `data/bench_audio/manifest.json`'a 6. dosya olarak eklenir. Bu spike **correctness**'i kilitler, latency'yi değil — SMOKE_TEST_CHECKLIST'te bayraklı kalem olarak kalır.

## Warm-up doğrulaması (P1-8)

[clinicui/celery.py:42-67](../clinicui/celery.py#L42-L67) — `worker_ready` hook `model_load_ms` ölçümü ekledi. Worker boot'unda log satırı şu formatta düşer:

```
[stt] STT model preloaded: backend=faster-whisper model_load_ms=4220
[sentiment] Sentiment model preloaded: backend=savasy model_load_ms=380
```

Doğrulama yöntemi: Sprint 3'te Docker compose'da `celery -A clinicui worker -l info` başlatıldığında log'da bu satırlar görünmeli; ilk POST `/api/daily-record/` cold-start cezası taşımamalı (worker zaten sıcak).

## Bench reproducibility

```bash
# 1) bench audio fetch (FLEURS TR streaming)
python scripts/fetch_bench_audio.py

# 2) tam koşum (faster-whisper + medium model)
STT_BACKEND=faster-whisper \
WHISPER_MODEL_ID=medium \
WHISPER_DEVICE=cpu \
WHISPER_COMPUTE_TYPE=int8 \
WHISPER_LANGUAGE=tr \
python scripts/bench_sla.py

# 3) hızlı sanity (sadece 1 örnek)
python scripts/bench_sla.py --quick
```

## Notlar — Sprint 3 öncesi yapılacaklar

1. **Model cache stratejisi:** Docker image'a medium modeli bake'le YA da named volume ile share et. İlk container boot'unda 1.5 GB indirilmesi → 2+ dakika gecikme demo riski.
2. **Cold-from-cache 8.3 s neyin parçası:** model load ~3.5 s + ilk INT8 inference + Django ORM overhead. Worker boot'unda warm-up ile bu maliyet talep anında DEĞİL, deploy anında üstlenilir.
3. **Bench sürdürülebilirliği:** Her STT/sentiment/risk backend değişiminde re-run + `docs/sla_results.md`'yi güncelle. CI'a opsiyonel nightly job eklenebilir (P2).
4. **HIGH-risk audio:** Sprint 4'te manuel kayıt eklendiğinde `data/bench_audio/manifest.json`'a 6. dosya olarak eklenir; M-6 ölçümü o zaman alınır.
