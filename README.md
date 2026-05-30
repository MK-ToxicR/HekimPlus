# HekimPlus

Hekim-danışan takip ve sohbet arayüzü. Projede duygu analizi backend'i olarak `savasy` kullanımda ve varsayılan model olarak eğitilmiş checkpoint ayarlıdır.

## 1) Gereksinimler

- Python 3.11+ (önerilen)
- Windows PowerShell veya bash

## 2) Kurulum

```bash
python -m venv .venv
```

PowerShell:

```powershell
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## 3) Ortam değişkenleri

`.env.example` dosyasını kopyalayın ve düzenleyin:

```bash
cp .env.example .env
```

Önemli: `DJANGO_DEBUG` artık varsayılan olarak `False`'tur. Geliştirme makinesi için `.env` içinde `DJANGO_DEBUG=True` olduğundan emin olun (aksi halde `DJANGO_SECRET_KEY` da zorunlu olur).

Üretimde mutlaka `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS` ve gerekiyorsa `DJANGO_CSRF_TRUSTED_ORIGINS` doldurulmalıdır.

## 4) Veritabanı ve başlatma

```bash
python manage.py migrate
python manage.py seed_demo_data
python manage.py runserver
```

Uygulama açıldıktan sonra:
- Danışan sohbet: `/patient/chat/`
- Hekim sohbet: `/doctor/chat/`
- Sesli günlük dosyaları doğrudan public media URL'iyle sunulmaz; yetkili erişim `/api/backend/diary/<diary_id>/audio/` endpoint'i üzerinden yapılır.

JWT tabanlı API yüzeyi `/api/v1/` altındadır:
- `POST /api/v1/auth/token/`
- `POST /api/v1/auth/token/refresh/`
- `GET /api/v1/me/`
- `GET /api/v1/doctor/patients/`
- `GET /api/v1/patient/history/`

RBAC ve API regresyon testleri:

```bash
DJANGO_DEBUG=True python3 manage.py test backend_data.tests
```

## 5) Duygu analizi varsayılanları

`clinicui/settings.py` içinde varsayılanlar:

- `MENTAL_HEALTH_SENTIMENT_BACKEND = savasy`
- `SAVASY_MODEL_ID = artifacts/sentiment-finetuned-stage2`
- `SAVASY_NEUTRAL_THRESHOLD = 0.55`

Not: Ortam değişkenleri bu değerleri override eder. Eski bir terminalde model override kaldıysa temizleyin:

```powershell
$env:SAVASY_MODEL_ID=$null
```

## 6) Değerlendirme (accuracy / f1)

1000 satırlık eval dosyası:
- `data/sentiment_eval.csv`

Değerlendirme komutu:

```bash
python -m scripts.evaluate_sentiment_backends --csv data/sentiment_eval.csv --compare mock,savasy,current --out artifacts/sentiment_eval_report_base_1000.txt
```

Son raporlar:
- `artifacts/sentiment_eval_comparison.txt`
- `artifacts/sentiment_eval_report_base_1000.txt`
- `artifacts/sentiment_eval_report_stage2_1000.txt`

## 7) Model boyutu notu

Repo boyutunu korumak için büyük ağırlık dosyaları `.gitignore` ile dışlanmıştır (ör. `*.safetensors`).

Eğer modeli farklı ortamda çalıştıracaksanız, `artifacts/sentiment-finetuned-stage2` klasörüne ilgili model dosyalarını tekrar koymanız gerekir.

## 8) STT (Speech-to-Text)

Sesli günlük → metin dönüşümü `faster-whisper` ile yerel olarak yapılır (FR-4).
Varsayılan ayarlar:

- `STT_BACKEND=mock` (CI/dev kolaylığı için; gerçek STT için `faster-whisper` yapın)
- `WHISPER_MODEL_ID=medium` (~%13 WER Türkçe; klinik bağlam için minimum)
- `WHISPER_DEVICE=cpu`, `WHISPER_COMPUTE_TYPE=int8`

Tam kurulum, GPU geçişi, sorun giderme: bkz. [docs/stt_setup.md](docs/stt_setup.md).
