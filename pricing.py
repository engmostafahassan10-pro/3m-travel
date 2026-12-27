# -*- coding: utf-8 -*-
"""حساب أسعار الحجز والمقدم والمتبقي."""
from __future__ import annotations

from datetime import date, timedelta

import tzutil as tz

OCCUPANCY = {
    "double": ("ثنائي", "price_double"),
    "triple": ("ثلاثي", "price_triple"),
    "quad": ("رباعي", "price_quad"),
}

STATUS_NEW = "جديد"
STATUS_DEPOSIT = "مقدم مدفوع"
STATUS_PAID = "مسدد"
STATUS_CANCELLED = "ملغي"


def unit_price(program, occupancy: str) -> int:
    _, field = OCCUPANCY.get(occupancy, OCCUPANCY["double"])
    return int(program[field] or 0)


def calculate(program, occupancy, travelers, children, infants, tickets,
              visit_discount, settings, extras=None) -> dict:
    """يرجع تفصيل الحساب كاملاً.

    extras = أسعار الطفل والرضيع والتذكرة الخاصة ببوستر البرنامج
    ({"child":..,"infant":..,"ticket":..}). لو اتبعتت، هي اللي بتحسب،
    واللي مش موجود فيها بيتساب صفر — مش بنخترع سعر من إعدادات عامة.
    لو مفيش extras خالص (برنامج من غير بوستر معروف) بنرجع للإعدادات العامة.
    """
    travelers = max(1, int(travelers or 1))
    children = max(0, int(children or 0))
    infants = max(0, int(infants or 0))
    tickets = max(0, int(tickets or 0))

    unit = unit_price(program, occupancy)
    base = unit * travelers

    missing = []
    if extras is None:
        child_price = int(settings.get("price_child_no_bed") or 0)
        infant_price = int(settings.get("price_infant") or 0)
        ticket_price = int(settings.get("price_ticket") or 0)
    else:
        def _pick(key):
            val = extras.get(key)
            if val is None or val == "":
                missing.append(key)
                return 0
            return int(val)
        child_price = _pick("child")
        infant_price = _pick("infant")
        ticket_price = _pick("ticket")
    discount_value = int(settings.get("visit_discount") or 0) if visit_discount else 0

    children_total = children * child_price
    infants_total = infants * infant_price
    tickets_total = tickets * ticket_price

    extras = children_total + infants_total + tickets_total - discount_value
    total = max(0, base + extras)

    pct = int(settings.get("deposit_percent") or 60)
    deposit = int(round(total * pct / 100.0 / 50.0)) * 50
    if deposit > total:
        deposit = total

    return {
        "occupancy": occupancy,
        "occupancy_label": OCCUPANCY.get(occupancy, OCCUPANCY["double"])[0],
        "unit_price": unit,
        "travelers": travelers,
        "base": base,
        "children": children,
        "child_price": child_price,
        "children_total": children_total,
        "infants": infants,
        "infant_price": infant_price,
        "infants_total": infants_total,
        "tickets": tickets,
        "ticket_price": ticket_price,
        "tickets_total": tickets_total,
        "discount": discount_value,
        "extras_total": extras,
        "total": total,
        "deposit_percent": pct,
        "deposit_amount": deposit,
        "remaining_after_deposit": total - deposit,
        "missing_prices": missing,
        "season": (extras or {}).get("season", "") if isinstance(extras, dict) else "",
        "ticket_route": (extras or {}).get("ticket_route", "") if isinstance(extras, dict) else "",
    }


def status_for(total: int, paid: int, current: str | None = None) -> str:
    if current == STATUS_CANCELLED:
        return STATUS_CANCELLED
    if paid <= 0:
        return STATUS_NEW
    if paid >= total:
        return STATUS_PAID
    return STATUS_DEPOSIT


def default_due_date(booking_date: str | None = None, days: int = 14) -> str:
    if booking_date:
        try:
            y, m, d = [int(x) for x in booking_date.split("-")]
            return (date(y, m, d) + timedelta(days=days)).isoformat()
        except Exception:
            pass
    return (tz.today() + timedelta(days=days)).isoformat()


def money(value) -> str:
    try:
        return f"{int(round(float(value))):,}"
    except (TypeError, ValueError):
        return "0"
