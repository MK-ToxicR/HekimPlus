"""Self-contained demo dataset + seeder for the jury demo.

Önceki seed kaynakları (Hekim.txt / Danisan.txt / daily_records.json) PII
gerekçesiyle silindi (commit 02832cb). Bu modül aynı veriyi — aynı kullanıcı
adları, '1234' demo parolaları ve aynı kayıt şekliyle — kod içinde tutar:

  * Dosya gerektirmez → temiz checkout'ta ve `docker compose up` ile çalışır.
  * `update_or_create` + stable_id sayesinde idempotent → entrypoint her boot'ta
    yeniden çalıştırabilir, satır çoğalmaz.
  * Elle düzenlemesi kolay: aşağıdaki üç liste/dict eski .txt/.json satırlarının
    birebir karşılığı — yeni doktor/hasta/kayıt eklemek için listeye dict ekleyin.

NOT (idempotency): DiaryEntry stable_id'si `timestamp`'i de kapsar. Bu yüzden
kayıt zaman damgaları SABİT (now() değil) — değişken olsaydı her seed yeni satır
üretirdi. Demo için 2026-06 civarına sabitlendi.
"""
from __future__ import annotations

import datetime as _dt
import logging
from typing import Any, Dict, List

from backend_data.models import Doctor, DiaryEntry, Patient, PatientSchedule
from backend_data.utils import stable_id
from clinicui.backend_core.storage import (
    dt_from_ts,
    import_daily_record_payloads,
    upsert_doctor_rows,
    upsert_patient_rows,
)

logger = logging.getLogger('backend_data.demo_seed')

DEMO_PASSWORD = '1234'

# 2026-06-14 00:00 UTC. Tüm demo kayıtları bunun etrafında SABİT offset'lerle.
_BASE_TS = 1781395200
_DAY = 86400


# --- Doktorlar (eski Hekim.txt satırları) -------------------------------------
DEMO_DOCTORS: List[Dict[str, Any]] = [
    {'username': 'mehmet.dikmen', 'password': DEMO_PASSWORD, 'full_name': 'Mehmet Dikmen',
     'clinic_code': 'BU-CLINIC', 'phone': '+905320000001'},
    {'username': 'emre.sumer', 'password': DEMO_PASSWORD, 'full_name': 'Emre Sümer',
     'clinic_code': 'BU-CLINIC', 'phone': '+905320000002'},
    {'username': 'cagatay.erdas', 'password': DEMO_PASSWORD, 'full_name': 'Çağatay Berke Erdaş',
     'clinic_code': 'BU-CLINIC', 'phone': '+905320000003'},
]


# --- Hastalar (eski Danisan.txt satırları) ------------------------------------
# approved=True → giriş + panoda görünür; approved=False → doktorun "onay
# bekleyenler" listesinde. Hem onaylı hem onay bekleyen hasta demoda lazım.
DEMO_PATIENTS: List[Dict[str, Any]] = [
    {'username': 'demo.danisan', 'password': DEMO_PASSWORD, 'full_name': 'Ayşe Yılmaz',
     'doctor_name': 'Mehmet Dikmen', 'phone': '+905321000001', 'approved': True},
    {'username': 'hizir.acil', 'password': DEMO_PASSWORD, 'full_name': 'Hızır Acil',
     'doctor_name': 'Mehmet Dikmen', 'phone': '+905321000002', 'approved': True},
    {'username': 'mert.korkmaz', 'password': DEMO_PASSWORD, 'full_name': 'Mert Korkmaz',
     'doctor_name': 'Mehmet Dikmen', 'phone': '+905321000003', 'approved': True},
    {'username': 'zeynep.pending', 'password': DEMO_PASSWORD, 'full_name': 'Zeynep Demir (Onay Bekliyor)',
     'doctor_name': 'Mehmet Dikmen', 'phone': '+905321000004', 'approved': False},
    {'username': 'ceren.aksoy', 'password': DEMO_PASSWORD, 'full_name': 'Ceren Aksoy',
     'doctor_name': 'Emre Sümer', 'phone': '+905321000005', 'approved': True},
    {'username': 'gokhan.yilmaz', 'password': DEMO_PASSWORD, 'full_name': 'Gökhan Yılmaz',
     'doctor_name': 'Emre Sümer', 'phone': '+905321000006', 'approved': True},
    {'username': 'kaan.ozcan', 'password': DEMO_PASSWORD, 'full_name': 'Kaan Özcan',
     'doctor_name': 'Çağatay Berke Erdaş', 'phone': '+905321000007', 'approved': True},
    {'username': 'burak.pending', 'password': DEMO_PASSWORD, 'full_name': 'Burak Demir (Onay Bekliyor)',
     'doctor_name': 'Çağatay Berke Erdaş', 'phone': '+905321000008', 'approved': False},
]


