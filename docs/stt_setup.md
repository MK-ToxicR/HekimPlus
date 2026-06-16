# STT (Speech-to-Text) Kurulum ve Operasyon Rehberi

Hekim+ STT katmanı FR-4'ü karşılar: danışan sesli günlüğü → metin transkripsiyonu → NLP/risk
pipeline'ına input. Backend: **faster-whisper** (yerel, KVKK uyumlu).

---

## 1. Mimari özet

```
patient/record/ POST → save_daily_record
                          │
                          ▼
                process_daily_record_backend
                          │
                          ▼  (import_daily_record_payloads, run_analysis=False)
                  DiaryEntry persist (atomik)
                          │
                          ▼  (enqueue_diary_analysis)
        ANALYSIS_PIPELINE_MODE=celery → Celery worker
        ANALYSIS_PIPELINE_MODE=sync   → request thread
                          │
                          ▼
                run_analysis_for_entry
                          │
                          ▼  (transcript boş + audio var ise)
                STTBackend.transcribe(audio_uri)   ◀── BURASI
                          │
                          ▼
                  DiaryEntry.transcript_text ← STT çıktısı
                          │
                          ▼
                  assess_risk(transcript_text, ...)
                          │
                          ▼
                  AnalysisResult + Notification
```

STT sözleşmesi: `STTBackend.transcribe(audio_storage_path: str) -> STTResult`.
İki implementation: `MockSTTBackend` (CI/dev fallback) ve `FasterWhisperSTTBackend`.
`STTResult` tek classifier ile görünür duruma çevrilir:

- `ok` — gerçek provider transcript üretti.
- `empty` — gerçek provider çalıştı ama konuşma/transcript yok.
- `degraded` — `mock` provider veya faster-whisper fallback devrede; uygulama çalışır ama kullanıcı manuel metni gözden geçirmelidir.

---

## 2. Kurulum (dev makinesi)

### 2.1 Paketler

```bash
pip install -r requirements.txt   # faster-whisper>=1.0,<2.0 dahil
```

`faster-whisper` aşağıdaki transitif paketleri de kurar:
- `ctranslate2` — C++ tabanlı inference engine
- `tokenizers` — HF tokenizer (zaten kurulu)
- `huggingface-hub` — model indirme
- `onnxruntime` — VAD (Voice Activity Detection) için

PyAV ile audio decoding yapıldığı için **sistem ffmpeg gerekmiyor**.

### 2.2 .env ayarları

```env
STT_BACKEND=faster-whisper
WHISPER_MODEL_ID=medium
WHISPER_DEVICE=cpu
WHISPER_COMPUTE_TYPE=int8
WHISPER_LANGUAGE=tr
WHISPER_BEAM_SIZE=5
```

Docker/local ürün yolunda varsayılan `STT_BACKEND=faster-whisper` olur.
`STT_BACKEND=mock` yalnız hızlı/offline demo veya CI senaryosu için bilinçli
override'dır; bu durumda transcript boş kalır ve `/api/transcribe/` yanıtında
`stt_status=degraded` döner.

### 2.3 İlk warm-up

İlk gerçek `transcribe` veya Celery warm-up çağrısında HF Hub'dan model
dosyaları indirilir:

| Model | Disk |
|---|---|
| medium | ~1.5 GB |
| large-v3 | ~3 GB |

Cache lokasyonu lokal Python'da `~/.cache/huggingface/hub/`; Docker'da
`HF_HOME=/hf-cache` ve `hf-cache` named volume kullanılır. Cache dolduktan sonra
warm-up süresi büyük ölçüde düşer.
Network kapalı ortamlarda `WHISPER_MODEL_ID` yerel bir model klasörüne
işaret etmeli veya HF cache önceden doldurulmalıdır; aksi halde backend
`degraded` fallback'e düşer.

Docker real-STT başlatma:

```bash
docker compose up --build
```

Mock'a bilinçli düşmek için:

```bash
STT_BACKEND=mock INSTALL_STT_DEPS=false docker compose up --build
```

---

## 3. Prod operasyonu

### 3.1 Celery worker preload (uygulandı)

Cold-start cezası `clinicui/celery.py::warm_up_models` ile worker boot'unda
otomatik çözülür. Hook iki modeli sırayla preload eder:

- **STT** — `STT_BACKEND != mock` ise `FasterWhisperSTTBackend._get_model()`
  tetikler (ilk koşuda HF Hub'dan indirir, cache'leyince <5 s).
- **Sentiment** — `MENTAL_HEALTH_SENTIMENT_BACKEND != mock` ise
  `analyzer.analyze("warm-up")` ile pipeline init'i tetikler.

Fail-soft: warm-up hatası WARNING log + devam — runtime tarafında STT mock
fallback ve sentiment mock fallback zaten var, prod'u durdurmayız.

Worker logunda görmek için:

```
[INFO] clinicui.celery: STT model preloaded: backend=faster-whisper
[INFO] clinicui.celery: Sentiment model preloaded: backend=savasy
```

