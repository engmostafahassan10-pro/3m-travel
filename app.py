# -*- coding: utf-8 -*-
"""مكتب 3M للسياحة — تطبيق إدارة الحجوزات والبرامج والبوسترات.

التشغيل:  python app.py
"""
from __future__ import annotations

import hashlib
import hmac
import io
import json
import os
import glob
import secrets
import shutil
import sqlite3
import tempfile
import threading
import time
import webbrowser
import zipfile
from contextlib import closing
from datetime import date, datetime, timedelta

import tzutil as tz
from urllib.parse import quote

from functools import wraps

from flask import (Flask, abort, flash, g, jsonify, redirect, render_template, request,
                   session, send_file, send_from_directory, url_for)

import backup as backupmod
import db as dbm
import documents as docmod
import pdf_docs
import poster as postermod
import pricing
import rates

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(BASE_DIR, "out")
os.makedirs(OUT_DIR, exist_ok=True)

app = Flask(__name__)

ASSET_VERSION = "20261229-21"   # بيتغير مع كل نشر عشان الكاش يتبطل
APP_VERSION = "1.1.0"           # رقم الإصدار اللي بيشوفه العميل جوه التطبيق


@app.context_processor
def _inject_asset_version():
    return {"asset_v": ASSET_VERSION, "app_version": APP_VERSION,
            "app_build": ASSET_VERSION}
app.config["JSON_AS_ASCII"] = False

# علم الصيانة: لو الملف ده موجود، الموقع بيرد بصفحة عربية «التطبيق بيتحدّث» بدل أي صفحة
MAINTENANCE_FLAG = os.path.join(dbm.DATA_DIR, "maintenance.flag")
MAINT_MAX_MINUTES = 12   # لو العلم قعد أكتر من كده، الموقع يشتغل لوحده (حماية من نسيان المسح)
# قوالب تتحدث من غير ما نعمل ريلود للسايت (الريلود بيفتح لحظة 502)
app.config["TEMPLATES_AUTO_RELOAD"] = True


def _secret_key() -> str:
    """مفتاح الجلسات: بيتولد مرة واحدة ويتخزن في data/ (خارج المستودع)."""
    path = os.path.join(dbm.DATA_DIR, "secret.key")
    try:
        os.makedirs(dbm.DATA_DIR, exist_ok=True)
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as fh:
                key = fh.read().strip()
            if len(key) >= 32:
                return key
        key = secrets.token_hex(32)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(key)
        try:
            os.chmod(path, 0o600)
        except Exception:
            pass
        return key
    except Exception:
        # مجلد غير قابل للكتابة (نادر) — مفتاح مؤقت للجلسة الحالية
        return secrets.token_hex(32)


app.secret_key = _secret_key()
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=90)


@app.before_request
def _maintenance_guard():
    """صفحة صيانة عربية وقت التحديث بدل صفحة الخطأ الإنجليزية."""
    if request.endpoint == "static":
        return None
    if os.path.exists(MAINTENANCE_FLAG):
        # أمان: لو العلم قعد أكتر من MAINT_MAX_MINUTES (نسينا نمسحه)، الموقع يرجع يشتغل لوحده
        try:
            age = time.time() - os.path.getmtime(MAINTENANCE_FLAG)
            if age > MAINT_MAX_MINUTES * 60:
                os.remove(MAINTENANCE_FLAG)
                return None
        except OSError:
            pass
        path = os.path.join(app.static_folder, "maintenance.html")
        try:
            with open(path, encoding="utf-8") as fh:
                html = fh.read()
        except OSError:
            html = "<h1>التطبيق بيتحدّث دلوقتي</h1>"
        return html, 503, {"Content-Type": "text/html; charset=utf-8",
                           "Retry-After": "30"}
    return None

@app.before_request
def _sar_rate_refresh():
    """سعر الريال بيتحدث لوحده من مصدر خارجي كل ١٢ ساعة، في الخلفية."""
    if request.endpoint == "static":
        return None
    try:
        rates.maybe_refresh(get_conn())
    except Exception:
        pass
    return None

_AR_DIGITS = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")


def ar_num(value):
    """الأرقام بالعربي مع الفاصل العربي: 72000 -> ٧٢٬٠٠٠ — والصفر بيفضل 0 عشان ما يبانش نقطة"""
    try:
        if int(value) == 0:
            return "0"
        text = "{:,}".format(int(value))
    except (TypeError, ValueError):
        text = str(value or "")
    return text.replace(",", "\u066c").translate(_AR_DIGITS)


app.jinja_env.filters["ar"] = ar_num


def ar_digits(value):
    """تحويل الأرقام لعربي من غير فواصل: '2 رمضان' -> '٢ رمضان'"""
    return str(value or "").translate(_AR_DIGITS)


app.jinja_env.filters["ard"] = ar_digits


def prog_word(count):
    """كلمة «برنامج» بصيغة الجمع الصح: ١ برنامج واحد · ٢ برنامجين · ٣–١٠ برامج · ١١+ برنامج"""
    try:
        n = int(count or 0)
    except (TypeError, ValueError):
        return "برنامج"
    if n == 1:
        return "برنامج واحد"
    if n == 2:
        return "برنامجين"
    if 3 <= n <= 10:
        return "برامج"
    return "برنامج"


app.jinja_env.filters["prog_word"] = prog_word


def wa_number(phone):
    """01008781918 -> 201008781918 (رقم واتساب دولي)"""
    digits = "".join(ch for ch in str(phone or "") if ch.isdigit())
    if not digits:
        return ""
    if digits.startswith("00"):
        digits = digits[2:]
    elif digits.startswith("0"):
        digits = "20" + digits[1:]
    return digits

dbm.init_db()


# ------------------------------------------------------------------ قاعدة البيانات
def get_conn():
    if "db" not in g:
        g.db = dbm.connect()
    return g.db


@app.teardown_appcontext
def _close_db(_exc):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def settings() -> dict:
    return dbm.get_settings(get_conn())


@app.context_processor
def inject_globals():
    try:
        conn = get_conn()
        pending_accounts = conn.execute(
            "SELECT COUNT(*) FROM accounts WHERE status='pending'").fetchone()[0]
        pending_requests = conn.execute(
            "SELECT COUNT(*) FROM booking_requests WHERE status='pending'").fetchone()[0]
    except Exception:
        pending_accounts = pending_requests = 0
    st = settings()
    return {
        "settings": st,
        "wa": wa_number(st.get("phone1")),
        "wa2": wa_number(st.get("phone2")),
        "today": tz.today().isoformat(),
        "money": pricing.money,
        "account": current_account(),
        "pending_accounts": pending_accounts,
        "pending_requests": pending_requests,
    }


# ------------------------------------------------------------------ مساعدات
def _int(value, default=0):
    try:
        return int(float(str(value).replace(",", "").strip()))
    except (TypeError, ValueError):
        return default


PROGRAM_STATUSES = ["متاح", "اكتمل العدد", "منتهي"]


def _programs(status=None):
    """كل البرامج، أو اللي بحالة معينة. status='متاح' = الظاهر للعميل."""
    q = "SELECT * FROM programs"
    params = ()
    if status:
        q += " WHERE status = ?"
        params = (status,)
    q += " ORDER BY sort_order, id"
    return get_conn().execute(q, params).fetchall()


NO_POSTER = "برامج من غير بوستر"


def _posters():
    return get_conn().execute("SELECT id, title FROM posters ORDER BY id DESC").fetchall()


def _program_sections(status=None):
    """البرامج مقسومة على البوسترات: كل برنامج في قسم واحد بس."""
    rows = _programs(status)
    posters = _posters()          # بترتيب معرض البوسترات
    known = {p["id"] for p in posters}
    groups = {}
    for r in rows:
        pid = r["poster_id"] if r["poster_id"] in known else None
        groups.setdefault(pid, []).append(r)
    sections = []
    for p in posters:
        sections.append({"poster_id": p["id"], "title": (p["title"] or "").strip(),
                         "rows": groups.pop(p["id"], [])})
    if None in groups:
        sections.append({"poster_id": 0, "title": NO_POSTER, "rows": groups.pop(None)})
    for s in sections:
        s["count"] = len(s["rows"])
    return sections


def _next_code() -> str:
    year = tz.today().year
    row = get_conn().execute(
        "SELECT COUNT(*) FROM bookings WHERE code LIKE ?", (f"3M-{year}-%",)
    ).fetchone()
    return f"3M-{year}-{row[0] + 1:04d}"


