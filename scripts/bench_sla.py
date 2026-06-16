"""SLA bench script — M-4/M-5 ölçümü (P1-9).

Mevcut pipeline'ı bozmadan, prod kod yolunu birebir kullanarak süreleri ölçer.
Sonuçlar JSON olarak `docs/sla_results.json`'a yazılır + stdout özet.

Hedef metrikler (rapor s.4):
  M-4: STT + NLP/risk analizi tamamlanma süresi      < 120s   (RUN-BENCH)
  M-5: doktor paneli endpoint p95                     < 3s     (RUN-BENCH)
  M-6: kritik bildirim (Notification SENT) süresi     < 60s    (N/A — see notu)

M-6 notu: FLEURS TR örnekleri günlük konuşma; keyword-based risk analyzer
(`clinicui/services/risk/keyword.py`) bunlarda HIGH risk tetiklemez. Dolayısıyla
bu bench Notification dispatch süresini ölçemez. Sprint 4 demo öncesi manuel
kayıt edilmiş HIGH-risk örneklerle re-run gerekir (SMOKE_TEST_CHECKLIST).

Mimari kararlar (mevcut yapıyı değiştirmeden):
  - run_analysis_pipeline_now(diary_id) doğrudan çağrılır (mevcut pipeline)
  - faster-whisper modeli lazy load — ilk örnek cold, sonrakiler warm
  - Test verileri "bench_" prefix'li; cleanup try/finally ile

Kullanım:
  python scripts/bench_sla.py
  python scripts/bench_sla.py --quick      # sadece 1 örnek + dashboard
  python scripts/bench_sla.py --no-cleanup # debug için DB'yi koru
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
AUDIO_DIR = BASE_DIR / "data" / "bench_audio"
MANIFEST = AUDIO_DIR / "manifest.json"
RESULTS_JSON = BASE_DIR / "docs" / "sla_results.json"


# Django setup — script standalone çalışır.
os.environ.setdefault("DJANGO_DEBUG", "True")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "clinicui.settings")
sys.path.insert(0, str(BASE_DIR))

import django  # noqa: E402

django.setup()

from django.core.files.storage import default_storage  # noqa: E402
from django.test import Client  # noqa: E402
from django.utils import timezone  # noqa: E402

from backend_data.models import (  # noqa: E402
    AnalysisResult,
    DiaryEntry,
    Doctor,
    Notification,
    Patient,
    User,
)
from backend_data.utils import stable_id  # noqa: E402
from clinicui.backend_core.pipeline import run_analysis_pipeline_now  # noqa: E402

BENCH_USERNAME_PREFIX = "bench_"
BENCH_DOCTOR_USERNAME = f"{BENCH_USERNAME_PREFIX}doctor_sla"
BENCH_PATIENT_USERNAME = f"{BENCH_USERNAME_PREFIX}patient_sla"


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    if len(values) == 1:
        return float(values[0])
    sorted_vals = sorted(values)
    k = (len(sorted_vals) - 1) * pct
    f = int(k)
    c = min(f + 1, len(sorted_vals) - 1)
    if f == c:
        return float(sorted_vals[f])
    return float(sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f))


def ensure_bench_doctor_patient() -> tuple[Doctor, Patient]:
    """Bench için izole doktor+danışan üretir; mevcut seed'i etkilemez.

    Custom User modelinde `id` CharField PK; auto-id YOK. stable_id ile
    deterministik kimlik üret. `first_name/last_name` AbstractBaseUser'da yok.
    """
    doctor_user, _ = User.objects.update_or_create(
        username=BENCH_DOCTOR_USERNAME,
        defaults={
            'id': stable_id('user', BENCH_DOCTOR_USERNAME),
            'role': User.ROLE_DOCTOR,
            'email': f"{BENCH_DOCTOR_USERNAME}@bench.local",
            'is_active': True,
        },
    )
    doctor_user.set_password('bench-sla-only')
    doctor_user.save()

    doctor, _ = Doctor.objects.update_or_create(
        username=BENCH_DOCTOR_USERNAME,
        defaults={
            'id': stable_id('doctor', BENCH_DOCTOR_USERNAME),
            'user': doctor_user,
            'full_name': 'Bench SLA Doctor',
        },
    )

    patient_user, _ = User.objects.update_or_create(
        username=BENCH_PATIENT_USERNAME,
        defaults={
            'id': stable_id('user', BENCH_PATIENT_USERNAME),
            'role': User.ROLE_PATIENT,
            'email': f"{BENCH_PATIENT_USERNAME}@bench.local",
            'is_active': True,
        },
    )
    patient_user.set_password('bench-sla-only')
    patient_user.save()

    patient, _ = Patient.objects.update_or_create(
        username=BENCH_PATIENT_USERNAME,
        defaults={
            'id': stable_id('patient', BENCH_PATIENT_USERNAME),
            'user': patient_user,
            'doctor': doctor,
            'full_name': 'Bench SLA Patient',
            'approved': True,
        },
    )
    return doctor, patient


def stage_audio_in_storage(local_path: Path, patient: Patient) -> str:
    """Bench audio dosyasını default_storage'a kopyalar; pipeline gerçek
    storage path'i kullansın. Dönüş `audio_uri` değerine yazılır."""
    rel_path = f"diary_audio/{patient.username}/bench_{local_path.name}"
    with open(local_path, 'rb') as f:
        saved = default_storage.save(rel_path, f)
    return saved


