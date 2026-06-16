from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Tuple

from backend_data.models import DiaryEntry, Doctor, Patient
from backend_data.utils import stable_id, unix_ts
from clinicui.backend_core.storage import import_daily_record_payloads, upsert_doctor_rows, upsert_patient_rows

logger = logging.getLogger('backend_data.demo_sources')

DEFAULT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_HEKIM_FILE = DEFAULT_ROOT / 'Hekim.txt'
DEFAULT_DANISAN_FILE = DEFAULT_ROOT / 'Danisan.txt'
DEFAULT_DAILY_RECORDS_FILE = DEFAULT_ROOT / 'daily_records.json'


def _resolve_path(path_like: str | None, default_path: Path) -> Path:
    if path_like:
        return Path(path_like)
    return default_path


def read_jsonl_rows(path_like: str | None, *, label: str) -> Tuple[List[Dict[str, Any]], int]:
    path = _resolve_path(path_like, DEFAULT_ROOT / f'{label}.txt')
    rows: List[Dict[str, Any]] = []
    malformed = 0
    if not path.exists():
        logger.info('%s source file not found: %s', label, path)
        return rows, malformed

    with path.open('r', encoding='utf-8') as handle:
        for line_number, line in enumerate(handle, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                payload = json.loads(stripped)
            except json.JSONDecodeError as exc:
                malformed += 1
                logger.warning('Malformed %s line %s in %s: %s', label, line_number, path, exc)
                continue
            if not isinstance(payload, dict):
                malformed += 1
                logger.warning('Skipping non-object %s line %s in %s', label, line_number, path)
                continue
            rows.append(payload)
    return rows, malformed


def load_daily_records_source(path_like: str | None) -> Tuple[Dict[str, Any], int]:
    path = _resolve_path(path_like, DEFAULT_DAILY_RECORDS_FILE)
    if not path.exists():
        logger.info('Daily records source file not found: %s', path)
        return {}, 0
    try:
        with path.open('r', encoding='utf-8') as handle:
            payload = json.load(handle)
    except json.JSONDecodeError as exc:
        logger.warning('Malformed daily records JSON in %s: %s', path, exc)
        return {}, 1
    if not isinstance(payload, dict):
        logger.warning('Daily records root must be an object: %s', path)
        return {}, 1
    return payload, 0


def _daily_key(payload: Dict[str, Any], fallback_key: str = '') -> str:
    patient_key = str(payload.get('patient_key') or fallback_key or '').strip()
    timestamp = unix_ts(payload.get('timestamp'))
    record_text = str(payload.get('record_text') or '').strip()
    return stable_id('diary', f"{patient_key}|{timestamp}|{record_text}")


def extract_daily_record_payloads(data: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], int]:
    seen: set[str] = set()
    payloads: List[Dict[str, Any]] = []
    malformed = 0

    weekly = data.get('weekly', {})
    if weekly and not isinstance(weekly, dict):
        logger.warning('daily_records.json weekly field must be an object')
        malformed += 1
        weekly = {}

    for patient_key, rows in weekly.items():
        if not isinstance(rows, list):
            malformed += 1
            logger.warning('Skipping weekly payload for %s because it is not a list', patient_key)
            continue
        for index, row in enumerate(rows, start=1):
            if not isinstance(row, dict):
                malformed += 1
                logger.warning('Skipping non-object weekly payload for %s at index %s', patient_key, index)
                continue
            payload = dict(row)
            payload.setdefault('patient_key', patient_key)
            key = _daily_key(payload, patient_key)
            if key in seen:
                continue
            seen.add(key)
            payloads.append(payload)

    for patient_key, row in data.items():
        if patient_key == 'weekly':
            continue
        if not isinstance(row, dict):
            malformed += 1
            logger.warning('Skipping non-object latest payload for key %s', patient_key)
            continue
        payload = dict(row)
        payload.setdefault('patient_key', patient_key)
        key = _daily_key(payload, patient_key)
        if key in seen:
            continue
        seen.add(key)
        payloads.append(payload)

    payloads.sort(key=lambda item: unix_ts(item.get('timestamp')))
    return payloads, malformed


def seed_demo_sources(
    *,
    hekim_file: str | None = None,
    danisan_file: str | None = None,
    daily_records_file: str | None = None,
    only_if_empty: bool = False,
) -> Dict[str, Any]:
    hekim_path = _resolve_path(hekim_file, DEFAULT_HEKIM_FILE)
    danisan_path = _resolve_path(danisan_file, DEFAULT_DANISAN_FILE)
    daily_path = _resolve_path(daily_records_file, DEFAULT_DAILY_RECORDS_FILE)

    summary: Dict[str, Any] = {
        'doctors': {'created': 0, 'updated': 0, 'malformed': 0, 'skipped': False},
        'patients': {'created': 0, 'updated': 0, 'malformed': 0, 'skipped': False},
        'diary_entries': {
            'created': 0,
            'updated': 0,
            'analyses_created': 0,
            'notifications_created': 0,
            'malformed': 0,
            'skipped': False,
        },
    }

    if only_if_empty and Doctor.objects.exists():
        summary['doctors']['skipped'] = True
    else:
        doctor_rows, malformed = read_jsonl_rows(str(hekim_path), label='doctor')
        summary['doctors']['malformed'] = malformed
        summary['doctors'].update(upsert_doctor_rows(doctor_rows))

    if only_if_empty and Patient.objects.exists():
        summary['patients']['skipped'] = True
    else:
        patient_rows, malformed = read_jsonl_rows(str(danisan_path), label='patient')
        summary['patients']['malformed'] = malformed
        summary['patients'].update(upsert_patient_rows(patient_rows))

    if only_if_empty and DiaryEntry.objects.exists():
        summary['diary_entries']['skipped'] = True
    else:
        daily_payload, malformed = load_daily_records_source(str(daily_path))
        daily_rows, extracted_malformed = extract_daily_record_payloads(daily_payload)
        summary['diary_entries']['malformed'] = malformed + extracted_malformed
        summary['diary_entries'].update(import_daily_record_payloads(daily_rows))

    logger.info(
        'Demo seed summary: doctors=%s patients=%s diary_entries=%s',
        summary['doctors'],
        summary['patients'],
        summary['diary_entries'],
    )
    return summary
