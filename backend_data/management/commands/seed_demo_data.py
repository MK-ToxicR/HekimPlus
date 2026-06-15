from __future__ import annotations

import json

from django.core.management.base import BaseCommand
from django.db.models import Count

from backend_data.demo_sources import seed_demo_sources


def _count_snapshot():
    from backend_data.models import AIChatLog, AnalysisResult, DiaryEntry, Doctor, Notification, Patient
    return {
        'doctors': Doctor.objects.count(),
        'patients': Patient.objects.count(),
        'patients_approved': Patient.objects.filter(approved=True).count(),
        'patients_pending': Patient.objects.filter(approved=False).count(),
        'diary_entries': DiaryEntry.objects.count(),
        'analyses': AnalysisResult.objects.count(),
        'notifications': Notification.objects.count(),
        'ai_chats': AIChatLog.objects.count(),
    }


def _build_doctor_patient_map():
    from backend_data.models import Doctor
    rows = {}
    for doctor in Doctor.objects.prefetch_related('patients').order_by('full_name'):
        approved = sorted(p.full_name for p in doctor.patients.filter(approved=True))
        pending = sorted(p.full_name for p in doctor.patients.filter(approved=False))
        rows[doctor.full_name] = {'approved': approved, 'pending': pending}
    return rows


def _build_risk_breakdown():
    from backend_data.models import AnalysisResult
    counts = AnalysisResult.objects.values('risk_level').annotate(count=Count('id')).order_by('risk_level')
    return {row['risk_level']: row['count'] for row in counts}


def _build_unresolved_diaries():
    from backend_data.models import DiaryEntry
    # Diary entries where doctor FK is null (patient had no matching doctor at import time)
    no_doctor = DiaryEntry.objects.filter(doctor__isnull=True).values_list('patient_name', flat=True).distinct()
    return list(no_doctor)


class Command(BaseCommand):
    help = 'Seed demo doctors, patients, and daily records from txt/json sources into the database.'

    def add_arguments(self, parser) -> None:
        parser.add_argument('--hekim-file', dest='hekim_file', default=None)
        parser.add_argument('--danisan-file', dest='danisan_file', default=None)
        parser.add_argument('--daily-records-file', dest='daily_records_file', default=None)
        parser.add_argument(
            '--only-if-empty',
            action='store_true',
            help='Only import a source if its target table is currently empty.',
        )

    def handle(self, *_args, **options):
        pre = _count_snapshot()

        # PII fixture dosyaları (Hekim.txt/Danisan.txt/daily_records.json) silindi;
        # varsayılan kaynak artık kod içi self-contained demo veri kümesi
        # (backend_data/demo_seed.py). Bir --*-file argümanı açıkça verilirse eski
        # dosya tabanlı yol korunur (özel veri / geriye dönük uyumluluk).
        file_args = (options.get('hekim_file'), options.get('danisan_file'), options.get('daily_records_file'))
        if any(file_args):
            summary = seed_demo_sources(
                hekim_file=options.get('hekim_file'),
                danisan_file=options.get('danisan_file'),
                daily_records_file=options.get('daily_records_file'),
                only_if_empty=bool(options.get('only_if_empty')),
            )
        else:
            from backend_data.demo_seed import seed_demo_dataset
            summary = seed_demo_dataset(only_if_empty=bool(options.get('only_if_empty')))

        post = _count_snapshot()

        new_rows = {k: post[k] - pre[k] for k in pre}

        report = {
            'import_summary': summary,
            'counts': {
                'before': pre,
                'after': post,
                'new_rows': new_rows,
            },
            'doctor_patient_map': _build_doctor_patient_map(),
            'risk_breakdown': _build_risk_breakdown(),
            'unresolved_diary_entries_no_doctor': _build_unresolved_diaries(),
        }

        self.stdout.write(self.style.SUCCESS(json.dumps(report, ensure_ascii=False, indent=2)))

        # Human-readable summary to stderr
        self.stderr.write('\n--- Import Raporu ---')
        self.stderr.write(f"Doktor:         {pre['doctors']} → {post['doctors']}  (+{new_rows['doctors']})")
        self.stderr.write(f"Hasta:          {pre['patients']} → {post['patients']}  (+{new_rows['patients']})")
        self.stderr.write(f"  onaylı:       {post['patients_approved']}")
        self.stderr.write(f"  onay bekliyor:{post['patients_pending']}")
        self.stderr.write(f"DiaryEntry:     {pre['diary_entries']} → {post['diary_entries']}  (+{new_rows['diary_entries']})")
        self.stderr.write(f"AnalysisResult: {pre['analyses']} → {post['analyses']}  (+{new_rows['analyses']})")
        self.stderr.write(f"Notification:   {pre['notifications']} → {post['notifications']}  (+{new_rows['notifications']})")
        self.stderr.write(f"AIChatLog:      {post['ai_chats']}")

        risk = _build_risk_breakdown()
        self.stderr.write(f"\nRisk dağılımı (AnalysisResult): {risk}")

        unresolved = _build_unresolved_diaries()
        if unresolved:
            self.stderr.write(f"\nUYARI — Doktor FK eksik diary kayıtları ({len(unresolved)} hasta): {unresolved}")
        else:
            self.stderr.write('\nTüm diary kayıtlarında doktor ilişkisi tamam.')

        self.stderr.write('\nDoktor → Hasta ilişkileri:')
        for doc_name, pmap in _build_doctor_patient_map().items():
            approved_list = ', '.join(pmap['approved']) or '—'
            pending_list = ', '.join(pmap['pending']) or '—'
            self.stderr.write(f"  {doc_name}:")
            self.stderr.write(f"    onaylı:       {approved_list}")
            if pmap['pending']:
                self.stderr.write(f"    onay bekliyor:{pending_list}")
