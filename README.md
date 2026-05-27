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

## 3) Veritabanı ve başlatma

```bash
python manage.py migrate
python manage.py seed_demo_data
python manage.py runserver
```

Uygulama açıldıktan sonra:
- Danışan sohbet: `/patient/chat/`
- Hekim sohbet: `/doctor/chat/`

## 4) Duygu analizi varsayılanları

`clinicui/settings.py` içinde varsayılanlar:

- `MENTAL_HEALTH_SENTIMENT_BACKEND = savasy`
- `SAVASY_MODEL_ID = artifacts/sentiment-finetuned-stage2`
- `SAVASY_NEUTRAL_THRESHOLD = 0.55`

Not: Ortam değişkenleri bu değerleri override eder. Eski bir terminalde model override kaldıysa temizleyin:

```powershell
$env:SAVASY_MODEL_ID=$null
```

## 5) Değerlendirme (accuracy / f1)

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

## 6) Model boyutu notu

Repo boyutunu korumak için büyük ağırlık dosyaları `.gitignore` ile dışlanmıştır (ör. `*.safetensors`).

Eğer modeli farklı ortamda çalıştıracaksanız, `artifacts/sentiment-finetuned-stage2` klasörüne ilgili model dosyalarını tekrar koymanız gerekir.
