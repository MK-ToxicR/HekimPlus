from __future__ import annotations

import argparse
import csv
import os
from collections import Counter
from pathlib import Path
from typing import Dict, List, Tuple

import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "clinicui.settings")
django.setup()

from clinicui.services.sentiment.factory import get_sentiment_analyzer
from clinicui.services.sentiment.mock import MockSentimentAnalyzer
from clinicui.services.sentiment.savasy import SavasySentimentAnalyzer

LABELS = ["negatif", "nötr", "pozitif"]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Compare sentiment backends on labeled CSV.")
    parser.add_argument(
        "--csv",
        required=True,
        help="CSV path with columns: text,label. Label must be pozitif/nötr/negatif.",
    )
    parser.add_argument(
        "--out",
        default="artifacts/sentiment_eval_report.txt",
        help="Report output path.",
    )
    parser.add_argument(
        "--compare",
        default="mock,savasy,current",
        help="Comma-separated backends to evaluate: mock,savasy,current",
    )
    return parser.parse_args()


def load_rows(path: str) -> List[Tuple[str, str]]:
    rows: List[Tuple[str, str]] = []
    allowed = {"pozitif", "nötr", "negatif"}
    with open(path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for idx, row in enumerate(reader, start=2):
            text = str(row.get("text") or "").strip()
            label = str(row.get("label") or "").strip().lower()
            if not text:
                continue
            if label not in allowed:
                raise ValueError(f"Invalid label at CSV line {idx}: {label}")
            rows.append((text, label))
    if not rows:
        raise ValueError("No valid rows found in CSV.")
    return rows


def backend_instance(name: str):
    if name == "mock":
        return MockSentimentAnalyzer()
    if name == "savasy":
        return SavasySentimentAnalyzer()
    if name == "current":
        return get_sentiment_analyzer()
    raise ValueError(f"Unsupported backend: {name}")


def build_confusion_matrix(y_true: List[str], y_pred: List[str], labels: List[str]) -> List[List[int]]:
    index = {label: idx for idx, label in enumerate(labels)}
    matrix = [[0 for _ in labels] for _ in labels]
    for gold, pred in zip(y_true, y_pred):
        matrix[index[gold]][index[pred]] += 1
    return matrix


def accuracy(y_true: List[str], y_pred: List[str]) -> float:
    correct = sum(1 for g, p in zip(y_true, y_pred) if g == p)
    return correct / max(1, len(y_true))


def macro_f1(y_true: List[str], y_pred: List[str], labels: List[str]) -> float:
    scores: List[float] = []
    for label in labels:
        tp = sum(1 for g, p in zip(y_true, y_pred) if g == label and p == label)
        fp = sum(1 for g, p in zip(y_true, y_pred) if g != label and p == label)
        fn = sum(1 for g, p in zip(y_true, y_pred) if g == label and p != label)
        precision = tp / max(1, tp + fp)
        recall = tp / max(1, tp + fn)
        denom = precision + recall
        f1 = (2 * precision * recall / denom) if denom > 0 else 0.0
        scores.append(f1)
    return sum(scores) / max(1, len(scores))


def classification_report_text(y_true: List[str], y_pred: List[str], labels: List[str]) -> str:
    lines = ["label        precision  recall     f1-score  support"]
    for label in labels:
        tp = sum(1 for g, p in zip(y_true, y_pred) if g == label and p == label)
        fp = sum(1 for g, p in zip(y_true, y_pred) if g != label and p == label)
        fn = sum(1 for g, p in zip(y_true, y_pred) if g == label and p != label)
        support = sum(1 for g in y_true if g == label)
        precision = tp / max(1, tp + fp)
        recall = tp / max(1, tp + fn)
        denom = precision + recall
        f1 = (2 * precision * recall / denom) if denom > 0 else 0.0
        lines.append(f"{label:<12}{precision:>8.4f}{recall:>9.4f}{f1:>12.4f}{support:>9}")
    return "\n".join(lines)


def evaluate_backend(name: str, rows: List[Tuple[str, str]]) -> str:
    analyzer = backend_instance(name)
    y_true: List[str] = []
    y_pred: List[str] = []
    confidences: List[float] = []
    providers = Counter()
    models = Counter()

    for text, gold in rows:
        result = analyzer.analyze(text)
        y_true.append(gold)
        y_pred.append(result.label)
        confidences.append(float(result.confidence))
        providers[result.provider] += 1
        models[result.model_id] += 1

    acc = accuracy(y_true, y_pred)
    f1_macro = macro_f1(y_true, y_pred, LABELS)
    avg_conf = sum(confidences) / max(1, len(confidences))
    cm = build_confusion_matrix(y_true, y_pred, LABELS)
    report = classification_report_text(y_true, y_pred, LABELS)

    return (
        f"=== BACKEND: {name} ===\n"
        f"accuracy: {acc:.4f}\n"
        f"f1_macro: {f1_macro:.4f}\n"
        f"avg_confidence: {avg_conf:.4f}\n"
        f"providers: {dict(providers)}\n"
        f"models: {dict(models)}\n"
        f"confusion_matrix [negatif, nötr, pozitif]:\n{cm}\n\n"
        f"classification_report:\n{report}\n"
    )


def main() -> None:
    args = parse_args()
    rows = load_rows(args.csv)
    backends = [x.strip() for x in args.compare.split(",") if x.strip()]
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    chunks = [f"rows: {len(rows)}\nlabel_distribution: {dict(Counter([label for _, label in rows]))}\n"]
    for backend in backends:
        chunks.append(evaluate_backend(backend, rows))

    text = "\n".join(chunks)
    out_path.write_text(text, encoding="utf-8")
    print(text)
    print(f"\nSaved report: {out_path}")


if __name__ == "__main__":
    main()