def _insert_booking(conn, customer_id, program, occupancy, breakdown, booking_date,
                    due_date, paid, notes):
    """ينشئ حجزًا فعليًا. بيتنادى من المكتب ومن الموافقة على طلب العميل."""
    code = _next_code()
    total = int(breakdown["total"])
    paid = int(paid or 0)
    remaining = max(0, total - paid)
    status = pricing.status_for(total, paid)
    cur = conn.execute(
        """INSERT INTO bookings(code, customer_id, program_id, occupancy, travelers, children,
           infants, tickets, visit_discount, unit_price, extras_total, total, deposit_percent,
           deposit_amount, paid_amount, remaining, booking_date, due_date, status, notes)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (code, customer_id, program["id"], occupancy, breakdown["travelers"],
         breakdown["children"], breakdown["infants"], breakdown["tickets"],
         1 if breakdown.get("discount") else 0, breakdown["unit_price"],
         breakdown["extras_total"], total, breakdown["deposit_percent"],
         breakdown["deposit_amount"], paid, remaining, booking_date, due_date, status,
         notes or ""))
    booking_id = cur.lastrowid
    if paid > 0:
        conn.execute(
            "INSERT INTO payments(booking_id, amount, paid_at, note) VALUES (?,?,?,?)",
            (booking_id, paid, booking_date, "دفعة عند الحجز"))
    return booking_id, code


def _booking_full(booking_id):
    return get_conn().execute(
        """SELECT b.*, c.name AS customer_name, c.phone AS customer_phone,
                  c.passport_no, c.referral, p.issue, p.level, p.days, p.itinerary,
                  p.dates_text, p.makkah_hotel, p.madinah_hotel
           FROM bookings b
           LEFT JOIN customers c ON c.id = b.customer_id
           LEFT JOIN programs p ON p.id = b.program_id
           WHERE b.id = ?""", (booking_id,)
    ).fetchone()


def _recalc_booking(conn, booking_id):
    """إعادة حساب المدفوع والمتبقي والحالة من جدول الدفعات."""
    b = conn.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)).fetchone()
    if not b:
        return
    paid = conn.execute(
        "SELECT COALESCE(SUM(amount),0) FROM payments WHERE booking_id = ?", (booking_id,)
    ).fetchone()[0]
    total = int(b["total"] or 0)
    remaining = max(0, total - int(paid))
    status = pricing.status_for(total, int(paid), b["status"])
    conn.execute(
        "UPDATE bookings SET paid_amount=?, remaining=?, status=? WHERE id=?",
        (int(paid), remaining, status, booking_id),
    )


# ------------------------------------------------------------------ حسابات العملاء
_AR2EN = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
PIN_ATTEMPTS = 5
PIN_LOCK_MINUTES = 5


def norm_phone(raw) -> str:
    """رقم مصري موحّد: 01008781918 (من +20 أو 0020 أو مسافات)."""
    d = "".join(ch for ch in str(raw or "").translate(_AR2EN) if ch.isdigit())
    if d.startswith("00"):
        d = d[2:]
    if d.startswith("20") and len(d) >= 11:
        d = "0" + d[2:]
    if d.startswith("1") and len(d) == 10:
        d = "0" + d
    return d


def norm_email(email: str) -> str:
    """توحيد الإيميل: حروف صغيرة ومن غير مسافات."""
    return (email or "").strip().lower()


def hash_pwd(pwd: str) -> str:
    """نفس تشفير الـPIN (pbkdf2) — الباسورد عمره ما بيتخزن نص."""
    return hash_pin(pwd)


def verify_pwd(pwd: str, stored: str) -> bool:
    return verify_pin(pwd, stored)


def hash_pin(pin: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", str(pin).encode("utf-8"), salt, 120_000)
    return f"pbkdf2$120000${salt.hex()}${dk.hex()}"


def verify_pin(pin: str, stored: str) -> bool:
    try:
        _algo, iters, salt_hex, hash_hex = str(stored).split("$")
        dk = hashlib.pbkdf2_hmac("sha256", str(pin).encode("utf-8"),
                                 bytes.fromhex(salt_hex), int(iters))
        return hmac.compare_digest(dk.hex(), hash_hex)
    except Exception:
        return False


def is_hashed(value: str) -> bool:
    """هل القيمة متخزنة كهاش pbkdf2 ولا نص قديم؟"""
    return str(value or "").strip().startswith("pbkdf2$")


def check_secret(typed: str, stored: str) -> bool:
    """مقارنة قيمة مكتوبة بمخزّنة: هاش pbkdf2 أو نص قديم (للتوافق مع أي بيانات قديمة)."""
    stored = (stored or "").strip()
    if not stored:
        return False
    if is_hashed(stored):
        return verify_pin(typed, stored)
    return hmac.compare_digest(str(typed or "").strip(), stored)


_PIN_MIGRATED = {"done": False}


def migrate_office_pin(force: bool = False) -> None:
    """ترحيل لمرة واحدة: لو الرقم السري للمكتب متخزن نص عادي، نخزّنه هاش.

    الرقم نفسه ما بيتغيّرش — بنهاش نفس القيمة، فالدخول بيه بيفضل شغال.
    لو أي حاجة فشلت بنسيب القيمة القديمة زي ما هي (الباب مايتقفلش).
    """
    if _PIN_MIGRATED["done"] and not force:
        return
    try:
        st = settings()
        cur = (st.get("office_pin") or "").strip()
        if cur and not is_hashed(cur):
            dbm.save_settings(get_conn(), {"office_pin": hash_pin(cur)})
        rec = (st.get("office_recovery_hash") or "").strip()
        if rec and not is_hashed(rec):
            dbm.save_settings(get_conn(), {"office_recovery_hash": hash_pin(rec)})
        _PIN_MIGRATED["done"] = True
    except Exception:
        _PIN_MIGRATED["done"] = False


def current_account():
    acc_id = session.get("account_id")
    if not acc_id:
        return None
    return get_conn().execute("SELECT * FROM accounts WHERE id=?", (acc_id,)).fetchone()


def _signin(account_id: int) -> None:
    """جلسة دائمة (٩٠ يوم) مربوطة بالحساب — العميل يفضل داخل لحد ما يعمل خروج."""
    session.clear()
    session.permanent = True
    session["account_id"] = int(account_id)
    session["login_at"] = tz.now().isoformat(timespec="seconds")


def account_required(view=None, allow_pending=False):
    """حساب العميل لازم يكون مسجل وداخل.

    allow_pending=True: الحساب اللي لسه تحت مراجعة المكتب يدخل برضه — بيشوف
    البرامج وبيبعت طلبات حجز، بس مفيش حجوزات فعلية غير لما المكتب يوافق.
    """
    def deco(v):
        @wraps(v)
        def inner(*args, **kwargs):
            acc = current_account()
            if not acc:
                return redirect(url_for("client_login", next=request.path))
            if acc["status"] == "suspended":
                session.clear()
                flash("الحساب موقوف. كلّم المكتب لو في حاجة.", "err")
                return redirect(url_for("client_login"))
            if acc["status"] == "pending" and not allow_pending:
                return redirect(url_for("client"))
            g.account = acc
            return v(*args, **kwargs)
        return inner
    return deco(view) if view is not None else deco


def _account_bookings(acc):
    """حجوزات العميل صاحب الحساب فقط."""
    if not acc["customer_id"]:
        return []
    return get_conn().execute(
        """SELECT b.*, p.level, p.days, p.dates_text, p.itinerary
           FROM bookings b LEFT JOIN programs p ON p.id = b.program_id
           WHERE b.customer_id = ? ORDER BY b.id DESC""", (acc["customer_id"],)).fetchall()


def _account_requests(acc):
    return get_conn().execute(
        """SELECT r.*, p.level, p.days, p.dates_text, p.price_double, p.price_triple, p.price_quad,
                  p.poster_id, p.itinerary
           FROM booking_requests r JOIN programs p ON p.id = r.program_id
           WHERE r.account_id = ? ORDER BY r.id DESC""", (acc["id"],)).fetchall()


def _request_estimate(r, st=None):
    """تقدير الإجمالي والمقدم لطلب (من غير بيانات دفع)."""
    keys = r.keys() if hasattr(r, "keys") else []
    program = {k: (r[k] if k in keys else 0)
               for k in ("price_double", "price_triple", "price_quad", "poster_id",
                         "dates_text", "itinerary")}
    return pricing.calculate(program, r["occupancy"], r["travelers"], r["children"],
                             r["infants"], 0, False, st or settings(), program_extras(program))


# ------------------------------------------------------------------ الرئيسية

MONTHS_AR = ["يناير","فبراير","مارس","أبريل","مايو","يونيو","يوليو","أغسطس","سبتمبر","أكتوبر","نوفمبر","ديسمبر"]

def month_label(m):
    try:
        y, mm = m.split("-")
        return f"{MONTHS_AR[int(mm)-1]} {y}"
    except Exception:
        return m

@app.route("/")
def dashboard():
    conn = get_conn()
    month = tz.today().strftime("%Y-%m")
    stats = {
        "customers": conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0],
        "bookings": conn.execute("SELECT COUNT(*) FROM bookings").fetchone()[0],
        "month_count": conn.execute(
            "SELECT COUNT(*) FROM bookings WHERE substr(booking_date,1,7)=?", (month,)
        ).fetchone()[0],
        "month_total": conn.execute(
            "SELECT COALESCE(SUM(total),0) FROM bookings "
            "WHERE substr(booking_date,1,7)=? AND status!='ملغي'", (month,)
        ).fetchone()[0],
        "collected": conn.execute(
            "SELECT COALESCE(SUM(paid_amount),0) FROM bookings WHERE status!='ملغي'"
        ).fetchone()[0],
        "outstanding": conn.execute(
            "SELECT COALESCE(SUM(remaining),0) FROM bookings WHERE status!='ملغي'"
        ).fetchone()[0],
        "programs": conn.execute(
            "SELECT COUNT(*) FROM programs WHERE active=1"
        ).fetchone()[0],
    }
    recent = conn.execute(
        """SELECT b.*, c.name AS customer_name, p.level, p.days
           FROM bookings b LEFT JOIN customers c ON c.id=b.customer_id
           LEFT JOIN programs p ON p.id=b.program_id
           ORDER BY b.id DESC LIMIT 6"""
    ).fetchall()
    due = conn.execute(
        """SELECT b.*, c.name AS customer_name FROM bookings b
           LEFT JOIN customers c ON c.id=b.customer_id
           WHERE b.remaining > 0 AND b.status != 'ملغي'
           ORDER BY b.due_date LIMIT 5"""
    ).fetchall()
    pending = {
        "accounts": conn.execute(
            "SELECT COUNT(*) FROM accounts WHERE status='pending'").fetchone()[0],
        "requests": conn.execute(
            "SELECT COUNT(*) FROM booking_requests WHERE status='pending'").fetchone()[0],
    }
    empty_marks = {
        "accounts": conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0],
        "payments": conn.execute("SELECT COUNT(*) FROM payments").fetchone()[0],
    }
    # قاعدة البيانات بتبان فاضية في حالتين: مفيش عملاء ولا برامج، أو مفيش أي بيانات حقيقية خالص
    db_empty = (stats["customers"] == 0 and stats["programs"] == 0) or (
        stats["customers"] == 0 and stats["bookings"] == 0
        and empty_marks["accounts"] == 0 and empty_marks["payments"] == 0)
    return render_template("dashboard.html", stats=stats, recent=recent, due=due, pending=pending,
                           db_empty=db_empty, lan=lan_url(),
                           qr_ready=os.path.exists(os.path.join(BASE_DIR, "static", "img", "lan-qr.png")),
                           active="home")


# ------------------------------------------------------------------ العملاء
@app.route("/customers")
def customers():
    q = (request.args.get("q") or "").strip()
    conn = get_conn()
    if q:
        rows = conn.execute(
            """SELECT c.*, (SELECT COUNT(*) FROM bookings b WHERE b.customer_id=c.id) AS bookings,
                      (SELECT COALESCE(SUM(b.total),0) FROM bookings b WHERE b.customer_id=c.id) AS total
               FROM customers c
               WHERE c.name LIKE ? OR c.phone LIKE ? OR c.passport_no LIKE ?
               ORDER BY c.id DESC""", (f"%{q}%", f"%{q}%", f"%{q}%")
        ).fetchall()
    else:
        rows = conn.execute(
            """SELECT c.*, (SELECT COUNT(*) FROM bookings b WHERE b.customer_id=c.id) AS bookings,
                      (SELECT COALESCE(SUM(b.total),0) FROM bookings b WHERE b.customer_id=c.id) AS total
               FROM customers c ORDER BY c.id DESC"""
        ).fetchall()
    return render_template("customers.html", rows=rows, q=q, active="customers")


@app.route("/customers/new", methods=["GET", "POST"])
def customer_new():
    if request.method == "POST":
        conn = get_conn()
        with conn:
            cur = conn.execute(
                "INSERT INTO customers(name, phone, passport_no, referral, notes) VALUES (?,?,?,?,?)",
                (request.form.get("name", "").strip(), request.form.get("phone", "").strip(),
                 request.form.get("passport_no", "").strip(), request.form.get("referral", "").strip(),
                 request.form.get("notes", "").strip()),
            )
        flash("تم إضافة العميل", "ok")
        nxt = request.form.get("next")
        if nxt == "booking":
            return redirect(url_for("booking_new", customer_id=cur.lastrowid))
        return redirect(url_for("customers"))
    return render_template("customer_form.html", row=None, active="customers")


@app.route("/customers/<int:cid>/edit", methods=["GET", "POST"])
def customer_edit(cid):
    conn = get_conn()
    row = conn.execute("SELECT * FROM customers WHERE id=?", (cid,)).fetchone()
    if not row:
        return redirect(url_for("customers"))
    if request.method == "POST":
        with conn:
            conn.execute(
                "UPDATE customers SET name=?, phone=?, passport_no=?, referral=?, notes=? WHERE id=?",
                (request.form.get("name", "").strip(), request.form.get("phone", "").strip(),
                 request.form.get("passport_no", "").strip(), request.form.get("referral", "").strip(),
                 request.form.get("notes", "").strip(), cid),
            )
        flash("تم تحديث بيانات العميل", "ok")
        return redirect(url_for("customer_view", cid=cid))
    return render_template("customer_form.html", row=row, active="customers")


@app.route("/customers/<int:cid>")
def customer_view(cid):
    conn = get_conn()
    row = conn.execute("SELECT * FROM customers WHERE id=?", (cid,)).fetchone()
    if not row:
        return redirect(url_for("customers"))
    bookings = conn.execute(
        """SELECT b.*, p.level, p.days, p.issue FROM bookings b
           LEFT JOIN programs p ON p.id=b.program_id
           WHERE b.customer_id=? ORDER BY b.id DESC""", (cid,)
    ).fetchall()
    totals = {
        "total": sum(int(b["total"] or 0) for b in bookings),
        "paid": sum(int(b["paid_amount"] or 0) for b in bookings),
        "remaining": sum(int(b["remaining"] or 0) for b in bookings),
    }
    return render_template("customer_view.html", row=row, bookings=bookings,
                           totals=totals, active="customers")


# ------------------------------------------------------------------ البرامج
@app.route("/programs")
def programs():
    rows = _programs()
    issues = sorted({r["issue"] for r in rows})
    counts = {
        "available": sum(1 for r in rows if r["status"] == "متاح"),
        "full": sum(1 for r in rows if r["status"] == "اكتمل العدد"),
        "ended": sum(1 for r in rows if r["status"] == "منتهي"),
    }
    return render_template("programs.html", rows=rows, issues=issues, counts=counts,
                           sections=_program_sections(), active="programs")


@app.route("/programs/poster/<int:pid>")
def programs_poster(pid):
    poster = _poster_row(pid) if pid else None
    if pid and not poster:
        abort(404)
    rows = [r for r in _programs() if (r["poster_id"] or 0) == pid]
    available = sum(1 for r in rows if r["status"] == "متاح")
    return render_template("programs_poster.html", poster=poster,
                           title=(poster["title"] if poster else NO_POSTER),
                           rows=rows, available=available, active="programs")


@app.route("/programs/new", methods=["GET", "POST"])
@app.route("/programs/<int:pid>/edit", methods=["GET", "POST"])
def program_form(pid=None):
    conn = get_conn()
    row = conn.execute("SELECT * FROM programs WHERE id=?", (pid,)).fetchone() if pid else None
    if pid and not row:
        abort(404)
    if request.method == "POST":
        f = request.form
        status = (f.get("status") or "متاح").strip()
        if status not in PROGRAM_STATUSES:
            status = "متاح"
        if not f.get("level", "").strip():
            flash("اكتب اسم المستوى (اقتصادي / اقتصادي مميز)", "err")
            return render_template("program_form.html", row=row, statuses=PROGRAM_STATUSES,
                                   posters=_posters(), active="programs")
        poster_id = _int(f.get("poster_id"), 0) or None
        values = (
            f.get("issue", "الإصدار السابع").strip(), f.get("level", "").strip(),
            _int(f.get("days")), f.get("itinerary", "").strip(), f.get("dates_text", "").strip(),
            f.get("makkah_hotel", "").strip(), f.get("madinah_hotel", "").strip(),
            _int(f.get("price_double")), _int(f.get("price_triple")), _int(f.get("price_quad")),
            _int(f.get("sort_order"), 99), poster_id, 1 if status == "متاح" else 0, status,
        )
        with conn:
            if pid:
                conn.execute(
                    """UPDATE programs SET issue=?, level=?, days=?, itinerary=?, dates_text=?,
                       makkah_hotel=?, madinah_hotel=?, price_double=?, price_triple=?,
                       price_quad=?, sort_order=?, poster_id=?, active=?, status=? WHERE id=?""",
                    (*values, pid))
            else:
                conn.execute(
                    """INSERT INTO programs(issue, level, days, itinerary, dates_text, makkah_hotel,
                       madinah_hotel, price_double, price_triple, price_quad, sort_order,
                       poster_id, active, status)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", values)
        if status == "متاح":
            flash("تم حفظ البرنامج — ظاهر للعملاء الآن", "ok")
        else:
            flash("تم حفظ البرنامج — حالته «%s» ومش ظاهر في شاشة العميل" % status, "ok")
        return redirect(url_for("programs"))
    return render_template("program_form.html", row=row, statuses=PROGRAM_STATUSES,
                           posters=_posters(), active="programs")


@app.route("/programs/<int:pid>/status", methods=["POST"])
def program_status(pid):
    conn = get_conn()
    status = (request.form.get("status") or "").strip()
    if status not in PROGRAM_STATUSES:
        flash("حالة غير معروفة", "err")
        return redirect(url_for("programs"))
    with conn:
        conn.execute("UPDATE programs SET status=?, active=? WHERE id=?",
                     (status, 1 if status == "متاح" else 0, pid))
    if status == "متاح":
        flash("البرنامج رجع ظاهر للعملاء", "ok")
    elif status == "اكتمل العدد":
        flash("تم تعليم البرنامج «اكتمل العدد» — اختفى من شاشة العميل", "ok")
    else:
        flash("تم أرشفة البرنامج «منتهي» — بياناته وحجوزاته محفوظة", "ok")
    return redirect(url_for("programs"))


@app.route("/programs/<int:pid>/delete", methods=["POST"])
def program_delete(pid):
    conn = get_conn()
    used = conn.execute("SELECT COUNT(*) FROM bookings WHERE program_id=?", (pid,)).fetchone()[0]
    with conn:
        if used:
            conn.execute("UPDATE programs SET status='منتهي', active=0 WHERE id=?", (pid,))
            flash("البرنامج عليه %d حجز، فما اتمسحش — اتحول لـ«منتهي» وبياناته محفوظة" % used, "warn")
        else:
            conn.execute("DELETE FROM programs WHERE id=?", (pid,))
            flash("تم حذف البرنامج", "ok")
    return redirect(url_for("programs"))


# ------------------------------------------------------------------ الحجوزات
@app.route("/bookings")
def bookings():
    conn = get_conn()
    status = request.args.get("status") or ""
    q = (request.args.get("q") or "").strip()
    sql = """SELECT b.*, c.name AS customer_name, c.phone AS customer_phone,
                    p.level, p.days, p.issue
             FROM bookings b LEFT JOIN customers c ON c.id=b.customer_id
             LEFT JOIN programs p ON p.id=b.program_id WHERE 1=1"""
    params = []
    if status == "due":
        sql += " AND b.remaining > 0 AND b.status != 'ملغي'"
    elif status:
        sql += " AND b.status=?"
        params.append(status)
    if q:
        sql += " AND (c.name LIKE ? OR b.code LIKE ? OR c.phone LIKE ?)"
        params += [f"%{q}%"] * 3
    # القايمة بتتعرض على دفعات (١٠٠ في المرة) — الصفحة كانت بتوصل نص ميجا مع الحجوزات الكتير
    try:
        shown = int(request.args.get("limit") or 100)
    except (TypeError, ValueError):
        shown = 100
    shown = max(100, min(shown, 2000))
    total_count = conn.execute("SELECT COUNT(*) FROM (" + sql + ") t", params).fetchone()[0]
    rows = conn.execute(sql + " ORDER BY b.id DESC LIMIT ?", params + [shown]).fetchall()
    # الإجماليات بتتحسب على كل الحجوزات المطابقة مش على المعروض بس
    agg = conn.execute(
        "SELECT COALESCE(SUM(total),0) t, COALESCE(SUM(paid_amount),0) p, "
        "COALESCE(SUM(remaining),0) r FROM (" + sql + ") x WHERE COALESCE(status,'')!='ملغي'",
        params).fetchone()
    totals = {"total": int(agg["t"] or 0), "paid": int(agg["p"] or 0), "remaining": int(agg["r"] or 0)}
    docs_map = docmod.states_for(conn, [r["id"] for r in rows])
    return render_template("bookings.html", rows=rows, totals=totals, status=status,
                           q=q, docs_map=docs_map, shown=shown, total_count=total_count,
                           active="bookings")


@app.route("/bookings/new", methods=["GET", "POST"])
def booking_new():
    conn = get_conn()
    progs = _programs()

    def render_form(errors=None):
        return render_template(
            "booking_form.html", progs=progs, extras={p["id"]: program_extras(p) for p in progs},
            customers=conn.execute("SELECT id, name, phone FROM customers ORDER BY name").fetchall(),
            customer_id=_int(request.args.get("customer_id")),
            preset_date=tz.today().isoformat(),
            preset_due=pricing.default_due_date(),
            form=request.form.to_dict() if request.method == "POST" else {},
            errors=errors or {},
            active="bookings")

    if request.method == "POST":
        f = request.form
        customer_id = _int(f.get("customer_id"))
        if not customer_id and f.get("new_name", "").strip():
            with conn:
                cur = conn.execute(
                    "INSERT INTO customers(name, phone) VALUES (?,?)",
                    (f.get("new_name", "").strip(), f.get("new_phone", "").strip()))
            customer_id = cur.lastrowid
        if not customer_id:
            return render_form({"customer": "اختار عميل من القايمة أو اكتب اسم عميل جديد"})

        program = conn.execute("SELECT * FROM programs WHERE id=?", (_int(f.get("program_id")),)).fetchone()
        if not program:
            return render_form({"program": "اختار البرنامج الأول"})

        st = settings()
        extras = program_extras(program)
        if extras is not None:
            # المكتب يقدر يكتب السعر بنفسه لو البوستر مش مطبوع فيه رقم
            for key, field in (("child", "child_price"), ("infant", "infant_price"),
                               ("ticket", "ticket_price")):
                raw = (f.get(field) or "").strip()
                if raw != "":
                    extras[key] = _int(raw)
        breakdown = pricing.calculate(
            program, f.get("occupancy", "double"), _int(f.get("travelers"), 1),
            _int(f.get("children")), _int(f.get("infants")), _int(f.get("tickets")),
            bool(f.get("visit_discount")), st, extras)

        booking_date = f.get("booking_date") or tz.today().isoformat()
        due_date = f.get("due_date") or pricing.default_due_date(booking_date)
        paid = _int(f.get("paid_amount"), breakdown["deposit_amount"])
        remaining = max(0, breakdown["total"] - paid)
        status = pricing.status_for(breakdown["total"], paid)

        with conn:
            booking_id, _code = _insert_booking(
                conn, customer_id, program, f.get("occupancy", "double"), breakdown,
                booking_date, due_date, paid, f.get("notes", "").strip())
        flash("تم تسجيل الحجز بنجاح", "ok")
        return redirect(url_for("booking_view", bid=booking_id))

    return render_form()


@app.route("/bookings/<int:bid>")
def booking_view(bid):
    conn = get_conn()
    row = _booking_full(bid)
    if not row:
        return redirect(url_for("bookings"))
    payments = conn.execute(
        "SELECT * FROM payments WHERE booking_id=? ORDER BY id", (bid,)).fetchall()
    return render_template("booking_view.html", b=row, payments=payments,
                           docs=docmod.state(conn, bid), doc_kinds=docmod.KINDS,
                           active="bookings")


@app.route("/bookings/<int:bid>/payment", methods=["POST"])
def booking_payment(bid):
    conn = get_conn()
    row = conn.execute("SELECT * FROM bookings WHERE id=?", (bid,)).fetchone()
    if not row:
        return redirect(url_for("bookings"))
    amount = _int(request.form.get("amount"))
    if amount <= 0:
        flash("أدخل مبلغاً صحيحاً", "err")
        return redirect(url_for("booking_view", bid=bid))
    with conn:
        conn.execute("INSERT INTO payments(booking_id, amount, paid_at, note) VALUES (?,?,?,?)",
                     (bid, amount, request.form.get("paid_at") or tz.today().isoformat(),
                      request.form.get("note", "").strip()))
        _recalc_booking(conn, bid)
    flash("تم تسجيل الدفعة", "ok")
    return redirect(url_for("booking_view", bid=bid))


@app.route("/bookings/<int:bid>/status", methods=["POST"])
def booking_status(bid):
    conn = get_conn()
    new = request.form.get("status", "")
    with conn:
        conn.execute("UPDATE bookings SET status=? WHERE id=?", (new, bid))
        _recalc_booking(conn, bid)
    flash("تم تحديث حالة الحجز", "ok")
    return redirect(url_for("booking_view", bid=bid))


@app.route("/bookings/<int:bid>/delete", methods=["POST"])
def booking_delete(bid):
    conn = get_conn()
    docmod.purge_booking(conn, bid)
    # الحذف بيتعمل من غير تفعيل قيود المفاتيح، بعد ما الصفوف التابعة اتشالت صريح،
    # عشان الحذف مايفشلش لو قاعدة البيانات فيها قيود قديمة أو صفوف يتيمة.
    conn.execute("PRAGMA foreign_keys=OFF")
    try:
        with conn:
            # الطلب اللي جاب الحجز ده بيفضل في السجل، بس من غير ما يشاور على حجز اتحذف
            conn.execute("UPDATE booking_requests SET booking_id=NULL WHERE booking_id=?", (bid,))
            conn.execute("DELETE FROM payments WHERE booking_id=?", (bid,))
            conn.execute("DELETE FROM bookings WHERE id=?", (bid,))
    finally:
        conn.execute("PRAGMA foreign_keys=ON")
    flash("تم حذف الحجز", "ok")
    return redirect(url_for("bookings"))


# ------------------------------------------------------------------ المستندات
def _poster_price(booking_row, key):
    """سعر الطفل/الرضيع/التذكرة من بوستر البرنامج — للإيصال والعقد."""
    program = get_conn().execute("SELECT * FROM programs WHERE id=?",
                                 (booking_row["program_id"],)).fetchone()
    extras = program_extras(program)
    if extras is None:
        field = {"child": "price_child_no_bed", "infant": "price_infant",
                 "ticket": "price_ticket"}[key]
        return int(settings().get(field) or 0)
    val = extras.get(key)
    return int(val) if val not in (None, "") else 0


def _doc_context(bid):
    conn = get_conn()
    row = _booking_full(bid)
    if not row:
        return None
    customer = {"name": row["customer_name"], "phone": row["customer_phone"],
                "passport_no": row["passport_no"], "referral": row["referral"]}
    program = {"issue": row["issue"], "level": row["level"], "days": row["days"],
               "itinerary": row["itinerary"], "dates_text": row["dates_text"],
               "makkah_hotel": row["makkah_hotel"], "madinah_hotel": row["madinah_hotel"]}
    breakdown = {
        "occupancy_label": pricing.OCCUPANCY.get(row["occupancy"], ("ثنائي", ""))[0],
        "travelers": row["travelers"], "unit_price": row["unit_price"], "base":
            int(row["unit_price"] or 0) * int(row["travelers"] or 1),
        "children": row["children"], "infants": row["infants"], "tickets": row["tickets"],
        "child_price": _poster_price(row, "child"),
        "infant_price": _poster_price(row, "infant"),
        "ticket_price": _poster_price(row, "ticket"),
        "discount": int(settings().get("visit_discount") or 0) if row["visit_discount"] else 0,
        "total": int(row["total"] or 0), "deposit_percent": int(row["deposit_percent"] or 60),
        "deposit_amount": int(row["deposit_amount"] or 0),
    }
    breakdown["children_total"] = int(breakdown["children"] or 0) * breakdown["child_price"]
    breakdown["infants_total"] = int(breakdown["infants"] or 0) * breakdown["infant_price"]
    breakdown["tickets_total"] = int(breakdown["tickets"] or 0) * breakdown["ticket_price"]
    return customer, program, dict(row), breakdown


@app.route("/bookings/<int:bid>/receipt.pdf")
def booking_receipt(bid):
    ctx = _doc_context(bid)
    if not ctx:
        return redirect(url_for("bookings"))
    customer, program, booking, breakdown = ctx
    name = f"receipt-{booking['code']}.pdf"
    path = os.path.join(OUT_DIR, name)
    pdf_docs.build_receipt(path, customer, program, booking, breakdown, settings())
    return send_file(path, mimetype="application/pdf", as_attachment=False, download_name=name)


@app.route("/bookings/<int:bid>/contract.pdf")
def booking_contract(bid):
    ctx = _doc_context(bid)
    if not ctx:
        return redirect(url_for("bookings"))
    customer, program, booking, breakdown = ctx
    name = f"contract-{booking['code']}.pdf"
    path = os.path.join(OUT_DIR, name)
    pdf_docs.build_contract(path, customer, program, booking, breakdown, settings())
    return send_file(path, mimetype="application/pdf", as_attachment=False, download_name=name)


# ------------------------------------------------------------------ التقارير
@app.route("/reports")
def reports():
    conn = get_conn()
    month = tz.today().strftime("%Y-%m")
    outstanding = conn.execute(
        """SELECT b.*, c.name AS customer_name, c.phone, p.level, p.days
           FROM bookings b LEFT JOIN customers c ON c.id=b.customer_id
           LEFT JOIN programs p ON p.id=b.program_id
           WHERE b.remaining > 0 AND b.status != 'ملغي'
           ORDER BY b.due_date"""
    ).fetchall()
    month_rows = conn.execute(
        """SELECT b.*, c.name AS customer_name FROM bookings b
           LEFT JOIN customers c ON c.id=b.customer_id
           WHERE substr(b.booking_date,1,7)=? AND b.status!='ملغي'
           ORDER BY b.id DESC""", (month,)
    ).fetchall()
    by_program = conn.execute(
        """SELECT p.level, p.days, p.issue, p.makkah_hotel, po.title AS poster, COUNT(b.id) AS cnt,
                  COALESCE(SUM(b.total),0) AS total, COALESCE(SUM(b.paid_amount),0) AS paid
           FROM programs p LEFT JOIN bookings b ON b.program_id=p.id AND b.status!='ملغي'
           LEFT JOIN posters po ON po.id=p.poster_id
           GROUP BY p.id ORDER BY p.sort_order"""
    ).fetchall()
    totals = {
        "outstanding": sum(int(r["remaining"] or 0) for r in outstanding),
        "month_total": sum(int(r["total"] or 0) for r in month_rows),
        "month_paid": sum(int(r["paid_amount"] or 0) for r in month_rows),
        "month_count": len(month_rows),
        # المحصّل = نفس تعريفه في الداشبورد: المدفوع على الحجوزات اللي مش ملغية
        "collected": conn.execute(
            "SELECT COALESCE(SUM(paid_amount),0) FROM bookings WHERE status!='ملغي'"
        ).fetchone()[0],
        "collected_month": conn.execute(
            "SELECT COALESCE(SUM(paid_amount),0) FROM bookings "
            "WHERE status!='ملغي' AND substr(booking_date,1,7)=?", (month,)).fetchone()[0],
    }
    return render_template("reports.html", outstanding=outstanding, month_rows=month_rows,
                           by_program=by_program, totals=totals, month=month,
                           month_label=month_label(month), active="reports")


# ------------------------------------------------------------------ البوسترات
@app.route("/poster", methods=["GET", "POST"])
def poster():
    conn = get_conn()
    st = settings()
    progs = _programs()
    image_url = None
    if request.method == "GET":
        latest = sorted(glob.glob(os.path.join(OUT_DIR, "poster-*.png")))
        if latest:
            image_url = url_for("out_file", name=os.path.basename(latest[-1]))
    if request.method == "POST":
        rows = []
        for i in range(len(progs)):
            level = request.form.get(f"level_{i}")
            if level is None:
                continue
            rows.append({
                "level": level.strip(),
                "days": request.form.get(f"days_{i}", "").strip(),
                "itinerary": request.form.get(f"itinerary_{i}", "").strip(),
                "dates_text": request.form.get(f"dates_{i}", "").strip(),
                "makkah_hotel": request.form.get(f"makkah_{i}", "").strip(),
                "madinah_hotel": request.form.get(f"madinah_{i}", "").strip(),
                "price_double": _int(request.form.get(f"pdouble_{i}")),
                "price_triple": _int(request.form.get(f"ptriple_{i}")),
                "price_quad": _int(request.form.get(f"pquad_{i}")),
            })
        opts = {
            "issue": request.form.get("issue", "").strip(),
            "title": request.form.get("title", "").strip(),
            "subtitle": request.form.get("subtitle", "").strip(),
            "digits": request.form.get("digits", "arabic"),
            "terms_include": request.form.get("terms_include", ""),
            "terms_docs": request.form.get("terms_docs", ""),
        }
        stamp = tz.now().strftime("%Y%m%d-%H%M%S")
        name = f"poster-{stamp}.png"
        postermod.build_poster(st, rows, opts, os.path.join(OUT_DIR, name))
        image_url = url_for("out_file", name=name)
        flash("تم إنشاء البوستر", "ok")
    return render_template("poster.html", progs=progs, image_url=image_url, active="poster",
                           opts=st)


@app.route("/card", methods=["POST", "GET"])
def card():
    st = settings()
    image_url = None
    if request.method == "GET":
        latest = sorted(glob.glob(os.path.join(OUT_DIR, "card-*.png")))
        if latest:
            image_url = url_for("out_file", name=os.path.basename(latest[-1]))
    if request.method == "POST":
        opts = {"tagline": request.form.get("tagline", "").strip()}
        values = {
            "contact_name": request.form.get("contact_name", st.get("contact_name")),
            "contact_name2": request.form.get("contact_name2", st.get("contact_name2")),
            "phone1": request.form.get("phone1", st.get("phone1")),
            "phone2": request.form.get("phone2", st.get("phone2")),
            "phone3": request.form.get("phone3", st.get("phone3")),
        }
        temp = dict(st)
        temp.update(values)
        stamp = tz.now().strftime("%Y%m%d-%H%M%S")
        name = f"card-{stamp}.png"
        postermod.build_card(temp, opts, os.path.join(OUT_DIR, name))
        image_url = url_for("out_file", name=name)
        flash("تم إنشاء كارت التواصل", "ok")
    return render_template("card.html", image_url=image_url, active="poster")


def _notify_token():
    """توكن طويل بيتولد مرة واحدة وبيتحفظ في الإعدادات — بيحمي لينك الإشعارات."""
    conn = get_conn()
    row = conn.execute("SELECT value FROM settings WHERE key='notify_token'").fetchone()
    token = (row["value"] if row else "") or ""
    if not token:
        token = secrets.token_hex(20)
        with conn:
            conn.execute(
                "INSERT INTO settings(key, value) VALUES ('notify_token', ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (token,))
    return token


@app.route("/notify/<token>.json")
def notify_feed(token):
    """لينك إشعارات محمي بتوكن: بيرجّع طلبات الحجز الجديدة اللي لسه محدش اتبلّغ بيها.

    ?take=1 معناها: اعتبرها اتسلّمت وسجّل إننا بلّغنا — عشان ماتتبعتش مرتين.
    """
    if not hmac.compare_digest(str(token), _notify_token()):
        abort(404)
    conn = get_conn()
    rows = conn.execute(
        """SELECT r.id, r.created_at, r.occupancy, r.travelers, r.children, r.infants,
                  a.name AS client_name, a.phone AS client_phone,
                  p.level, p.days, p.dates_text, p.poster_id, p.itinerary,
                  p.price_double, p.price_triple, p.price_quad
           FROM booking_requests r
           LEFT JOIN accounts a ON a.id = r.account_id
           LEFT JOIN programs p ON p.id = r.program_id
           WHERE r.status='pending' AND (r.notified_at IS NULL OR r.notified_at='')
           ORDER BY r.id""").fetchall()
    out = []
    st = settings()
    for r in rows:
        program = dict(r)
        try:
            calc = pricing.calculate(program, r["occupancy"] or "double", r["travelers"] or 1,
                                     r["children"] or 0, r["infants"] or 0, 0, False, st,
                                     extras=program_extras(program))
            total = calc.get("total")
        except Exception:
            total = None
        out.append({
            "id": r["id"], "created_at": r["created_at"],
            "client": r["client_name"] or "", "phone": r["client_phone"] or "",
            "program": " ".join(x for x in (r["level"], f'{r["days"]} يوم' if r["days"] else "",
                                            r["dates_text"]) if x),
            "travelers": r["travelers"], "children": r["children"], "infants": r["infants"],
            "total": total,
        })
    if request.args.get("take") == "1" and out:
        now = tz.now().isoformat(timespec="seconds")
        with conn:
            conn.executemany("UPDATE booking_requests SET notified_at=? WHERE id=?",
                             [(now, item["id"]) for item in out])
    return app.response_class(
        json.dumps({"count": len(out), "pending": out}, ensure_ascii=False),
        mimetype="application/json")


@app.route("/i18n.js")
def i18n_js():
    """قاموس الترجمة للواجهة (عربي -> إنجليزي) بيتقرأ من i18n.py."""
    from i18n import EN as _EN
    body = "window.M3_EN=" + json.dumps(_EN, ensure_ascii=False) + ";"
    resp = app.response_class(body, mimetype="application/javascript")
    resp.headers["Cache-Control"] = "no-cache"
    return resp


@app.route("/sw.js")
def service_worker():
    resp = send_from_directory(os.path.join(BASE_DIR, "static"), "sw.js", mimetype="application/javascript")
    resp.headers["Service-Worker-Allowed"] = "/"
    resp.headers["Cache-Control"] = "no-cache"
    return resp


@app.route("/out/<path:name>")
def out_file(name):
    return send_from_directory(OUT_DIR, name)


# ------------------------------------------------------------------ الإعدادات
RECOVERY_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _make_recovery_code() -> str:
    """كود استعادة بشكل XXXX-XXXX-XXXX (حروف وأرقام من غير المتشابه)."""
    raw = "".join(secrets.choice(RECOVERY_ALPHABET) for _ in range(12))
    return "-".join(raw[i:i + 4] for i in range(0, 12, 4))


@app.route("/settings/recovery", methods=["POST"])
def settings_recovery():
    code = _make_recovery_code()
    dbm.save_settings(get_conn(), {"office_recovery_hash": hash_pin(code)})
    session["new_recovery_code"] = code
    flash("كود استعادة جديد اتولد — احفظه في مكان آمن، مش هيظهر تاني", "ok")
    return redirect(url_for("settings_page"))


@app.route("/settings", methods=["GET", "POST"])
def settings_page():
    conn = get_conn()
    st = settings()
    if request.method == "POST":
        keys = ["company_ar", "company_en", "tagline", "contact_name", "contact_name2",
                "facebook_url", "phone1", "phone2", "phone3",
                "address", "deposit_percent", "price_child_no_bed", "price_infant",
                "visit_discount", "price_ticket", "sar_rate", "terms_include", "terms_docs",
                "terms_include_en", "terms_docs_en",
                "digits_style", "signup_mode", "office_pin"]
        values = {k: request.form.get(k, st.get(k, "")) for k in keys}
        # الرقم السري مش بيتعرض في الصفحة، فالفاضي معناه "سيب القديم" — والمسح بيتعمل بالتشيك بوكس
        new_pin = (request.form.get("office_pin") or "").strip()
        if request.form.get("office_pin_clear"):
            values["office_pin"] = ""
        elif new_pin:
            values["office_pin"] = hash_pin(new_pin)
        else:
            values.pop("office_pin", None)
        logo = request.files.get("logo")
        if logo and logo.filename:
            ext = os.path.splitext(logo.filename)[1].lower() or ".png"
            rel = f"static/img/logo_upload{ext}"
            logo.save(os.path.join(BASE_DIR, rel))
            values["logo_path"] = rel
        admin_email = (request.form.get("admin_email") or "").strip()
        admin_pwd = request.form.get("admin_password") or ""
        admin_pwd2 = request.form.get("admin_password2") or ""
        if admin_email:
            if "@" not in admin_email or "." not in admin_email.rsplit("@", 1)[-1]:
                flash("إيميل صاحب الشركة مش شكله صح — اكتبه زي name@example.com", "err")
                return redirect(url_for("settings_page"))
            values["admin_email"] = admin_email
        if admin_pwd or admin_pwd2:
            if len(admin_pwd) < 8:
                flash("باسوورد صاحب الشركة لازم ٨ حروف أو أرقام على الأقل", "err")
                return redirect(url_for("settings_page"))
            if admin_pwd != admin_pwd2:
                flash("الباسوورد والتأكيد مش زي بعض", "err")
                return redirect(url_for("settings_page"))
            values["admin_password_hash"] = hash_pin(admin_pwd)
        dbm.save_settings(conn, values)
        flash("تم حفظ الإعدادات", "ok")
        return redirect(url_for("settings_page"))
    try:
        empty = (conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0] == 0
                 and conn.execute("SELECT COUNT(*) FROM bookings").fetchone()[0] == 0)
    except Exception:
        empty = False
    return render_template("settings.html", st=st, active="settings",
                           backups=backupmod.list_backups(dbm.DATA_DIR),
                           data_empty=empty,
                           new_code=session.pop("new_recovery_code", None))


# ------------------------------------------------------- النسخة الاحتياطية
@app.route("/settings/backup")
def settings_backup():
    """تنزيل نسخة احتياطية كاملة من بيانات المكتب في ملف واحد."""
    data = backupmod.build_zip(get_conn(), settings(), _poster_dir(), BASE_DIR)
    name = f"3m-backup-{tz.today().isoformat()}.zip"
    return send_file(io.BytesIO(data), mimetype="application/zip", as_attachment=True,
                     download_name=name, max_age=0)


@app.route("/settings/backup-now", methods=["POST"])
def settings_backup_now():
    """نسخة محفوظة على السيرفر بضغطة، من غير تنزيل."""
    name = backupmod.write_backup(get_conn(), settings(), _poster_dir(), BASE_DIR,
                                  dbm.DATA_DIR)
    flash(f"اتعملت نسخة احتياطية على السيرفر: {name}", "ok")
    return redirect(url_for("settings_page") + "#backups")


@app.route("/settings/backups/<path:name>")
def settings_backup_file(name):
    """تنزيل نسخة من النسخ المحفوظة على السيرفر."""
    safe = os.path.basename(name)
    if not safe.endswith(".zip"):
        abort(404)
    path = os.path.join(backupmod.backups_dir(dbm.DATA_DIR), safe)
    if not os.path.isfile(path):
        abort(404)
    return send_file(path, mimetype="application/zip", as_attachment=True,
                     download_name=safe, max_age=0)


# ------------------------------------------------------------------ شاشة العميل
def _client_cards(rows, st, wa):
    wa2 = wa_number(st.get("phone2") or "") or wa   # واتساب م/مصطفى حسن
    cards = []
    for p in rows:
        prices = [
            {"label": "غرفة ثنائية", "people": "فردان في الغرفة", "value": p["price_double"]},
            {"label": "غرفة ثلاثية", "people": "٣ أفراد في الغرفة", "value": p["price_triple"]},
            {"label": "غرفة رباعية", "people": "٤ أفراد في الغرفة", "value": p["price_quad"]},
        ]
        values = [x["value"] for x in prices if x["value"]]
        cheapest = min(values) if values else 0
        for x in prices:
            x["best"] = bool(cheapest) and x["value"] == cheapest
        msg = ("السلام عليكم مكتب 3M، عايز أحجز برنامج {level} — {days} يوم ({dates}). "
               "ممكن تفاصيل الحجز؟").format(level=p["level"], days=p["days"],
                                            dates=p["dates_text"])
        contacts = []
        for _nm, _ph in ((st.get("contact_name"), st.get("phone1")),
                         (st.get("contact_name"), st.get("phone3")),
                         (st.get("contact_name2"), st.get("phone2"))):
            if _ph:
                contacts.append({"name": _nm or "", "phone": _ph})
        cards.append({
            "p": p,
            "contacts": contacts,
            "prices": prices,
            "wa": ("https://wa.me/" + wa2 + "?text=" + quote(msg)) if wa2 else "",
            "tel": ("tel:+" + wa) if wa else "tel:" + str(st.get("phone1") or ""),
        })
    return cards


def _admin_account(st):
    """إيميل وباسوورد صاحب الشركة لو اتظبطوا من الإعدادات."""
    email = (st.get("admin_email") or "").strip()
    pwd = (st.get("admin_password_hash") or "").strip()
    return email, pwd


@app.route("/channel")
def wa_channel():
    """صفحة قناة الواتس: تفتح من المتصفح على اللاب توب بكود القناة، ومن الموبايل بزرار مباشر."""
    return render_template("channel.html")


DOOR_MINUTES = 30   # صلاحية باب المكتب بعد الـ٥ ضغطات على اللوجو


def _door_open() -> bool:
    """باب المكتب بيتفتح بس بعد ٥ ضغطات على اللوجو في شاشة البداية، وصلاحيته مؤقتة."""
    if session.get("office_ok"):
        return True
    if not session.get("door_ok"):
        return False
    try:
        exp = float(session.get("door_exp") or 0)
    except (TypeError, ValueError):
        exp = 0
    return exp > time.time()


def _open_door():
    """يفتح الباب لمدة DOOR_MINUTES من دلوقتي."""
    session["door_ok"] = True
    session["door_exp"] = time.time() + DOOR_MINUTES * 60


def _close_door():
    session.pop("door_ok", None)
    session.pop("door_exp", None)


def _door_closed():
    """لو الباب مقفول: أي دخول مباشر على صفحات المكتب بيرجع لشاشة البداية."""
    if _door_open():
        return None
    return redirect(url_for("app_launcher"))


@app.route("/app")
def app_launcher():
    """شاشة البداية في تطبيق الموبايل: صاحب الشركة ولا عميل."""
    st = settings()
    email, pwd = _admin_account(st)
    # لو العميل داخل بالفعل: انترو سريع وبعدها على صفحته على طول
    acc = current_account()
    return render_template("app_launcher.html", st=st, has_admin=bool(email and pwd),
                           splash_next=(url_for("client_account") if acc else ""))


@app.route("/app/unlock", methods=["POST"])
def app_unlock():
    """بيفتح باب المكتب — بينده من الـ٥ ضغطات على اللوجو في شاشة البداية بس."""
    src = request.headers.get("Origin") or request.headers.get("Referer") or ""
    if src:
        from urllib.parse import urlparse
        netloc = urlparse(src).netloc
        if netloc and netloc != request.host:
            abort(403)
    _open_door()
    st = settings()
    email, pwd = _admin_account(st)
    return jsonify({"ok": True, "minutes": DOOR_MINUTES,
                    "href": url_for("admin_login") if (email and pwd) else url_for("office_lock")})


@app.route("/admin-login", methods=["GET", "POST"])
def admin_login():
    """دخول صاحب الشركة بالإيميل والباسوورد بعد ما يتظبطوا من الإعدادات."""
    gate = _door_closed()
    if gate:
        return gate
    st = settings()
    email, pwd_hash = _admin_account(st)
    if not (email and pwd_hash):
        # مفيش حساب لسه — الدخول يفضل بالرقم السري زي الأول
        if (st.get("office_pin") or "").strip():
            return redirect(url_for("office_lock"))
        return redirect(url_for("dashboard"))
    err = None
    # العدّاد على السيرفر (مش في المتصفح) — متصفح جديد ما بيرجّعوش صفر
    fails = _int(st.get("admin_fail_count"))
    locked_until = (st.get("admin_locked_until") or "").strip()
    now = tz.now().isoformat(timespec="seconds")
    if request.method == "POST":
        typed_email = (request.form.get("email") or "").strip().lower()
        typed_pwd = request.form.get("password") or ""
        if locked_until and locked_until > now:
            err = "محاولات كتير غلط — استنى ربع ساعة وجرب تاني"
        elif typed_email != email.lower() or not verify_pin(typed_pwd, pwd_hash):
            fails += 1
            values = {"admin_fail_count": fails}
            if fails >= 5:
                values["admin_locked_until"] = (tz.now() + timedelta(minutes=15)).isoformat(timespec="seconds")
                values["admin_fail_count"] = 0
            dbm.save_settings(get_conn(), values)
            err = "الإيميل أو الباسوورد غلط"
        else:
            dbm.save_settings(get_conn(), {"admin_fail_count": 0, "admin_locked_until": ""})
            session["office_ok"] = True
            flash("أهلاً — أنت داخل المكتب", "ok")
            return redirect(url_for("dashboard"))
    typed = (request.form.get("email") or "").strip() if request.method == "POST" else ""
    return render_template("admin_login.html", st=st, err=err, email=typed,
                           has_pin=bool((st.get("office_pin") or "").strip()))


@app.route("/client")
def client():
    st = settings()
    wa = wa_number(st.get("phone1"))
    sections = [s for s in _program_sections(status="متاح") if s["count"]]
    poster_extras_list = []
    for _p in get_conn().execute("SELECT * FROM posters ORDER BY id DESC").fetchall():
        _g = poster_extras(_p)
        if _g:
            poster_extras_list.append({"title": (_p["title"] or "").strip(), "groups": _g})
    return render_template("client.html", sections=sections, settings=st, wa=wa,
                           poster_extras_list=poster_extras_list, active="client")


@app.route("/ios")
def ios_install():
    st = settings()
    return render_template("ios_install.html", settings=st, active="ios")


@app.route("/client/issue/<int:pid>")
def client_issue(pid):
    st = settings()
    wa = wa_number(st.get("phone1"))
    poster = _poster_row(pid) if pid else None
    if pid and not poster:
        abort(404)
    rows = [r for r in _programs(status="متاح") if (r["poster_id"] or 0) == pid]
    return render_template("client_poster.html", cards=_client_cards(rows, st, wa),
                           count=len(rows),
                           poster=poster, title=(poster["title"] if poster else NO_POSTER),
                           extras=poster_extras(poster),
                           settings=st, wa=wa, active="client")


# ------------------------------------------------------------------ تسجيل ودخول العميل
# ------------------------------------------------------------------ قفل المكتب (اختياري)
@app.before_request
def _ui_preview_guard():
    """واجهة التطبيق الجديدة بتيجي بـ ?ui=app — من غير الفلاج مفيش أي تغيير في اللينك."""
    ep = request.endpoint or ""
    if ep.startswith("client") or ep in ("bookings","booking_view","booking_new","booking_edit",
            "requests","programs","program_edit","posters","poster_view","reports","settings",
            "dashboard","customers","customer_view","accounts"):
        mode = (request.args.get("ui") or "").strip()
        if mode in ("app", "classic"):
            g.ui_mode = (mode == "app")


@app.after_request
def _ui_preview_cookie(resp):
    mode = getattr(g, "ui_mode", None)
    if mode is True:
        resp.set_cookie("ui_mode", "app", max_age=60 * 60 * 24 * 30, samesite="Lax")
    elif mode is False:
        resp.delete_cookie("ui_mode")
    return resp


@app.context_processor
def _ui_flags():
    mode = (request.args.get("ui") or "").strip()
    if mode == "classic":
        return {"ui_app": False}
    if mode == "app":
        return {"ui_app": True}
    return {"ui_app": (request.cookies.get("ui_mode") == "app")}


@app.before_request
def _lang_guard():
    """لغة الواجهة: من ?lang= أو من الكوكي اللي بيحفظها زرار اللغة."""
    import i18n as _i18n
    _i18n.set_lang(request.args.get("lang") or request.cookies.get("m3_lang") or "ar")
    return None


@app.before_request
def _office_guard():
    """صفحات المكتب ما بتفتحش غير بعد دخول ناجح (إيميل وباسورد، أو PIN لو مفيش حساب)."""
    migrate_office_pin()
    _st = settings()
    pin = (_st.get("office_pin") or "").strip()
    _email, _pwd = _admin_account(_st)
    if not pin and not (_email and _pwd):
        return None   # مفيش أي وسيلة دخول متظبطة (تنصيب جديد) — ما نقفلش الباب على صاحبه
    ep = request.endpoint or ""
    if (ep in ("static", "i18n_js", "office_lock", "office_lock_reset", "app_launcher",
               "app_unlock", "admin_login", "wa_channel", "ios_install", "notify_feed",
               "service_worker", "office_exit", "version_json")
            or ep.startswith("client") or session.get("office_ok")):
        return None
    if not _door_open():
        return redirect(url_for("app_launcher"))
    if _email and _pwd:
        return redirect(url_for("admin_login"))
    return redirect(url_for("office_lock", next=request.path))


# ------------------------------------------------- النسخة التلقائية في الخلفية
# PythonAnywhere المجاني مبيعملش scheduled tasks، فالتطبيق نفسه بيشغّل نسخة
# كل ~٢٠ ساعة من غير أي تدخل، ولو مفيش زوار خالص.
_BACKUP_THREAD = {"started": False}


def _backup_loop():
    # مهلة في الأول: ما نبدأش نسخة ثقيلة في نفس لحظة الريلود وقت ما الزوار بيدخلوا
    time.sleep(180)
    while True:
        try:
            with app.app_context():
                backupmod.auto_backup_if_due(get_conn, settings, _poster_dir, BASE_DIR,
                                             dbm.DATA_DIR)
        except Exception:
            pass
        time.sleep(6 * 3600)


def _start_backup_thread():
    if _BACKUP_THREAD["started"]:
        return
    _BACKUP_THREAD["started"] = True
    try:
        threading.Thread(target=_backup_loop, name="3m-auto-backup", daemon=True).start()
    except Exception:
        _BACKUP_THREAD["started"] = False


_AUTO_BACKUP_RUN = {"running": False}


def _run_auto_backup_bg():
    """نسخة احتياطية في الخلفية. القفل بيمنع نسختين مع بعض، والخطأ بيتسجل وميوقفش الموقع."""
    if _AUTO_BACKUP_RUN["running"]:
        return
    _AUTO_BACKUP_RUN["running"] = True
    try:
        with app.app_context():   # الثريد مالهوش سياق طلب، فلازم نبني واحد
            backupmod.auto_backup_if_due(get_conn, settings, _poster_dir, BASE_DIR,
                                         dbm.DATA_DIR)
    except Exception:
        try:
            app.logger.exception("auto backup failed")
        except Exception:
            pass
    finally:
        _AUTO_BACKUP_RUN["running"] = False


@app.before_request
def _auto_backup_guard():
    """النسخة التلقائية (~كل ٢٠ ساعة) بتشتغل في ثريد في الخلفية — الطلب ما بيستنهاش خالص."""
    ep = request.endpoint or ""
    if (ep in ("static", "office_lock", "office_lock_reset", "app_launcher", "app_unlock",
               "notify_feed", "admin_login", "wa_channel", "version_json")
            or ep.startswith("client")):
        return None
    if not _AUTO_BACKUP_RUN["running"]:
        try:
            threading.Thread(target=_run_auto_backup_bg, name="3m-auto-backup-req",
                             daemon=True).start()
        except Exception:
            pass
    return None


@app.route("/office-lock", methods=["GET", "POST"])
def office_lock():
    gate = _door_closed()
    if gate:
        return gate
    st = settings()
    _email, _pwd = _admin_account(st)
    if _email and _pwd:
        # الدخول بقى بالإيميل والباسورد بس — مسار الرقم السري مقفول
        return redirect(url_for("admin_login"))
    pin = (st.get("office_pin") or "").strip()
    if not pin:
        return redirect(url_for("dashboard"))
    err = None
    if request.method == "POST":
        if check_secret((request.form.get("pin") or "").strip(), pin):
            session["office_ok"] = True
            nxt = request.args.get("next") or ""
            return redirect(nxt if nxt.startswith("/") else url_for("dashboard"))
        err = "الرقم السري غلط"
    return render_template("office_lock.html", st=st, err=err)


@app.route("/office-lock/reset", methods=["GET", "POST"])
def office_lock_reset():
    """استعادة الرقم السري بكود الاستعادة اللي بيتولد من الإعدادات."""
    gate = _door_closed()
    if gate:
        return gate
    st = settings()
    email, pwd_hash = _admin_account(st)
    password_mode = bool(email and pwd_hash)   # الدخول بالإيميل والباسورد بس
    stored = (st.get("office_recovery_hash") or "").strip()
    err = None
    if request.method == "POST":
        code = (request.form.get("code") or "").strip().upper()
        pin = (request.form.get("pin") or "").strip()
        pin2 = (request.form.get("pin2") or "").strip()
        fails = _int(session.get("rec_fails"))
        if fails >= 5:
            err = "محاولات كتير غلط — استنى شوية وجرّب تاني"
        elif not stored:
            err = "مفيش كود استعادة متسجل — سجّله من الإعدادات وأنت داخل المكتب"
        elif not check_secret(code, stored):
            session["rec_fails"] = fails + 1
            err = "كود الاستعادة غلط"
        elif password_mode and len(pin) < 4:
            err = "كلمة السر الجديدة لازم ٤ حروف أو أرقام على الأقل"
        elif (not password_mode) and not (pin.isdigit() and 4 <= len(pin) <= 8):
            err = "الرقم السري الجديد لازم يكون من ٤ لـ ٨ أرقام"
        elif pin != pin2:
            err = "الكلمتين مش زي بعض"
        else:
            if password_mode:
                dbm.save_settings(get_conn(), {
                    "admin_password_hash": hash_pin(pin),
                    "admin_fail_count": 0, "admin_locked_until": "",
                })
                msg = "كلمة سر المكتب اتغيرت — أنت داخل المكتب دلوقتي"
            else:
                dbm.save_settings(get_conn(), {"office_pin": hash_pin(pin)})
                msg = "الرقم السري اتغير — أنت داخل المكتب دلوقتي"
            session["rec_fails"] = 0
            session["office_ok"] = True
            flash(msg, "ok")
            return redirect(url_for("dashboard"))
    return render_template("office_lock_reset.html", st=st, err=err,
                           has_code=bool(stored), password_mode=password_mode)


@app.route("/office-lock-out", methods=["POST"])
def office_lock_out():
    session.pop("office_ok", None)
    _open_door()   # هو أصلاً كان جوه المكتب، فالباب يفضل مفتوح له
    return redirect(url_for("office_lock"))


@app.route("/office-exit", methods=["POST"])
def office_exit():
    """قفل المكتب والخروج لشاشة البداية (عميل / صاحب الشركة)."""
    session.pop("office_ok", None)
    session.pop("admin_fails", None)
    session.pop("new_recovery_code", None)
    session.pop("rec_fails", None)
    _close_door()
    return redirect(url_for("app_launcher"))


def _welcome_text(name: str, status: str) -> str:
    """رسالة الترحيب بعد التسجيل — نفس الكلام في التسجيل وفي المعاينة."""
    first = (name or "").strip().split()[0] if (name or "").strip() else ""
    if status == "active":
        return "أهلاً بيك يا " + first + " — حسابك جاهز، اختار البرنامج اللي يناسبك"
    return ("أهلاً بيك يا " + first + " — حسابك اتسجل، والمكتب بيراجعه دلوقتي. "
            "تقدر تبعت طلب حجز من أي برنامج، وهنأكدلك عليه.")


@app.route("/client/register", methods=["GET", "POST"])
def client_register():
    st = settings()
    if request.method != "POST":
        return render_template("client_register.html", st=st, errors={}, form={}, active="client")

    conn = get_conn()
    f = request.form
    name = (f.get("name") or "").strip()
    phone = (f.get("phone") or "").strip()
    pn = norm_phone(phone)
    pin = (f.get("pin") or "").strip()
    pin2 = (f.get("pin2") or "").strip()
    email = (f.get("email") or "").strip()
    en = norm_email(email)
    pwd = (f.get("pwd") or "").strip()
    pwd2 = (f.get("pwd2") or "").strip()

    errors = {}
    if len(name) < 3:
        errors["name"] = "اكتب اسمك بالكامل"
    if not (pn.startswith("01") and len(pn) == 11):
        errors["phone"] = "اكتب رقم موبايل صحيح ١١ رقم يبدأ بـ 01"
    if not (en and "@" in en and "." in en.split("@")[-1] and len(en) >= 6):
        errors["email"] = "اكتب إيميل صحيح (مثال: name@gmail.com)"
    if len(pwd) < 6:
        errors["pwd"] = "الباسورد لازم ٦ حروف أو أرقام على الأقل"
    elif pwd != pwd2:
        errors["pwd2"] = "الباسوردين مش زي بعض"
    # الـ٤ أرقام اختياري — لو اتكتب لازم يبقى ٤ أرقام
    if pin or pin2:
        if not (pin.isdigit() and len(pin) == 4):
            errors["pin"] = "الرقم السري لازم يكون ٤ أرقام"
        elif pin != pin2:
            errors["pin2"] = "الرقمين مش زي بعض"
    if not errors.get("phone"):
        if conn.execute("SELECT 1 FROM accounts WHERE phone_norm=?", (pn,)).fetchone():
            errors["phone"] = "الرقم ده متسجل قبل كده — ادخل بحسابك"
    if not errors.get("email"):
        if conn.execute("SELECT 1 FROM accounts WHERE email_norm=?", (en,)).fetchone():
            errors["email"] = "الإيميل ده متسجل قبل كده — ادخل بحسابك"

    if errors:
        return render_template("client_register.html", st=st, errors=errors, form=f, active="client")

    cust_id = None
    for c in conn.execute("SELECT id, phone FROM customers").fetchall():
        if norm_phone(c["phone"]) == pn:
            cust_id = c["id"]
            break

    mode = (st.get("signup_mode") or "approval").strip()
    status = "active" if mode == "open" else "pending"
    with conn:
        # لو مفيش رقم سري: بنخزّن بصمة عشوائية (الـPIN بيبقى مقفول، والباسورد هو الدخول)
        pin_store = hash_pin(pin) if pin else hash_pin(secrets.token_hex(8))
        cur = conn.execute(
            """INSERT INTO accounts(customer_id, name, phone, phone_norm, pin_hash,
                                    email, email_norm, pwd_hash, status, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (cust_id, name, phone, pn, pin_store, email, en, hash_pwd(pwd), status,
             tz.now().isoformat(timespec="seconds")))
    _signin(cur.lastrowid)
    session["lock_ok_at"] = time.time()
    flash(_welcome_text(name, status), "ok")
    resp = redirect(url_for("client"))
    resp.set_cookie("m3_last_phone", (phone or "").strip(), max_age=60 * 60 * 24 * 365,
                    samesite="Lax")
    return resp


@app.route("/client/login", methods=["GET", "POST"])
def client_login():
    st = settings()
    remembered = (request.cookies.get("m3_last_phone") or "").strip()
    if request.method != "POST":
        return render_template("client_login.html", st=st, error=None, phone=remembered,
                               email="", mode=(request.args.get("mode") or "email"),
                               active="client")

    conn = get_conn()
    mode = (request.form.get("mode") or "").strip()
    email = (request.form.get("email") or "").strip()
    pwd = (request.form.get("pwd") or "").strip()
    pn = norm_phone(request.form.get("phone"))
    pin = (request.form.get("pin") or "").strip()
    # الدخول الأساسي: إيميل + باسورد. والقديم: رقم + رقم سري (للحسابات القديمة)
    by_email = bool(email) or mode == "email"
    if by_email:
        en = norm_email(email)
        acc = conn.execute("SELECT * FROM accounts WHERE email_norm=?", (en,)).fetchone()
    else:
        acc = conn.execute("SELECT * FROM accounts WHERE phone_norm=?", (pn,)).fetchone()
    now = tz.now().isoformat(timespec="seconds")
    err = None
    bad_cred = "الإيميل أو الباسورد غلط" if by_email else "الرقم أو الرقم السري غلط"

    if not acc:
        err = bad_cred
    elif acc["locked_until"] and acc["locked_until"] > now:
        err = "محاولات كتير غلط — استنى ٥ دقايق وجرب تاني"
    elif acc["status"] == "suspended":
        err = "الحساب موقوف — كلّم المكتب"
    elif by_email and not (acc["pwd_hash"] or "").strip():
        err = "الحساب ده لسه مالوش باسورد — ادخل بالرقم والرقم السري، وبعدها ظبّط باسوردك"
    elif (not by_email) and not verify_pin(pin, acc["pin_hash"]):
        fails = int(acc["failed_count"] or 0) + 1
        lock = None
        if fails >= PIN_ATTEMPTS:
            lock = (tz.now() + timedelta(minutes=PIN_LOCK_MINUTES)).isoformat(timespec="seconds")
            fails = 0
        with conn:
            conn.execute("UPDATE accounts SET failed_count=?, locked_until=? WHERE id=?",
                         (fails, lock, acc["id"]))
        err = bad_cred

    if by_email and acc and not err and not verify_pwd(pwd, acc["pwd_hash"] or ""):
        err = bad_cred

    if err:
        return render_template("client_login.html", st=st, error=err,
                               phone=request.form.get("phone", "") or remembered,
                               email=email, mode="email" if by_email else "pin", active="client")

    with conn:
        conn.execute("UPDATE accounts SET failed_count=0, locked_until=NULL, last_login_at=? WHERE id=?",
                     (now, acc["id"]))
    _signin(acc["id"])
    session["lock_ok_at"] = time.time()
    nxt = request.args.get("next") or ""
    resp = redirect(nxt if nxt.startswith("/client") else url_for("client_account"))
    # نفتكر رقم الموبايل بعد الخروج عشان يكتب الباسورد بس
    resp.set_cookie("m3_last_phone", (acc["phone"] or "").strip(), max_age=60 * 60 * 24 * 365,
                    samesite="Lax")
    return resp


@app.route("/client/logout", methods=["POST"])
def client_logout():
    session.clear()
    flash("تم الخروج", "ok")
    return redirect(url_for("client_login"))


@app.route("/client/pending")
def client_pending():
    """الحساب اللي تحت المراجعة مش بيتقفل في صفحة مسدودة — بيروح لصفحة البرامج
    وفيها شريط بيقول له إن المكتب بيراجع حسابه."""
    acc = current_account()
    if not acc:
        return redirect(url_for("client_login"))
    if acc["status"] == "suspended":
        session.clear()
        return redirect(url_for("client_login"))
    return redirect(url_for("client"))


@app.route("/version.json")
def version_json():
    """إصدار الموقع الحالي — التطبيق بيسأل عليه عشان يعرف في تحديث ولا لأ."""
    resp = jsonify({"version": APP_VERSION, "build": ASSET_VERSION})
    resp.headers["Cache-Control"] = "no-store, max-age=0"
    return resp


APP_LOCK_IDLE_MINUTES = 5   # لو التطبيق اتقفل دقايق، يطلب الرقم السري تاني


@app.before_request
def _app_lock_guard():
    """قفل التطبيق الاختياري: لو العميل ظبّط رقم سري، الصفحات بتتقفل عليه بعد فترة سكون."""
    ep = request.endpoint or ""
    if not (ep.startswith("client") or ep in ("static", "i18n_js", "service_worker")):
        return None
    if ep in ("client_lock", "client_login", "client_register", "client_logout", "static",
              "i18n_js", "service_worker"):
        return None
    acc = current_account()
    if not acc or not (acc["app_lock_hash"] or "").strip():
        return None
    last = session.get("lock_ok_at") or 0
    try:
        last = float(last)
    except (TypeError, ValueError):
        last = 0
    if time.time() - last > APP_LOCK_IDLE_MINUTES * 60:
        if request.method == "GET":
            return redirect(url_for("client_lock", next=request.path))
        return redirect(url_for("client_lock"))
    session["lock_ok_at"] = time.time()   # كل استخدام بيجدد
    return None


@app.route("/client/lock", methods=["GET", "POST"])
def client_lock():
    """شاشة قفل التطبيق — الرقم السري اللي العميل ظبّطه بنفسه."""
    acc = current_account()
    if not acc or not (acc["app_lock_hash"] or "").strip():
        return redirect(url_for("client"))
    err = None
    if request.method == "POST":
        typed = (request.form.get("pin") or "").strip()
        if verify_pin(typed, acc["app_lock_hash"]):
            session["lock_ok_at"] = time.time()
            nxt = request.form.get("next") or request.args.get("next") or ""
            return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else url_for("client"))
        err = "الرقم السري غلط"
    return render_template("client_lock.html", err=err,
                           nxt=(request.args.get("next") or ""), active="client")


@app.route("/client/settings/lock", methods=["POST"])
@account_required(allow_pending=True)
def client_settings_lock():
    """تشغيل/إطفاء قفل التطبيق — الإطفاء محتاج نفس الرقم السري."""
    acc = current_account()
    action = (request.form.get("action") or "").strip()
    pin = (request.form.get("pin") or "").strip()
    pin2 = (request.form.get("pin2") or "").strip()
    if action == "off":
        if not (acc["app_lock_hash"] or "").strip():
            flash("قفل التطبيق مش مشغّل أصلاً", "err")
        elif not verify_pin(pin, acc["app_lock_hash"]):
            flash("الرقم السري غلط — القفل لسه شغال", "err")
        else:
            with get_conn() as conn:
                conn.execute("UPDATE accounts SET app_lock_hash=NULL WHERE id=?", (acc["id"],))
            session.pop("lock_ok_at", None)
            flash("قفل التطبيق اتقفل خلاص", "ok")
        return redirect(url_for("client_settings") + "#lock")
    if not (pin.isdigit() and 4 <= len(pin) <= 6):
        flash("الرقم السري لازم يكون من ٤ لـ ٦ أرقام", "err")
    elif pin != pin2:
        flash("الرقمين مش زي بعض", "err")
    else:
        with get_conn() as conn:
            conn.execute("UPDATE accounts SET app_lock_hash=? WHERE id=?", (hash_pin(pin), acc["id"]))
        session["lock_ok_at"] = time.time()
        flash("قفل التطبيق شغّال — هيتطلب الرقم ده كل ما تفتح التطبيق", "ok")
    return redirect(url_for("client_settings") + "#lock")


@app.route("/client/programs")
def client_programs():
    """تاب البرامج: القائمة الكاملة (البوسترات) — الرئيسية بقت كارت واحد بس."""
    sections = [s for s in _program_sections(status="متاح") if s["count"]]
    return render_template("client_programs.html", sections=sections, active="client")


@app.route("/client/settings")
def client_settings():
    """شاشة إعدادات العميل: اللغة، الوضع الليلي، كلمة السر، التحديث، الإصدار."""
    return render_template("client_settings.html", active="client")


@app.route("/client/settings/password", methods=["POST"])
@account_required(allow_pending=True)
def client_settings_password():
    acc = current_account()
    cur = (request.form.get("current") or "").strip()
    new = (request.form.get("new") or "").strip()
    new2 = (request.form.get("new2") or "").strip()
    if not acc:
        flash("ادخل بحسابك الأول عشان تغير كلمة السر", "err")
    elif not verify_pin(cur, acc["pin_hash"]):
        flash("الرقم السري الحالي غلط", "err")
    elif not (new.isdigit() and 4 <= len(new) <= 8):
        flash("الرقم السري الجديد لازم يكون من ٤ لـ ٨ أرقام", "err")
    elif new != new2:
        flash("الرقمين مش زي بعض", "err")
    else:
        with get_conn() as conn:
            conn.execute("UPDATE accounts SET pin_hash=? WHERE id=?", (hash_pin(new), acc["id"]))
        flash("الرقم السري اتغير — استخدمه في الدخول بعد كده", "ok")
    return redirect(url_for("client_settings") + "#password")


@app.route("/client/settings/email", methods=["POST"])
def client_settings_email():
    """العميل القديم بيظبّط إيميل وباسورد يدخل بيهم زي المكتب."""
    acc = current_account()
    email = (request.form.get("email") or "").strip()
    en = norm_email(email)
    pwd = (request.form.get("pwd") or "").strip()
    pwd2 = (request.form.get("pwd2") or "").strip()
    if not acc:
        flash("ادخل بحسابك الأول", "err")
        return redirect(url_for("client_login"))
    if not (en and "@" in en and "." in en.split("@")[-1] and len(en) >= 6):
        flash("اكتب إيميل صحيح", "err")
        return redirect(url_for("client_settings") + "#email")
    if len(pwd) < 6:
        flash("الباسورد لازم ٦ حروف أو أرقام على الأقل", "err")
        return redirect(url_for("client_settings") + "#email")
    if pwd != pwd2:
        flash("الباسوردين مش زي بعض", "err")
        return redirect(url_for("client_settings") + "#email")
    conn = get_conn()
    other = conn.execute("SELECT id FROM accounts WHERE email_norm=? AND id<>?",
                         (en, acc["id"])).fetchone()
    if other:
        flash("الإيميل ده متسجل بحساب تاني", "err")
        return redirect(url_for("client_settings") + "#email")
    with conn:
        conn.execute("UPDATE accounts SET email=?, email_norm=?, pwd_hash=? WHERE id=?",
                     (email, en, hash_pwd(pwd), acc["id"]))
    flash("تم — تقدر تدخل بالإيميل والباسورد من دلوقتي", "ok")
    return redirect(url_for("client_settings") + "#email")


@app.route("/client/account")
@account_required(allow_pending=True)
def client_account():
    acc = g.account
    st = settings()
    bookings = _account_bookings(acc)
    reqs = [{"r": r, "bd": _request_estimate(r, st)} for r in _account_requests(acc)]
    docs_map = docmod.states_for(get_conn(),
                                 [b["id"] for b in bookings]
                                 + [it["r"]["booking_id"] for it in reqs if it["r"]["booking_id"]])
    live = [b for b in bookings if b["status"] != "ملغي"]
    totals = {
        "count": len(live),
        "total": sum(int(b["total"] or 0) for b in live),
        "paid": sum(int(b["paid_amount"] or 0) for b in live),
        "remaining": sum(int(b["remaining"] or 0) for b in live),
    }
    return render_template("client_account.html", st=st, acc=acc, bookings=bookings,
                           reqs=reqs, totals=totals, docs_map=docs_map, active="client")


def _own_booking(bid):
    """حجز العميل نفسه فقط — أي حجز تاني بيرجع None."""
    acc = g.account
    row = _booking_full(bid)
    if not row or not acc["customer_id"]:
        return None
    if row["customer_id"] != acc["customer_id"]:
        return None
    return row


@app.route("/client/booking/<int:bid>")
@account_required
def client_booking(bid):
    row = _own_booking(bid)
    if not row:
        flash("الحجز ده مش موجود في حسابك", "err")
        return redirect(url_for("client_account"))
    payments = get_conn().execute(
        "SELECT * FROM payments WHERE booking_id=? ORDER BY id", (bid,)).fetchall()
    return render_template("client_booking.html", st=settings(), acc=g.account,
                           b=row, payments=payments,
                           docs=docmod.state(get_conn(), bid, g.account["id"]), active="client")


@app.route("/client/booking/<int:bid>/receipt.pdf")
@account_required
def client_receipt(bid):
    row = _own_booking(bid)
    if not row:
        flash("الحجز ده مش موجود في حسابك", "err")
        return redirect(url_for("client_account"))
    ctx = _doc_context(bid)
    if not ctx:
        return redirect(url_for("client_account"))
    customer, program, booking, breakdown = ctx
    name = f"receipt-{booking['code']}.pdf"
    path = os.path.join(OUT_DIR, name)
    pdf_docs.build_receipt(path, customer, program, booking, breakdown, settings())
    return send_file(path, mimetype="application/pdf", as_attachment=False, download_name=name)


# ------------------------------------------------------------------ مستندات الحجز
# المكتب بس (وصاحب الحجز نفسه) بيشوف الصور. مفيش أي لينك عام على أي صورة،
# والمجلد بتاعها بره static.

def _doc_response(doc, thumb=False):
    name = doc["thumb"] if (thumb and doc["thumb"]) else doc["filename"]
    path = os.path.join(docmod.DOC_DIR, os.path.basename(name or ""))
    if not name or not os.path.exists(path):
        abort(404)
    resp = send_file(path, mimetype="image/jpeg", conditional=True)
    resp.headers["Cache-Control"] = "private, no-store"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    return resp


def _own_doc(doc_id):
    """مستند العميل نفسه فقط — أي مستند تاني بيرجع None."""
    doc = docmod.get_doc(get_conn(), doc_id)
    if not doc:
        return None
    if doc["account_id"] != g.account["id"]:
        return None
    if not _own_booking(doc["booking_id"]):
        return None
    return doc


@app.route("/client/booking/<int:bid>/documents", methods=["GET", "POST"])
@account_required
def client_documents(bid):
    """خطوة المستندات بعد موافقة المكتب على الطلب."""
    row = _own_booking(bid)
    if not row:
        flash("الحجز ده مش موجود في حسابك", "err")
        return redirect(url_for("client_account"))
    conn = get_conn()
    acc = g.account
    if request.method == "POST":
        action = (request.form.get("action") or "upload").strip()
        if action == "nationality":
            docmod.set_egyptian(conn, bid, acc["id"],
                                (request.form.get("egyptian") or "1") == "1")
            flash("تم الحفظ", "ok")
        else:
            ok, msg = docmod.save_upload(conn, bid, acc["id"],
                                         (request.form.get("kind") or "").strip(),
                                         request.files.get("file"))
            flash(msg, "ok" if ok else "err")
        return redirect(url_for("client_documents", bid=bid))
    state = docmod.state(conn, bid, acc["id"])
    if not state["required"]:
        flash("الحجز ده مش محتاج مستندات", "err")
        return redirect(url_for("client_booking", bid=bid))
    return render_template("client_documents.html", st=settings(), acc=acc, b=row,
                           state=state, kinds=docmod.KINDS,
                           max_mb=docmod.MAX_UPLOAD_BYTES // (1024 * 1024), active="client")


@app.route("/client/documents/<int:did>/file")
@account_required
def client_document_file(did):
    doc = _own_doc(did)
    if not doc:
        abort(404)
    return _doc_response(doc)


@app.route("/client/documents/<int:did>/thumb")
@account_required
def client_document_thumb(did):
    doc = _own_doc(did)
    if not doc:
        abort(404)
    return _doc_response(doc, thumb=True)


@app.route("/documents/<int:did>/file")
def office_document_file(did):
    """المكتب: الصورة كاملة (الصفحة دي مقفولة على PIN المكتب)."""
    doc = docmod.get_doc(get_conn(), did)
    if not doc:
        abort(404)
    return _doc_response(doc)


@app.route("/documents/<int:did>/thumb")
def office_document_thumb(did):
    doc = docmod.get_doc(get_conn(), did)
    if not doc:
        abort(404)
    return _doc_response(doc, thumb=True)


@app.route("/client/request", methods=["GET", "POST"])
@account_required(allow_pending=True)
def client_request():
    acc = g.account
    st = settings()
    progs = _programs(status="متاح")

    ex_map = {p["id"]: program_extras(p) for p in progs}
    poster_names = {r["id"]: (r["title"] or "").strip()
                    for r in get_conn().execute("SELECT id, title FROM posters").fetchall()}

    if request.method != "POST":
        return render_template("client_request.html", st=st, progs=progs, errors={},
                               extras=ex_map, poster_names=poster_names, form={},
                               acc=acc, active="client")

    conn = get_conn()
    f = request.form
    pid = _int(f.get("program_id"))
    program = conn.execute("SELECT * FROM programs WHERE id=?", (pid,)).fetchone()
    occupancy = f.get("occupancy", "double")
    travelers = max(1, min(20, _int(f.get("travelers"), 1)))
    children = max(0, min(10, _int(f.get("children"))))
    infants = max(0, min(10, _int(f.get("infants"))))
    notes = (f.get("notes") or "").strip()[:500]
    # نية الدفع فقط — مفيش أي دفعة بتتسجل من هنا
    pay_now = max(0, min(10_000_000, _int(f.get("pay_now"))))
    pay_later = max(0, min(10_000_000, _int(f.get("pay_later"))))

    errors = {}
    if not program or program["status"] != "متاح":
        errors["program"] = "اختار برنامج من القايمة"
    if occupancy not in pricing.OCCUPANCY:
        errors["occupancy"] = "اختار نوع الغرفة"
    if not errors and conn.execute(
            "SELECT 1 FROM booking_requests WHERE account_id=? AND program_id=? AND status='pending'",
            (acc["id"], pid)).fetchone():
        errors["program"] = "عندك طلب تحت المراجعة لنفس البرنامج"

    if errors:
        return render_template("client_request.html", st=st, progs=progs, errors=errors,
                               extras=ex_map, poster_names=poster_names, form=f,
                               acc=acc, active="client")

    with conn:
        conn.execute(
            """INSERT INTO booking_requests(account_id, program_id, occupancy, travelers,
               children, infants, notes, pay_now, pay_later, status, created_at)
               VALUES (?,?,?,?,?,?,?,?,?, 'pending', ?)""",
            (acc["id"], pid, occupancy, travelers, children, infants, notes,
             pay_now, pay_later, tz.now().isoformat(timespec="seconds")))
    flash("تم إرسال طلبك — المكتب هيراجعه ويتواصل معاك", "ok")
    return redirect(url_for("client_account"))




# ------------------------------------------------------------------ المكتب: الحسابات والطلبات
@app.route("/accounts")
def accounts_page():
    conn = get_conn()
    status = (request.args.get("status") or "").strip()
    q = (request.args.get("q") or "").strip()
    where, params = [], []
    if status:
        where.append("a.status = ?")
        params.append(status)
    if q:
        where.append("(a.name LIKE ? OR a.phone LIKE ?)")
        params += [f"%{q}%", f"%{q}%"]
    sql = """SELECT a.*,
                    (SELECT COUNT(*) FROM bookings b WHERE b.customer_id = a.customer_id) AS bookings,
                    (SELECT COALESCE(SUM(b.remaining),0) FROM bookings b
                     WHERE b.customer_id = a.customer_id AND b.status != 'ملغي') AS remaining,
                    (SELECT COUNT(*) FROM booking_requests r WHERE r.account_id = a.id) AS requests
             FROM accounts a"""
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY CASE a.status WHEN 'pending' THEN 0 ELSE 1 END, a.id DESC"
    rows = conn.execute(sql, params).fetchall()
    counts = {r["status"]: r["n"] for r in conn.execute(
        "SELECT status, COUNT(*) n FROM accounts GROUP BY status").fetchall()}
    return render_template("accounts.html", rows=rows, status=status, q=q,
                           counts=counts, active="accounts")


@app.route("/accounts/<int:aid>/status", methods=["POST"])
def account_status(aid):
    new = (request.form.get("status") or "").strip()
    if new not in ("active", "pending", "suspended"):
        flash("حالة غير معروفة", "err")
        return redirect(url_for("accounts_page"))
    conn = get_conn()
    with conn:
        conn.execute("UPDATE accounts SET status=? WHERE id=?", (new, aid))
    flash({"active": "تم تنشيط الحساب", "suspended": "تم إيقاف الحساب",
           "pending": "الحساب رجع للمراجعة"}[new], "ok")
    return redirect(url_for("accounts_page"))


@app.route("/accounts/<int:aid>/reset-pin", methods=["POST"])
def account_reset_pin(aid):
    """المكتب بيحط رقم سري جديد للعميل اللي نسيه."""
    pin = (request.form.get("pin") or "").strip()
    if not (pin.isdigit() and len(pin) == 4):
        flash("الرقم السري لازم يكون ٤ أرقام", "err")
        return redirect(url_for("accounts_page"))
    conn = get_conn()
    with conn:
        conn.execute(
            "UPDATE accounts SET pin_hash=?, failed_count=0, locked_until=NULL WHERE id=?",
            (hash_pin(pin), aid))
    flash("تم تغيير الرقم السري — قول للعميل الرقم الجديد", "ok")
    return redirect(url_for("accounts_page"))


@app.route("/accounts/<int:aid>/password", methods=["POST"])
def account_set_password(aid):
    """المكتب بيعمل باسورد جديد للعميل اللي نسيه — من غير أي إيميلات."""
    pwd = (request.form.get("pwd") or "").strip()
    if len(pwd) < 6:
        flash("الباسورد لازم ٦ حروف أو أرقام على الأقل", "err")
        return redirect(url_for("accounts_page"))
    conn = get_conn()
    acc = conn.execute("SELECT * FROM accounts WHERE id=?", (aid,)).fetchone()
    if not acc:
        flash("الحساب مش موجود", "err")
        return redirect(url_for("accounts_page"))
    with conn:
        conn.execute(
            "UPDATE accounts SET pwd_hash=?, failed_count=0, locked_until=NULL WHERE id=?",
            (hash_pwd(pwd), aid))
    flash("تم تعيين باسورد جديد — قول للعميل الباسورد الجديد", "ok")
    return redirect(url_for("accounts_page"))


@app.route("/requests")
def requests_page():
    conn = get_conn()
    status = (request.args.get("status") or "pending").strip()
    sql = """SELECT r.*, a.name AS acc_name, a.phone AS acc_phone, a.status AS acc_status,
                    p.level, p.days, p.dates_text, p.price_double, p.price_triple, p.price_quad
             FROM booking_requests r
             JOIN accounts a ON a.id = r.account_id
             JOIN programs p ON p.id = r.program_id"""
    params = ()
    if status:
        sql += " WHERE r.status = ?"
        params = (status,)
    sql += " ORDER BY r.id DESC"
    rows = conn.execute(sql, params).fetchall()
    st = settings()
    items = [{"r": r, "bd": _request_estimate(r, st)} for r in rows]
    counts = {r["status"]: r["n"] for r in conn.execute(
        "SELECT status, COUNT(*) n FROM booking_requests GROUP BY status").fetchall()}
    docs_map = docmod.states_for(conn, [it["r"]["booking_id"] for it in items
                                        if it["r"]["booking_id"]])
    return render_template("requests.html", items=items, status=status, counts=counts,
                           docs_map=docs_map, active="requests")


@app.route("/requests/<int:rid>/approve", methods=["POST"])
def request_approve(rid):
    conn = get_conn()
    r = conn.execute("SELECT * FROM booking_requests WHERE id=?", (rid,)).fetchone()
    if not r or r["status"] != "pending":
        flash("الطلب مش موجود أو اتنفذ قبل كده", "err")
        return redirect(url_for("requests_page"))
    program = conn.execute("SELECT * FROM programs WHERE id=?", (r["program_id"],)).fetchone()
    acc = conn.execute("SELECT * FROM accounts WHERE id=?", (r["account_id"],)).fetchone()
    if not program or not acc:
        flash("بيانات الطلب ناقصة", "err")
        return redirect(url_for("requests_page"))

    st = settings()
    bd = pricing.calculate(program, r["occupancy"], r["travelers"], r["children"],
                           r["infants"], 0, False, st, program_extras(program))
    cust_id = acc["customer_id"]
    with conn:
        if not cust_id:
            cur = conn.execute("INSERT INTO customers(name, phone) VALUES (?,?)",
                               (acc["name"], acc["phone"]))
            cust_id = cur.lastrowid
            conn.execute("UPDATE accounts SET customer_id=? WHERE id=?", (cust_id, acc["id"]))
        note = (r["notes"] or "").strip()
        try:
            pn, pl = int(r["pay_now"] or 0), int(r["pay_later"] or 0)
        except (KeyError, IndexError):
            pn = pl = 0
        if pn or pl:
            line = f"نية الدفع من العميل: {pn:,} دلوقتي / {pl:,} بعدين"
            note = (note + "\n" + line) if note else line
        booking_id, code = _insert_booking(
            conn, cust_id, program, r["occupancy"], bd, tz.today().isoformat(),
            pricing.default_due_date(), 0, note)
        conn.execute(
            "UPDATE booking_requests SET status='approved', booking_id=?, decided_at=? WHERE id=?",
            (booking_id, tz.now().isoformat(timespec="seconds"), rid))
        # الموافقة على طلب حجز معناها إن العميل ده عميل حقيقي — الحساب بيتفتح
        if acc["status"] == "pending":
            conn.execute("UPDATE accounts SET status='active' WHERE id=?", (acc["id"],))
    docmod.ensure_set(conn, booking_id, acc["id"])
    flash(f"تمت الموافقة على طلب {acc['name']} — حجز {code} · باقي مستندات العميل", "ok")
    return redirect(url_for("booking_view", bid=booking_id))


@app.route("/requests/<int:rid>/reject", methods=["POST"])
def request_reject(rid):
    conn = get_conn()
    reason = (request.form.get("reason") or "").strip()[:300]
    with conn:
        conn.execute(
            """UPDATE booking_requests SET status='rejected', reject_reason=?, decided_at=?
               WHERE id=? AND status='pending'""",
            (reason, tz.now().isoformat(timespec="seconds"), rid))
    flash("تم رفض الطلب", "ok")
    return redirect(url_for("requests_page"))


# ------------------------------------------------------------------ معرض البوسترات
POSTER_DIR = os.path.join(dbm.DATA_DIR, "posters")
POSTER_MAX_BYTES = 12 * 1024 * 1024
POSTER_TYPES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}

# سعر الطفل والرضيع وتذكرة الطيران زي ما هو مطبوع على كل بوستر —
# المصدر صورة البوستر نفسها، مش رقم عام. البوستر اللي فيه سعرين حسب خط السير
# بيطلع السعرين، واللي فيه سعرين حسب الموسم (شعبان / رمضان) بيطلع مجموعتين.
POSTER_EXTRAS = {
    "seed-issue7-ramadan.jpg": [
        {"season": "", "child": 44000, "infant": 25000,
         "tickets": [{"route": "ق – جدة – مدينة – ق أو العكس", "value": 25000}]},
    ],
    "20261224-104553-e874a8a7.jpg": [
        {"season": "", "child": 32000, "infant": 16000,
         "tickets": [{"route": "ق – جدة – ق", "value": 14500},
                     {"route": "ق – جدة – مدينة – ق", "value": 17000}]},
    ],
    "20261224-104611-74d8524f.jpg": [
        {"season": "", "child": 32000, "infant": 16000,
         "tickets": [{"route": "ق – جدة – مدينة – ق أو العكس", "value": 16500}]},
    ],
    "20261224-104619-5f99e897.jpg": [
        {"season": "", "child": 37000, "infant": 21000,
         "tickets": [{"route": "ق – جدة – ق", "value": 20000},
                     {"route": "ق – جدة – مدينة – ق", "value": 22000}]},
    ],
    "20261224-104627-d786f366.jpg": [
        {"season": "شعبان", "child": 32000, "infant": 16000,
         "tickets": [{"route": "ق – جدة – ق", "value": 14500},
                     {"route": "ق – جدة – مدينة – ق", "value": 17000}]},
        {"season": "شعبان / رمضان", "child": 37000, "infant": 21000,
         "tickets": [{"route": "ق – جدة – مدينة – ق", "value": 21000}]},
    ],
}


def poster_extras(row):
    """بيانات الطفل والرضيع والتذكرة الخاصة بالبوستر (أو فاضية لو مفيش)."""
    if not row:
        return []
    return POSTER_EXTRAS.get((row["filename"] or "").strip(), [])


def program_extras(program):
    """أسعار الطفل والرضيع والتذكرة الخاصة ببرنامج: من بوستره، وبموسمه، وبخط سيره.

    بيرجع None لو البرنامج مالوش بوستر معروف (ساعتها الحساب بيرجع للإعدادات العامة)،
    وبيرجع قيم None للأرقام اللي البوستر مش مطبوع فيها عشان مبتتخترعش.
    """
    if program is None:
        return None
    try:
        poster_id = program["poster_id"]
        dates = program["dates_text"] or ""
        itinerary = program["itinerary"] or ""
    except (KeyError, IndexError, TypeError):
        return None
    row = get_conn().execute("SELECT filename FROM posters WHERE id=?", (poster_id or 0,)).fetchone()
    groups = POSTER_EXTRAS.get(((row["filename"] if row else "") or "").strip(), [])
    if not groups:
        return None
    group = groups[0]
    if len(groups) > 1:
        for g in groups:
            season = g.get("season") or ""
            if ("رمضان" in season) == ("رمضان" in dates):
                group = g
                break
    tickets = group.get("tickets") or []
    ticket = None
    if len(tickets) == 1:
        ticket = tickets[0]
    elif tickets:
        want_madina = "مدينة" in itinerary
        for t in tickets:
            if ("مدينة" in t["route"]) == want_madina:
                ticket = t
                break
        if ticket is None:
            ticket = tickets[0]
    return {"child": group.get("child"), "infant": group.get("infant"),
            "ticket": ticket["value"] if ticket else None,
            "ticket_route": ticket["route"] if ticket else "",
            "season": group.get("season") or ""}


def _poster_dir() -> str:
    os.makedirs(POSTER_DIR, exist_ok=True)
    return POSTER_DIR


def _make_thumb(src: str, dest: str, size: int = 700) -> bool:
    try:
        from PIL import Image
        im = Image.open(src)
        im = im.convert("RGB")
        im.thumbnail((size, size))
        im.save(dest, "JPEG", quality=82 if size > 300 else 78)
        return True
    except Exception:
        return False


def _poster_row(pid: int):
    conn = get_conn()
    return conn.execute("SELECT * FROM posters WHERE id=?", (pid,)).fetchone()


@app.route("/posters")
def posters_page():
    conn = get_conn()
    rows = conn.execute("SELECT * FROM posters ORDER BY id DESC").fetchall()
    return render_template("posters.html", rows=rows, active="posters",
                           max_mb=POSTER_MAX_BYTES // (1024 * 1024))


@app.route("/posters/upload", methods=["POST"])
def posters_upload():
    f = request.files.get("image")
    title = (request.form.get("title") or "").strip()[:120]
    if not f or not f.filename:
        flash("اختار صورة الأول وبعدين اضغط رفع", "err")
        return redirect(url_for("posters_page"))
    ext = os.path.splitext(f.filename)[1].lower()
    if ext not in POSTER_TYPES:
        flash("الملف لازم يكون صورة بصيغة JPG أو PNG", "err")
        return redirect(url_for("posters_page"))
    data = f.stream.read(POSTER_MAX_BYTES + 1)
    if len(data) > POSTER_MAX_BYTES:
        flash(f"الصورة أكبر من {POSTER_MAX_BYTES // (1024 * 1024)} ميجا — صغّرها وارفعها تاني", "err")
        return redirect(url_for("posters_page"))
    try:
        import io
        from PIL import Image
        Image.open(io.BytesIO(data)).verify()
    except Exception:
        flash("الملف مش صورة سليمة — جرّب صورة تانية", "err")
        return redirect(url_for("posters_page"))
    stamp = tz.now().strftime("%Y%m%d-%H%M%S")
    name = f"{stamp}-{secrets.token_hex(4)}{ext}"
    folder = _poster_dir()
    path = os.path.join(folder, name)
    with open(path, "wb") as fh:
        fh.write(data)
    thumb = name.rsplit(".", 1)[0] + "-thumb.jpg"
    if not _make_thumb(path, os.path.join(folder, thumb)):
        thumb = None
    if not title:
        title = "بوستر " + tz.today().isoformat()
    conn = get_conn()
    with conn:
        conn.execute(
            "INSERT INTO posters(title, filename, thumb, mime, size_bytes, token, created_at)"
            " VALUES (?,?,?,?,?,?,?)",
            (title, name, thumb, POSTER_TYPES[ext], len(data), secrets.token_urlsafe(16),
             tz.now().isoformat(timespec="seconds")))
    flash("تم رفع البوستر", "ok")
    return redirect(url_for("posters_page"))


@app.route("/posters/<int:pid>")
def poster_view(pid):
    r = _poster_row(pid)
    if not r:
        abort(404)
    return render_template("poster_view.html", row=r, active="posters")


@app.route("/posters/<int:pid>/file")
def poster_file(pid):
    r = _poster_row(pid)
    if not r:
        abort(404)
    path = os.path.join(_poster_dir(), r["filename"])
    if not os.path.exists(path):
        abort(404)
    return send_file(path, mimetype=r["mime"] or "image/jpeg", conditional=True)


@app.route("/posters/<int:pid>/thumb")
def poster_thumb(pid):
    r = _poster_row(pid)
    if not r:
        abort(404)
    name = r["thumb"] or r["filename"]
    path = os.path.join(_poster_dir(), name)
    if not os.path.exists(path):
        path = os.path.join(_poster_dir(), r["filename"])
    if not os.path.exists(path):
        abort(404)
    w = request.args.get("w", type=int) or 0
    if w:
        w = max(40, min(w, 400))
        small = os.path.join(_poster_dir(), "small-%d-%s" % (w, os.path.basename(path)))
        if not os.path.exists(small) and not _make_thumb(path, small, size=w):
            return send_file(path, conditional=True)
        if os.path.exists(small):
            return send_file(small, conditional=True)
    return send_file(path, conditional=True)


@app.route("/client/thumb/<int:pid>")
def client_thumb(pid):
    """صورة مصغرة للبوستر على شاشة العميل — مسموحة من غير تسجيل دخول للمكتب."""
    return poster_thumb(pid)


@app.route("/posters/<int:pid>/download")
def poster_download(pid):
    r = _poster_row(pid)
    if not r:
        abort(404)
    path = os.path.join(_poster_dir(), r["filename"])
    if not os.path.exists(path):
        abort(404)
    ext = os.path.splitext(r["filename"])[1] or ".jpg"
    return send_file(path, as_attachment=True, download_name=f"{r['title']}{ext}")


@app.route("/posters/<int:pid>/delete", methods=["POST"])
def poster_delete(pid):
    r = _poster_row(pid)
    if not r:
        flash("البوستر مش موجود", "err")
        return redirect(url_for("posters_page"))
    conn = get_conn()
    used = conn.execute("SELECT COUNT(*) c FROM programs WHERE poster_id=?",
                        (pid,)).fetchone()["c"]
    if used:
        flash("مش هينفع نحذف البوستر ده — عليه %d برنامج. انقلهم لبوستر تاني من «تعديل البرنامج» وبعدين احذفه." % used, "err")
        return redirect(url_for("posters_page"))
    with conn:
        conn.execute("DELETE FROM posters WHERE id=?", (pid,))
    for name in (r["filename"], r["thumb"]):
        if not name:
            continue
        try:
            os.remove(os.path.join(_poster_dir(), name))
        except Exception:
            pass
    flash("تم حذف البوستر", "ok")
    return redirect(url_for("posters_page"))


@app.route("/client/poster/<token>")
def client_poster_file(token):
    """لينك عام للبوستر — يفتح من غير الرقم السري عشان تبعته للعميل."""
    conn = get_conn()
    r = conn.execute("SELECT * FROM posters WHERE token=?", (token,)).fetchone()
    if not r:
        abort(404)
    path = os.path.join(_poster_dir(), r["filename"])
    if not os.path.exists(path):
        abort(404)
    return send_file(path, mimetype=r["mime"] or "image/jpeg", conditional=True)


@app.route("/customers/<int:cid>/delete", methods=["POST"])
def customer_delete(cid):
    """حذف العميل مع حجوزاته ودفعاته وحساب العميل بتاعه."""
    conn = get_conn()
    row = conn.execute("SELECT * FROM customers WHERE id=?", (cid,)).fetchone()
    if not row:
        flash("العميل مش موجود", "err")
        return redirect(url_for("customers"))
    phone = (row["phone"] or "").strip()
    nb = conn.execute("SELECT COUNT(*) FROM bookings WHERE customer_id=?", (cid,)).fetchone()[0]
    # حساب العميل: اللي مربوط بالعميل ده بالنص، أو حساب لسه مش مربوط بأي عميل وبنفس الرقم.
    # حساب مربوط بعميل تاني ممنوع يتلمس حتى لو الرقم متكرر (رقم عيلة واحدة مثلاً).
    accs = conn.execute(
        "SELECT id FROM accounts WHERE customer_id=? "
        "OR (customer_id IS NULL AND phone<>'' AND phone=?)",
        (cid, phone)).fetchall()
    docmod.purge_bookings_of_customer(conn, cid)
    try:
        conn.execute("PRAGMA foreign_keys=OFF")
        try:
            with conn:
                conn.execute("UPDATE booking_requests SET booking_id=NULL WHERE booking_id IN "
                             "(SELECT id FROM bookings WHERE customer_id=?)", (cid,))
                conn.execute("DELETE FROM payments WHERE booking_id IN "
                             "(SELECT id FROM bookings WHERE customer_id=?)", (cid,))
                conn.execute("DELETE FROM bookings WHERE customer_id=?", (cid,))
                for a in accs:
                    conn.execute("DELETE FROM booking_requests WHERE account_id=?", (a["id"],))
                    conn.execute("DELETE FROM accounts WHERE id=?", (a["id"],))
                conn.execute("DELETE FROM customers WHERE id=?", (cid,))
        finally:
            conn.execute("PRAGMA foreign_keys=ON")
    except Exception:
        app.logger.exception("customer delete failed for id=%s", cid)
        flash("مش هينفع يتمسح العميل ده دلوقتي — فيه بيانات مرتبطة بيه. جرّب تاني، "
              "ولو المشكلة فضلت كلّم الدعم.", "err")
        return redirect(url_for("customers"))
    extra = []
    if nb:
        extra.append(f"{nb} حجز")
    if accs:
        extra.append("حساب العميل")
    msg = f"تم حذف العميل «{row['name']}»"
    if extra:
        msg += " ومعاه " + " و".join(extra)
    flash(msg, "ok")
    return redirect(url_for("customers"))


@app.route("/requests/<int:rid>/delete", methods=["POST"])
def request_delete(rid):
    conn = get_conn()
    r = conn.execute("SELECT * FROM booking_requests WHERE id=?", (rid,)).fetchone()
    if not r:
        flash("الطلب مش موجود", "err")
        return redirect(url_for("requests_page"))
    with conn:
        conn.execute("DELETE FROM booking_requests WHERE id=?", (rid,))
    flash("تم حذف الطلب", "ok")
    back = request.form.get("back") or "pending"
    return redirect(url_for("requests_page", status=back))


@app.route("/accounts/<int:aid>/delete", methods=["POST"])
def account_delete(aid):
    conn = get_conn()
    a = conn.execute("SELECT * FROM accounts WHERE id=?", (aid,)).fetchone()
    if not a:
        flash("الحساب مش موجود", "err")
        return redirect(url_for("accounts_page"))
    nreq = conn.execute("SELECT COUNT(*) FROM booking_requests WHERE account_id=?",
                        (aid,)).fetchone()[0]
    with conn:
        conn.execute("DELETE FROM booking_requests WHERE account_id=?", (aid,))
        conn.execute("DELETE FROM accounts WHERE id=?", (aid,))
    msg = f"تم حذف حساب «{a['name']}»"
    if nreq:
        msg += f" ومعاه {nreq} طلب"
    flash(msg, "ok")
    return redirect(url_for("accounts_page"))


# ------------------------------------------------------------------ صفحات الأخطاء


@app.errorhandler(404)
def _not_found(_e):
    return render_template("error.html", code=404, msg="الصفحة مش موجودة",
                           hint="يمكن اللينك قديم أو اتكتب غلط."), 404


@app.errorhandler(500)
def _server_error(_e):
    return render_template("error.html", code=500, msg="حصل خطأ غير متوقع",
                           hint="جرّب تحدّث الصفحة. لو المشكلة فضلت، اقفل التطبيق وشغّله تاني."), 500


# ------------------------------------------------------------------ تشغيل
def _open_browser(url):
    time.sleep(1.2)
    try:
        webbrowser.open(url)
    except Exception:
        pass



# ------------------------------------------------------------------ عنوان الشبكة + QR
def lan_ip():
    """عنوان اللابتوب على شبكة الواي فاي (عشان الموبايل يفتح التطبيق)."""
    ip = "127.0.0.1"
    try:
        import socket
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
        finally:
            s.close()
    except Exception:
        pass
    return ip


def lan_url(port=None):
    port = port or _int(os.environ.get("PORT"), 5055)
    return f"http://{lan_ip()}:{port}/"


def make_qr(url, path):
    """يحفظ QR للرابط. لو مكتبة qrcode مش موجودة، بيرجع False بهدوء."""
    try:
        import qrcode
    except Exception:
        return False
    try:
        img = qrcode.make(url)
        img.save(path)
        return True
    except Exception:
        return False


def print_qr_terminal(url):
    try:
        import qrcode
        qr = qrcode.QRCode(border=1)
        qr.add_data(url)
        qr.make(fit=True)
        qr.print_ascii(invert=True)
    except Exception:
        pass


def main():
    port = _int(os.environ.get("PORT"), 5055)
    url = lan_url(port)
    qr_path = os.path.join(BASE_DIR, "static", "img", "lan-qr.png")
    make_qr(url, qr_path)
    if os.environ.get("NO_BROWSER") != "1":
        threading.Thread(target=_open_browser, args=(f"http://127.0.0.1:{port}/",),
                         daemon=True).start()
    print("=" * 58)
    print("  مكتب 3M للسياحة — التطبيق يعمل الآن")
    print(f"  على اللاب:      http://127.0.0.1:{port}/")
    print(f"  على الموبايل:   {url}")
    print("  (الموبايل لازم يكون على نفس شبكة الواي فاي بتاعة اللاب)")
    print("  للإغلاق: اضغط Ctrl+C")
    print("=" * 58)
    print_qr_terminal(url)
    app.run(host="0.0.0.0", port=port, debug=False, use_reloader=False)


_start_backup_thread()


if __name__ == "__main__":
    main()