def _rec(patient_key: str, patient_name: str, doctor_name: str, *, text: str,
         day_offset: int, stress: int, mood: str, sleep: str) -> Dict[str, Any]:
    """daily_records.json tek kayıt şeklinin kod içi karşılığı."""
    return {
        'patient_key': patient_key,
        'patient_name': patient_name,
        'doctor_name': doctor_name,
        'record_text': text,
        'timestamp': _BASE_TS - day_offset * _DAY,
        'stress': stress,
        'mood': mood,
        'sleep': sleep,
    }


# --- Günlük kayıtlar → analiz hattıyla COMPLETED + AnalysisResult + bildirim ---
# Hepsi import sırasında senkron analiz edilir (run_analysis=True) ve COMPLETED'a
# geçer. hizir.acil'in kriz kaydı HIGH_RISK keyword içerir → risk_level=HIGH →
# RISK_ALERT bildirimi (manşet demo yeteneği).
DEMO_DAILY_RECORDS: List[Dict[str, Any]] = [
    # KRİZ kaydı — HIGH_RISK keyword'leri ('kendime zarar', 'yaşamak istemiyorum').
    _rec('hizir.acil', 'Hızır Acil', 'Mehmet Dikmen',
         text=('Son günlerde kendime zarar vermeyi çok düşünüyorum. '
               'Artık yaşamak istemiyorum, her şey anlamsız geliyor.'),
         day_offset=0, stress=10, mood='gergin', sleep='Çok düşük'),
    # Kriz öncesi sakin temel kayıt — bilinçli olarak risk keyword'ü YOK ve düşük
    # stres: skoru LOW'da tutar. (Güçlü distress ifadeleri keyword MEDIUM bandını
    # 0.82'ye taşır; RISK_ALERT HIGH eşiği 0.8 olduğundan MEDIUM bir kayıt yanlış
    # şekilde "Yüksek risk sinyali" başlığı alırdı. Temiz MEDIUM örneği Gökhan
    # Yılmaz'da; bu kayıt "dün baseline → bugün kriz" anlatısını verir.)
    _rec('hizir.acil', 'Hızır Acil', 'Mehmet Dikmen',
         text='Dün sakin bir gündü, doktorumla görüştüm ve biraz rahatladım.',
         day_offset=2, stress=3, mood='normal', sleep='Orta'),
    # demo.danisan — orta/düşük seyir.
    _rec('demo.danisan', 'Ayşe Yılmaz', 'Mehmet Dikmen',
         text='Bugün biraz kaygılıyım, uyku düzenim bozuldu ve yorgun hissettim.',
         day_offset=1, stress=6, mood='normal', sleep='Orta'),
    _rec('demo.danisan', 'Ayşe Yılmaz', 'Mehmet Dikmen',
         text='Bugün kendimi daha iyi hissediyorum, kısa bir yürüyüş yaptım.',
         day_offset=3, stress=2, mood='normal', sleep='İyi'),
    # mert.korkmaz — pozitif.
    _rec('mert.korkmaz', 'Mert Korkmaz', 'Mehmet Dikmen',
         text='Bugün spor yaptım, harika hissettim. Motivasyonum yüksek.',
         day_offset=1, stress=1, mood='mutlu', sleep='İyi'),
    # ceren.aksoy — pozitif.
    _rec('ceren.aksoy', 'Ceren Aksoy', 'Emre Sümer',
         text='Ailemi gördüm, çok iyi hissettim. Sosyal desteğim güçlü.',
         day_offset=2, stress=2, mood='mutlu', sleep='İyi'),
    # gokhan.yilmaz — orta.
    _rec('gokhan.yilmaz', 'Gökhan Yılmaz', 'Emre Sümer',
         text='Geç yatıyorum, sabah bitkin kalkıyorum. Bazen umutsuzum.',
         day_offset=2, stress=7, mood='yorgun', sleep='Kötü'),
    # kaan.ozcan — düşük.
    _rec('kaan.ozcan', 'Kaan Özcan', 'Çağatay Berke Erdaş',
         text='Sakin bir gündü, işler yolunda gitti.',
         day_offset=1, stress=3, mood='normal', sleep='Orta'),
]


