"""أوقات المكتب بتوقيت القاهرة (Africa/Cairo) — كل وقت بيتخزن وبيتعرض بالتوقيت المحلي."""
from datetime import datetime, timedelta

try:
    from zoneinfo import ZoneInfo
    _CAIRO = ZoneInfo("Africa/Cairo")
except Exception:  # لو مفيش tzdata على السيرفر
    _CAIRO = None

# فرق التوقيت الثابت لو مكتبة المناطق الزمنية مش متاحة (مصر: +2 شتاءً، +3 صيفاً)
_FALLBACK_HOURS = 2


def now():
    """الوقت الحالي بتوقيت القاهرة، من غير منطقة زمنية (naive) زي باقي التواريخ في التطبيق."""
    if _CAIRO is not None:
        return datetime.now(_CAIRO).replace(tzinfo=None)
    return datetime.now() + timedelta(hours=_FALLBACK_HOURS)


def today():
    return now().date()


def iso():
    return now().isoformat(timespec="seconds")


def offset_now():
    """فرق القاهرة عن UTC دلوقتي كـ timedelta (لتحويل البيانات القديمة)."""
    if _CAIRO is not None:
        return datetime.now(_CAIRO).utcoffset() or timedelta(hours=_FALLBACK_HOURS)
    return timedelta(hours=_FALLBACK_HOURS)
