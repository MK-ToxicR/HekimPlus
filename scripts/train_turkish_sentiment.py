from __future__ import annotations

import argparse
from pathlib import Path
from typing import Dict

from datasets import DatasetDict, Value, load_dataset
from transformers import (
    AutoModelForSequenceClassification,
    AutoTokenizer,
    DataCollatorWithPadding,
    Trainer,
    TrainingArguments,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Fine-tune Turkish sentiment model for clinic domain.")
    parser.add_argument("--train-csv", required=True, help="Path to train CSV (text,label).")
    parser.add_argument("--valid-csv", required=True, help="Path to validation CSV (text,label).")
    parser.add_argument("--model-id", default="savasy/bert-base-turkish-sentiment-cased")
    parser.add_argument("--output-dir", default="artifacts/sentiment-finetuned")
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--lr", type=float, default=2e-5)
    parser.add_argument("--max-length", type=int, default=256)
    return parser.parse_args()


def build_dataset(train_csv: str, valid_csv: str) -> DatasetDict:
    data_files = {"train": train_csv, "validation": valid_csv}
    ds = load_dataset("csv", data_files=data_files)
    return DatasetDict({"train": ds["train"], "validation": ds["validation"]})


def build_label_maps(dataset: DatasetDict) -> tuple[Dict[str, int], Dict[int, str]]:
    canonical = ["negatif", "nötr", "pozitif"]
    found = set()
    for split in ("train", "validation"):
        for value in dataset[split]["label"]:
            found.add(str(value).strip().lower())
    labels = [name for name in canonical if name in found]
    if not labels:
        raise ValueError("No supported labels found. Use negatif/nötr/pozitif.")
    if len(labels) < 2:
        raise ValueError("Need at least 2 distinct labels in dataset.")
    label2id = {label: idx for idx, label in enumerate(labels)}
    id2label = {idx: label for label, idx in label2id.items()}
    return label2id, id2label


def compute_metrics_builder():
    def compute_metrics(eval_pred) -> Dict[str, float]:
        logits, labels = eval_pred
        preds = logits.argmax(axis=-1)
        total = max(1, len(labels))
        acc = float((preds == labels).sum()) / total
        label_set = sorted(set(int(x) for x in labels))
        f1_scores = []
        for label in label_set:
            tp = int(((preds == label) & (labels == label)).sum())
            fp = int(((preds == label) & (labels != label)).sum())
            fn = int(((preds != label) & (labels == label)).sum())
            precision = tp / max(1, tp + fp)
            recall = tp / max(1, tp + fn)
            denom = precision + recall
            f1 = (2 * precision * recall / denom) if denom > 0 else 0.0
            f1_scores.append(f1)
        f1_macro = sum(f1_scores) / max(1, len(f1_scores))
        return {
            "accuracy": acc,
            "f1_macro": f1_macro,
        }

    return compute_metrics


def main() -> None:
    args = parse_args()
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    dataset = build_dataset(args.train_csv, args.valid_csv)
    label2id, id2label = build_label_maps(dataset)
    tokenizer = AutoTokenizer.from_pretrained(args.model_id)

    def transform_label(example):
        label = str(example["label"]).strip().lower()
        if label not in label2id:
            raise ValueError(f"Unsupported label: {label}. Use only negatif/nötr/pozitif.")
        example["label"] = label2id[label]
        return example

    dataset = dataset.map(transform_label)
    dataset = dataset.cast_column("label", Value("int64"))

    def tokenize(batch):
        return tokenizer(batch["text"], truncation=True, max_length=args.max_length)

    tokenized = dataset.map(tokenize, batched=True)
    keep = {"input_ids", "attention_mask", "token_type_ids", "label"}
    drop_columns = [c for c in tokenized["train"].column_names if c not in keep]
    if drop_columns:
        tokenized = tokenized.remove_columns(drop_columns)
    collator = DataCollatorWithPadding(tokenizer=tokenizer)

    model = AutoModelForSequenceClassification.from_pretrained(
        args.model_id,
        num_labels=len(label2id),
        id2label=id2label,
        label2id=label2id,
        ignore_mismatched_sizes=True,
    )

    training_args = TrainingArguments(
        output_dir=str(output_dir),
        learning_rate=args.lr,
        per_device_train_batch_size=args.batch_size,
        per_device_eval_batch_size=args.batch_size,
        num_train_epochs=args.epochs,
        eval_strategy="epoch",
        save_strategy="epoch",
        load_best_model_at_end=True,
        metric_for_best_model="f1_macro",
        greater_is_better=True,
        logging_steps=50,
        save_total_limit=2,
    )

    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=tokenized["train"],
        eval_dataset=tokenized["validation"],
        data_collator=collator,
        compute_metrics=compute_metrics_builder(),
    )

    trainer.train()
    metrics = trainer.evaluate()
    trainer.save_model(str(output_dir))
    tokenizer.save_pretrained(str(output_dir))

    print("Training complete.")
    print(metrics)
    print(f"Saved model to: {output_dir}")


if __name__ == "__main__":
    main()