# --- "Uçuşta" kayıtlar: analiz edilmez, durum makinesini sergiler --------------
# import hattı her kaydı COMPLETED yapar; PENDING/PROCESSING/ERROR durumlarını
# göstermek için bunları doğrudan ORM ile yazıyoruz (analiz yok).
_INFLIGHT_ENTRIES: List[Dict[str, Any]] = [
    {'patient_key': 'mert.korkmaz', 'status': DiaryEntry.STATUS_PENDING, 'day_offset': 0,
     'text': 'Yeni bir günlük kaydı bıraktım, henüz işlenmedi.',
     'stress': 4, 'mood': 'normal', 'sleep': 'Orta'},
    {'patient_key': 'gokhan.yilmaz', 'status': DiaryEntry.STATUS_PROCESSING, 'day_offset': 0,
     'text': 'Ses kaydım şu an analiz ediliyor.',
     'stress': 5, 'mood': 'normal', 'sleep': 'Orta'},
    {'patient_key': 'kaan.ozcan', 'status': DiaryEntry.STATUS_ERROR, 'day_offset': 0,
     'text': 'Bu kaydın analizi bir hatayla sonuçlandı (demo).',
     'stress': 5, 'mood': 'normal', 'sleep': 'Orta'},
]


# --- Aktif kayıt hatırlatma programları (FR-10 demo'su) ------------------------
_SCHEDULES: List[Dict[str, Any]] = [
    {'patient_key': 'demo.danisan', 'frequency_kind': PatientSchedule.KIND_DAILY,
     'frequency_value': 1, 'reminder_hour': _dt.time(9, 0)},
    {'patient_key': 'hizir.acil', 'frequency_kind': PatientSchedule.KIND_EVERY_N_DAYS,
     'frequency_value': 2, 'reminder_hour': _dt.time(20, 0)},
]


def _seed_inflight_entries() -> int:
    created = 0
    for spec in _INFLIGHT_ENTRIES:
        patient = Patient.objects.select_related('doctor').filter(username=spec['patient_key']).first()
        if patient is None:
            logger.info('Inflight entry skipped; patient missing: %s', spec['patient_key'])
            continue
        ts = _BASE_TS - spec['day_offset'] * _DAY
        entry_id = stable_id('diary', f"inflight|{spec['patient_key']}|{spec['status']}")
        _, is_created = DiaryEntry.objects.update_or_create(
            id=entry_id,
            defaults={
                'patient': patient,
                'doctor': patient.doctor,
                'patient_key': patient.username,
                'patient_name': patient.full_name,
                'doctor_name': patient.doctor.full_name if patient.doctor else '',
                'transcript_text': spec['text'],
                'status': spec['status'],
                'event_timestamp': ts,
                'created_at': dt_from_ts(ts),
                'stress': spec['stress'],
                'mood': spec['mood'],
                'sleep': spec['sleep'],
            },
        )
        created += int(is_created)
    return created


def _seed_schedules() -> int:
    created = 0
    for spec in _SCHEDULES:
        patient = Patient.objects.select_related('doctor').filter(username=spec['patient_key']).first()
        if patient is None:
            logger.info('Schedule skipped; patient missing: %s', spec['patient_key'])
            continue
        created_by = patient.doctor.user if patient.doctor else None
        _, is_created = PatientSchedule.objects.update_or_create(
            patient=patient,
            defaults={
                'id': stable_id('schedule', patient.id),
                'created_by': created_by,
                'frequency_kind': spec['frequency_kind'],
                'frequency_value': spec['frequency_value'],
                'reminder_hour': spec['reminder_hour'],
                'active': True,
            },
        )
        created += int(is_created)
    return created


def seed_demo_dataset(*, only_if_empty: bool = False) -> Dict[str, Any]:
    """Tüm demo verisini yazar. Idempotent — tekrar çalıştırmak güvenli.

    `only_if_empty=True`: ilgili tablo doluysa o bölümü atlar (canlı veriyi
    ezme). Demo entrypoint bunu False ile çağırır (stable_id zaten korur).
    """
    summary: Dict[str, Any] = {}

    if only_if_empty and Doctor.objects.exists():
        summary['doctors'] = {'created': 0, 'updated': 0, 'skipped': True}
    else:
        summary['doctors'] = upsert_doctor_rows(DEMO_DOCTORS)

    if only_if_empty and Patient.objects.exists():
        summary['patients'] = {'created': 0, 'updated': 0, 'skipped': True}
    else:
        summary['patients'] = upsert_patient_rows(DEMO_PATIENTS)

    if only_if_empty and DiaryEntry.objects.exists():
        summary['diary_entries'] = {'created': 0, 'updated': 0, 'skipped': True}
        summary['inflight_entries'] = 0
    else:
        # Düz kayıt listesi doğrudan import edilir (her dict patient_key taşır);
        # run_analysis=True senkron analiz → AnalysisResult + RISK_ALERT bildirimi.
        summary['diary_entries'] = import_daily_record_payloads(DEMO_DAILY_RECORDS, run_analysis=True)
        summary['inflight_entries'] = _seed_inflight_entries()

    # Schedule'lar her zaman idempotent upsert (OneToOne + stable_id).
    summary['schedules'] = _seed_schedules()

    logger.info('Demo dataset seeded: %s', summary)
    return summary