> **Not:** Celery `beat` process'i bu hook'u tetiklemez — beat yalnız task
> queue eder, gerçek inference worker'da koşar. `worker` ve `beat`
> ayrı process olarak başlatılır (Adım 5'te docker-compose ile sabitlenecek).

### 3.2 GPU geçişi

Sunucuya NVIDIA GPU eklenirse env değişimi:

```env
WHISPER_DEVICE=cuda
WHISPER_COMPUTE_TYPE=float16
```

CUDA toolkit + cuDNN gereksinimleri için faster-whisper README'sini takip edin.
Kod tarafı değişmez.

### 3.3 Bellek profili (CPU + INT8)

| Model | RAM (idle) | RAM (peak inference) |
|---|---|---|
| medium | ~1.5 GB | ~2 GB |
| large-v3 | ~3 GB | ~4 GB |

Celery worker concurrency'sini RAM bütçesine göre ayarlayın:
- Tek model paylaşıldığı için worker × N → toplam RAM = ~model RAM + per-worker overhead

---

## 4. Doğruluk ve performans beklentileri

### 4.1 Türkçe WER (Common Voice 15)

| Model | WER ≈ | M-1 (≤%15)? |
|---|---|---|
| tiny | ~32% | ❌ |
| base | ~24% | ❌ |
| small | ~18% | Sınırda |
| **medium** | **~13%** | **✅** |
| large-v3 | ~9% | ✅ + marj |

### 4.2 Latency (1 dakikalık audio, Apple Silicon CPU, INT8)

| Model | Yaklaşık |
|---|---|
| medium | 3-5 s |
| large-v3 | 7-10 s |

M-4 SLA (<120s STT+NLP toplam) için medium ile bolca marj.

---

## 5. Sorun giderme

### 5.1 "faster-whisper not installed"

`pip install faster-whisper` ile kurun. Mevcut `STT_BACKEND=mock` ayarı pipeline'ı
kırmaz, sadece transcript boş kalır ve `stt_status=degraded` olarak görünür.

### 5.2 "model load failed"

İlk indirmede HF Hub'a erişim yoksa veya model adı yanlışsa loglarda
`faster_whisper load: ...` görürsünüz. Backend mock fallback'e geçer.
`HF_HUB_OFFLINE=1` env'i olmadığından emin olun.

### 5.3 Audio format hatası

PyAV webm/ogg/wav/mp3/m4a/flac destekler. Test edilmiş upload kapsamı
`DAILY_AUDIO_ALLOWED_CONTENT_TYPES` ile sınırlı; yeni format eklenirse
hem upload validasyonunu hem buradaki kapsamı genişletin.

### 5.4 Boş transcript

VAD filter (sessizleri atla) çok agresifse boş çıkabilir. `vad_filter=False`
denemek için kod değişikliği gerekir; alternatif olarak audio level'i çok
düşükse mikrofon kalibrasyonu sorunu.

`stt_status=empty` yalnız gerçek provider çalışıp boş transcript ürettiğinde
döner. `mock` veya faster-whisper fallback durumları `degraded` olarak ayrılır.

### 5.5 Model indirmeden test

STT backend davranışı fake backend'lerle doğrulanır; gerçek model indirmez:

```bash
DJANGO_DEBUG=True .venv/bin/python manage.py test backend_data.tests.test_transcribe_stt_status
```

### 5.6 Gerçek model smoke testi

Bu test gerçek modeli kullanır; ilk çalıştırma model indirir/cache'ler:

```bash
docker compose cp ./sample-tr.wav web:/tmp/sample-tr.wav
docker compose exec web python manage.py verify_stt /tmp/sample-tr.wav --expect-real --expect-transcript
```

Başarılı ürün çıktısında şu çizgiler beklenir:

```text
stt_status=ok
provider=faster-whisper
transcript_chars=<0'dan büyük sayı>
```

`stt_status=degraded` veya `provider=mock` görünürse gerçek STT kabulü geçmedi
demektir.

---

## 6. KVKK notu

faster-whisper tamamen yerel çalışır; audio dosyaları infra dışına çıkmaz.
Yine de:
- Tmp dosyalar transcribe sonrası `os.unlink` ile silinir (gövdedeki `finally`).
- Audio'lar `default_storage` üzerinden saklanır; KVKK silme akışında
  `DiaryEntry.delete()` audio dosyasını da düşürmelidir (P1 audit log + silme
  politikası geldiğinde formalleşecek).
- Model HF Hub'dan indirilir; tek seferlik telemetry HF'in kendi politikasına
  bağlı (akademik kullanıma uygun).

---

## 7. İleriye dönük iyileştirmeler

- **Audio preprocessing:** 16 kHz mono PCM normalize → +%1-2 doğruluk. `pydub`
  veya `ffmpeg` ile yapılabilir; backend katmanına `_preprocess_audio` adımı
  eklemek yeterli.
- **Fine-tune:** Klinik Türkçe için Whisper fine-tune (HF transformers ile).
  Bu adımda AI ekibiyle iş bölümü yapılmalı — STT mimarisi backend'de ama
  Türkçe-tıp jargonu eğitimi NLP yetkinliği gerektiriyor.
- **Streaming:** Şu an offline (full audio) transcribe; gerçek-zamanlı geri
  bildirim istenirse faster-whisper'ın stream API'si kullanılabilir.
- **Latency metric persist:** `STTResult.latency_ms` zaten log'da; P1-10
  kapsamında `AnalysisResult.stt_latency_ms` alanına yazılır.