def make_diary_entry(*, doctor: Doctor, patient: Patient, audio_uri: str, idx: int) -> DiaryEntry:
    """Pipeline'ın PENDING durumdan başlayabileceği bir DiaryEntry üretir."""
    diary_id = stable_id('bench_diary', f"{patient.id}|{idx}|{time.time_ns()}")
    diary = DiaryEntry.objects.create(
        id=diary_id,
        patient=patient,
        doctor=doctor,
        patient_key=patient.username,
        patient_name=patient.full_name,
        doctor_name=doctor.full_name,
        audio_uri=audio_uri,
        status=DiaryEntry.STATUS_PENDING,
        stress=3,
        event_timestamp=int(time.time() * 1000),
    )
    return diary


def bench_m4(*, doctor: Doctor, patient: Patient, samples: list[dict]) -> dict:
    """STT + risk pipeline süresini ölçer."""
    per_run: list[dict] = []
    cold_latency_ms = None

    for idx, sample in enumerate(samples, start=1):
        audio_path = AUDIO_DIR / sample['file']
        if not audio_path.exists():
            raise FileNotFoundError(f"Eksik bench audio: {audio_path}")

        audio_uri = stage_audio_in_storage(audio_path, patient)
        diary = make_diary_entry(doctor=doctor, patient=patient, audio_uri=audio_uri, idx=idx)

        t0 = time.monotonic()
        result = run_analysis_pipeline_now(diary.id)
        latency_ms = int((time.monotonic() - t0) * 1000)

        if cold_latency_ms is None:
            cold_latency_ms = latency_ms

        per_run.append({
            'file': sample['file'],
            'duration_s': sample.get('duration_s'),
            'latency_ms': latency_ms,
            'analysis_created': bool(result.get('analysis_created')),
            'notification_created': int(result.get('notification_created') or 0),
            'diary_status': DiaryEntry.objects.filter(pk=diary.id).values_list('status', flat=True).first(),
        })

    warm_runs = per_run[1:] if len(per_run) > 1 else per_run
    warm_latencies = [r['latency_ms'] for r in warm_runs]

    return {
        'budget_ms': 120_000,
        'cold_latency_ms': cold_latency_ms,
        'warm_p50_ms': int(percentile(warm_latencies, 0.5)),
        'warm_p95_ms': int(percentile(warm_latencies, 0.95)),
        'max_latency_ms': max(r['latency_ms'] for r in per_run),
        'within_budget': all(r['latency_ms'] < 120_000 for r in per_run),
        'per_run': per_run,
    }


def bench_m5(*, doctor: Doctor, samples_count: int = 5) -> dict:
    """Doktor dashboard endpoint p95 (TestClient + DRF /api/v1).

    `force_login` standart Django auth — DRF SessionAuthentication ile uyumlu.
    Legacy `/api/backend/doctor/patients/` custom session ('auth_ok', 'role')
    bekliyor → JWT-based `/api/v1/doctor/patients/` üzerinden ölç.
    """
    client = Client()
    client.force_login(doctor.user)

    latencies: list[float] = []
    for _ in range(samples_count):
        t0 = time.monotonic()
        resp = client.get('/api/v1/doctor/patients/')
        latencies.append((time.monotonic() - t0) * 1000)
        if resp.status_code != 200:
            return {
                'budget_ms': 3_000,
                'p50_ms': 0,
                'p95_ms': 0,
                'within_budget': False,
                'note': f'/api/v1/doctor/patients/ -> {resp.status_code}',
            }
    return {
        'budget_ms': 3_000,
        'p50_ms': int(percentile(latencies, 0.5)),
        'p95_ms': int(percentile(latencies, 0.95)),
        'max_ms': int(max(latencies)),
        'within_budget': percentile(latencies, 0.95) < 3_000,
        'samples': samples_count,
    }


