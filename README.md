# HekimPlus

Hekim-danisan takip ve sohbet arayuzu. Projede duygu analizi backend'i olarak `savasy` kullanimda ve varsayilan model olarak egitilmis checkpoint ayarlidir.

## 1) Gereksinimler

- Python 3.11+ (onerilen)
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

## 3) Veritabani ve baslatma

```bash
python manage.py migrate
python manage.py runserver
```

Uygulama acildiktan sonra:
- Danisan sohbet: `/patient/chat/`
- Hekim sohbet: `/doctor/chat/`

## 4) Duygu analizi varsayilanlari

`clinicui/settings.py` icinde varsayilanlar:

- `MENTAL_HEALTH_SENTIMENT_BACKEND = savasy`
- `SAVASY_MODEL_ID = artifacts/sentiment-finetuned-stage2`
- `SAVASY_NEUTRAL_THRESHOLD = 0.55`

Not: Ortam degiskenleri bu degerleri override eder. Eski bir terminalde model override kaldiysa temizleyin:

```powershell
$env:SAVASY_MODEL_ID=$null
```

## 5) Degerlendirme (accuracy / f1)

1000 satirlik eval dosyasi:
- `data/sentiment_eval.csv`

Degerlendirme komutu:

```bash
python -m scripts.evaluate_sentiment_backends --csv data/sentiment_eval.csv --compare mock,savasy,current --out artifacts/sentiment_eval_report_base_1000.txt
```

Son raporlar:
- `artifacts/sentiment_eval_comparison.txt`
- `artifacts/sentiment_eval_report_base_1000.txt`
- `artifacts/sentiment_eval_report_stage2_1000.txt`

## 6) Model boyutu notu

Repo boyutunu korumak icin buyuk agirlik dosyalari `.gitignore` ile dislanmistir (or. `*.safetensors`).

Eger modeli farkli ortamda calistiracaksaniz, `artifacts/sentiment-finetuned-stage2` klasorune ilgili model dosyalarini tekrar koymaniz gerekir.
