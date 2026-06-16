from __future__ import annotations

import hashlib
import re
import time
from datetime import datetime, timezone as dt_timezone
from typing import Any

from django.utils import timezone


def stable_id(prefix: str, raw: str) -> str:
    return f"{prefix}_{hashlib.sha1((raw or '').encode('utf-8')).hexdigest()[:10]}"


def unix_ts(value: Any | None = None) -> int:
    if value is None:
        return int(time.time())
    if isinstance(value, datetime):
        dt = value
        if timezone.is_naive(dt):
            dt = timezone.make_aware(dt, timezone.get_current_timezone())
        return int(dt.timestamp())
    if isinstance(value, (int, float)):
        return int(value)
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return int(time.time())
        try:
            return int(float(stripped))
        except (TypeError, ValueError):
            return int(time.time())
    return int(time.time())


def dt_from_ts(value: Any | None = None) -> datetime:
    return datetime.fromtimestamp(unix_ts(value), tz=dt_timezone.utc)


def ts_iso(value: Any | None = None) -> str:
    dt = dt_from_ts(value)
    return timezone.localtime(dt).strftime('%Y-%m-%d %H:%M:%S')


def dt_iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    dt = value
    if timezone.is_naive(dt):
        dt = timezone.make_aware(dt, timezone.get_current_timezone())
    return timezone.localtime(dt).strftime('%Y-%m-%d %H:%M:%S')


def slugify_username(value: str) -> str:
    base = re.sub(r'[^a-z0-9]+', '.', (value or '').strip().lower()).strip('.')
    return base or 'demo.user'