def m6_placeholder() -> dict:
    return {
        'budget_ms': 60_000,
        'status': 'N/A',
        'reason': (
            'FLEURS TR örnekleri günlük konuşma; keyword risk analyzer HIGH '
            'tetiklemez. Sprint 4 öncesi manuel HIGH-risk audio kaydıyla re-run.'
        ),
    }


def cleanup_bench_data(no_cleanup: bool = False) -> None:
    if no_cleanup:
        return
    # Sırasıyla DiaryEntry, Patient, Doctor, User ve audio dosyaları temizle.
    diaries = DiaryEntry.objects.filter(patient_key=BENCH_PATIENT_USERNAME)
    for d in diaries:
        if d.audio_uri:
            try:
                default_storage.delete(d.audio_uri.lstrip('/').replace('media/', '', 1))
            except Exception:
                pass
    diaries.delete()
    Notification.objects.filter(patient_name='Bench SLA Patient').delete()
    AnalysisResult.objects.filter(diary_entry__isnull=True).delete()
    Patient.objects.filter(username=BENCH_PATIENT_USERNAME).delete()
    Doctor.objects.filter(username=BENCH_DOCTOR_USERNAME).delete()
    User.objects.filter(username__startswith=BENCH_USERNAME_PREFIX).delete()
    # Audio direktörünü topla (boş kalan klasör)
    bench_audio_root = Path('media') / 'diary_audio' / BENCH_PATIENT_USERNAME
    if bench_audio_root.exists():
        shutil.rmtree(bench_audio_root, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser(description='M-4/M-5/M-6 SLA bench script.')
    parser.add_argument('--quick', action='store_true', help='Sadece 1 örnek + dashboard.')
    parser.add_argument('--no-cleanup', action='store_true', help='Debug: bench DB kayıtlarını koru.')
    parser.add_argument(
        '--out',
        type=Path,
        default=RESULTS_JSON,
        help=f'JSON çıktı dosyası (default: {RESULTS_JSON})',
    )
    args = parser.parse_args()

    if not MANIFEST.exists():
        print(f"[bench] manifest yok: {MANIFEST}", file=sys.stderr)
        print("[bench] Önce: python scripts/fetch_bench_audio.py", file=sys.stderr)
        return 1

    manifest = json.loads(MANIFEST.read_text(encoding='utf-8'))
    samples = manifest.get('samples') or []
    if args.quick:
        samples = samples[:1]

    print(f"[bench] STT_BACKEND={os.environ.get('STT_BACKEND', 'mock')} samples={len(samples)}")

    doctor, patient = ensure_bench_doctor_patient()
    try:
        t0 = time.monotonic()
        m4 = bench_m4(doctor=doctor, patient=patient, samples=samples)
        m5 = bench_m5(doctor=doctor)
        m6 = m6_placeholder()
        total_s = round(time.monotonic() - t0, 2)
    finally:
        cleanup_bench_data(no_cleanup=args.no_cleanup)

    summary = {
        'timestamp': timezone.now().isoformat(),
        'stt_backend': os.environ.get('STT_BACKEND', 'mock'),
        'whisper_model_id': os.environ.get('WHISPER_MODEL_ID', 'medium'),
        'whisper_device': os.environ.get('WHISPER_DEVICE', 'cpu'),
        'whisper_compute_type': os.environ.get('WHISPER_COMPUTE_TYPE', 'int8'),
        'risk_backend': os.environ.get('RISK_BACKEND', 'keyword'),
        'sentiment_backend': os.environ.get('MENTAL_HEALTH_SENTIMENT_BACKEND', 'mock'),
        'sample_count': len(samples),
        'total_runtime_s': total_s,
        'm4_stt_nlp': m4,
        'm5_dashboard': m5,
        'm6_notification': m6,
    }

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')

    print(f"\n[bench] M-4 cold={m4['cold_latency_ms']}ms warm_p95={m4['warm_p95_ms']}ms "
          f"within_budget={m4['within_budget']}")
    print(f"[bench] M-5 p95={m5['p95_ms']}ms within_budget={m5['within_budget']}")
    print(f"[bench] M-6 status={m6['status']}")
    print(f"[bench] JSON -> {args.out}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
