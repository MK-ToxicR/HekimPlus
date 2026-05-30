"""SLA bench için public TR audio örneklerini Hugging Face üzerinden indirir.

Kullanıcının tercihi (Sprint 2 / Q2 = "Kayıt kullanmadan başla"): manuel kayıt
yerine açık erişimli bir TR dataset'ten örnekler. `google/fleurs` "tr_tr"
config'i seçildi çünkü:
  - Public (HF login gerektirmez)
  - ASR benchmark için tasarlanmış (16 kHz, temiz konuşma)
  - Her sample'da ground-truth transcription var (gelecekte WER ölçümü için)
  - Streaming destekli → tam dataset (~GB) indirilmez, sadece 5 örnek

Çıktı:
  data/bench_audio/bench_01_short.wav  (kısa örnek, cold-start için)
  data/bench_audio/bench_02_typical.wav
  data/bench_audio/bench_03_typical.wav
  data/bench_audio/bench_04_typical.wav
  data/bench_audio/bench_05_long.wav   (en uzun, worst-case M-4 için)
  data/bench_audio/manifest.json       (her dosya için transcription + süre)

Sınırlama notu: FLEURS klinik içerikli değil — sadece STT latency
bencher için kullanılır. Risk-trigger (HIGH) senaryosu için Sprint 4 demo'da
manuel kayıt eklenmesi gerekir (SMOKE_TEST_CHECKLIST'e bayraklı todo).
"""
from __future__ import annotations

import argparse
import io
import json
import sys
from pathlib import Path

try:
    from datasets import Audio, load_dataset
except ImportError as exc:  # pragma: no cover
    sys.exit(f"datasets paketi gerekli (requirements.txt'te tanımlı): {exc}")

try:
    import soundfile as sf
except ImportError as exc:  # pragma: no cover
    sys.exit(f"soundfile paketi gerekli (`.venv/bin/pip install soundfile`): {exc}")


DEFAULT_OUT = Path(__file__).resolve().parent.parent / "data" / "bench_audio"
DATASET_ID = "google/fleurs"
DATASET_CONFIG = "tr_tr"
DATASET_SPLIT = "test"
TARGET_COUNT = 5


def _audio_duration_s(array, sampling_rate: int) -> float:
    return float(len(array)) / float(sampling_rate or 16000)


def fetch(out_dir: Path, *, count: int = TARGET_COUNT, verbose: bool = True) -> dict:
    """Streaming ile FLEURS TR örneklerini indir, WAV olarak kaydet.

    `count` adet örnek toplar — süreye göre ayırmaz (FLEURS sample'ları
    genelde 5-15 sn). 1. dosya kısa, son dosya uzun olacak şekilde post-sort
    yapılır (bench cold-start için kısa, worst-case için uzun).
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    if verbose:
        print(f"[fetch] {DATASET_ID}/{DATASET_CONFIG}:{DATASET_SPLIT} streaming...")

    # `decode=False`: datasets 4.x audio backend torchcodec'i tetikler ve
    # sistem ffmpeg (libavutil) ister. Bunu by-pass etmek için raw bytes alıp
    # soundfile ile decode ediyoruz (faster-whisper PyAV ile decode eder).
    dataset = load_dataset(
        DATASET_ID,
        DATASET_CONFIG,
        split=DATASET_SPLIT,
        streaming=True,
    ).cast_column("audio", Audio(decode=False))

    collected: list[dict] = []
    for item in dataset:
        audio = item.get("audio") or {}
        raw_bytes = audio.get("bytes")
        if not raw_bytes:
            # Bazı streaming row'lar yalnız path döndürür; HF tarafı genelde
            # bytes verir ama defensive kalalım.
            continue
        try:
            array, sr = sf.read(io.BytesIO(raw_bytes), dtype="float32")
        except Exception:
            continue
        if array is None or len(array) == 0:
            continue
        duration_s = _audio_duration_s(array, sr)
        transcription = (item.get("transcription") or item.get("raw_transcription") or "").strip()
        collected.append({
            "array": array,
            "sampling_rate": sr,
            "duration_s": duration_s,
            "transcription": transcription,
            "id": item.get("id"),
        })
        if verbose:
            print(f"  [{len(collected)}/{count}] duration={duration_s:.2f}s")
        if len(collected) >= count:
            break

    if len(collected) < count:
        raise RuntimeError(
            f"FLEURS'tan yalnız {len(collected)}/{count} örnek alınabildi. "
            "Streaming kesilmiş olabilir; tekrar dene."
        )

    # Süreye göre sırala — kısadan uzuna; bench cold-start ilk dosya kısa olsun.
    collected.sort(key=lambda x: x["duration_s"])

    manifest = {
        "dataset_id": DATASET_ID,
        "dataset_config": DATASET_CONFIG,
        "dataset_split": DATASET_SPLIT,
        "samples": [],
    }
    for idx, sample in enumerate(collected, start=1):
        if idx == 1:
            tag = "short"
        elif idx == len(collected):
            tag = "long"
        else:
            tag = "typical"
        out_path = out_dir / f"bench_{idx:02d}_{tag}.wav"
        sf.write(out_path, sample["array"], sample["sampling_rate"], subtype="PCM_16")
        manifest["samples"].append({
            "file": out_path.name,
            "duration_s": round(sample["duration_s"], 3),
            "sampling_rate": sample["sampling_rate"],
            "ground_truth": sample["transcription"],
            "source_id": sample["id"],
        })
        if verbose:
            print(f"  wrote {out_path.name} ({sample['duration_s']:.2f}s)")

    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    if verbose:
        print(f"[fetch] manifest -> {manifest_path}")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description="SLA bench için TR ses örneklerini indir.")
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_OUT,
        help=f"Hedef klasör (default: {DEFAULT_OUT})",
    )
    parser.add_argument(
        "--count",
        type=int,
        default=TARGET_COUNT,
        help=f"Örnek sayısı (default: {TARGET_COUNT})",
    )
    args = parser.parse_args()
    try:
        fetch(args.out, count=args.count)
    except Exception as exc:
        print(f"[fetch] BAŞARISIZ: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
