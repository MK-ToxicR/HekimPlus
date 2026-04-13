# Sentiment model setup (Savasy)

This project now supports a real model-backed sentiment backend:

- Provider: `savasy`
- Model: `savasy/bert-base-turkish-sentiment-cased`
- Runtime mapping:
  - `LABEL_1 -> pozitif`
  - `LABEL_0 -> negatif`
  - low-confidence outputs map to `nötr` via threshold

## 1) Install dependencies

```bash
pip install -r requirements.txt
```

## 2) Enable model backend

Set environment values before running Django:

```bash
set MENTAL_HEALTH_SENTIMENT_BACKEND=savasy
set SAVASY_MODEL_ID=savasy/bert-base-turkish-sentiment-cased
set SAVASY_NEUTRAL_THRESHOLD=0.62
```

Linux/macOS:

```bash
export MENTAL_HEALTH_SENTIMENT_BACKEND=savasy
export SAVASY_MODEL_ID=savasy/bert-base-turkish-sentiment-cased
export SAVASY_NEUTRAL_THRESHOLD=0.62
```

## 3) Optional: domain fine-tuning

If you want higher accuracy on clinic-specific language, fine-tune with your own labeled data.

Prepare CSV files:

- `data/sentiment_train.csv`
- `data/sentiment_valid.csv`

Required columns:

- `text`
- `label` (`negatif` or `pozitif`)

Then run:

```bash
python scripts/train_turkish_sentiment.py \
  --train-csv data/sentiment_train.csv \
  --valid-csv data/sentiment_valid.csv \
  --model-id savasy/bert-base-turkish-sentiment-cased \
  --output-dir artifacts/sentiment-finetuned
```

Use the fine-tuned checkpoint:

```bash
set SAVASY_MODEL_ID=artifacts/sentiment-finetuned
```

## 4) Expected behavior

- Patient chat uses model inference in `process_user_message`.
- Crisis keyword detection still overrides sentiment to `negatif` for safety.
- If model/pipeline cannot be loaded, system falls back to `mock` backend.

## 5) Compare backends on your labeled data

Create a CSV file like:

```csv
text,label
Bugün kendimi çok kötü hissediyorum,negatif
Bugün fena değilim, idare ederim,nötr
Bugün çok mutluyum ve enerjik hissediyorum,pozitif
```

Run:

```bash
python scripts/evaluate_sentiment_backends.py --csv data/sentiment_eval.csv
```

Optional:

```bash
python scripts/evaluate_sentiment_backends.py \
  --csv data/sentiment_eval.csv \
  --compare mock,savasy,current \
  --out artifacts/sentiment_eval_report.txt
```

You can view results in:

- terminal output
- `artifacts/sentiment_eval_report.txt`

## Starter datasets included

Prepared sample files:

- `data/sentiment_train.csv`
- `data/sentiment_valid.csv`
- `data/sentiment_eval.csv`

Important:

- These files are for training/evaluation experiments.
- The running app is NOT switched to trained checkpoints automatically.
- Production inference continues to use `SAVASY_MODEL_ID` unless you explicitly change env values.
