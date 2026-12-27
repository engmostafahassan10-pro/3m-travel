# -*- coding: utf-8 -*-
"""سعر الريال السعودي مقابل الجنيه المصري.

بيتجاب من مصدر خارجي (سعر السوق الحالي) وبيتخزن في الإعدادات، وبيتحدث لوحده
كل ١٢ ساعة أول ما يفتح أي حد التطبيق — من غير ما حد يطلب. لو المصدر وقع،
التطبيق بيفضل شغال بالسعر المحفوظ آخر مرة.
"""
from __future__ import annotations

import json
import threading
import urllib.request
from datetime import datetime, timedelta

import tzutil as tz

REFRESH_HOURS = 12
MIN_RATE = 5.0      # أوسع مدى معقول: ١ ريال بين ٥ و٤٠ جنيه
MAX_RATE = 40.0

SOURCES = (
    ("open.er-api.com", "https://open.er-api.com/v6/latest/EGP", ("rates", "SAR")),
    ("currency-api", "https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@latest/v1/currencies/egp.json", ("egp", "sar")),
)

_lock = threading.Lock()
_running = False


def _get_json(url: str, timeout: int = 8):
    req = urllib.request.Request(url, headers={"User-Agent": "3M-Travel/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_sar_rate():
    """يرجع (سعر الريال بالجنيه, اسم المصدر) أو (None, None) لو كل المصادر وقعت."""
    for name, url, path in SOURCES:
        try:
            data = _get_json(url)
            value = data
            for key in path:
                value = value[key]
            rate = 1.0 / float(value)          # السعر = كام جنيه للريال الواحد
            if MIN_RATE <= rate <= MAX_RATE:
                return round(rate, 2), name
        except Exception:
            continue
    return None, None


def _stale(last_at: str) -> bool:
    if not last_at:
        return True
    try:
        return tz.now() - datetime.fromisoformat(str(last_at)) > timedelta(hours=REFRESH_HOURS)
    except Exception:
        return True


def _save(conn, rate: float, source: str) -> None:
    now = tz.now().isoformat(timespec="seconds")
    with conn:
        for key, value in (("sar_rate", rate), ("sar_rate_at", now), ("sar_rate_src", source)):
            conn.execute(
                "INSERT INTO settings(key, value) VALUES (?,?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, str(value)),
            )


def _worker() -> None:
    """بيفتح اتصال لوحده — اتصال الطلب بيقفل بعد ما الصفحة ترد."""
    global _running
    try:
        import db as dbm
        conn = dbm.connect()
        try:
            rate, source = fetch_sar_rate()
            if rate:
                _save(conn, rate, source)
        finally:
            conn.close()
    except Exception:
        pass
    finally:
        with _lock:
            _running = False


def maybe_refresh(conn, force: bool = False) -> None:
    """بيتأكد إن السعر محدّث، ولو قديم بيجيبه في الخلفية عشان الصفحة ماتستناش."""
    global _running
    try:
        row = conn.execute("SELECT value FROM settings WHERE key='sar_rate_at'").fetchone()
        last_at = row["value"] if row else ""
        if not force and not _stale(last_at):
            return
        with _lock:
            if _running:
                return
            _running = True
        threading.Thread(target=_worker, daemon=True).start()
    except Exception:
        pass
