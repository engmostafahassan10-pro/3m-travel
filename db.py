# -*- coding: utf-8 -*-
"""قاعدة البيانات (SQLite) والبيانات الأساسية لمكتب 3M للسياحة."""
from __future__ import annotations

import os
import sqlite3

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("DATA_DIR") or os.path.join(BASE_DIR, "data")
DB_PATH = os.path.join(DATA_DIR, "3m.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS customers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    phone TEXT,
    passport_no TEXT,
    referral TEXT,
    notes TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS programs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    issue TEXT NOT NULL,
    level TEXT NOT NULL,
    days INTEGER,
    itinerary TEXT,
    dates_text TEXT,
    makkah_hotel TEXT,
    madinah_hotel TEXT,
    price_double INTEGER DEFAULT 0,
    price_triple INTEGER DEFAULT 0,
    price_quad INTEGER DEFAULT 0,
    sort_order INTEGER DEFAULT 0,
    status TEXT DEFAULT 'متاح',
    poster_id INTEGER,
    active INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS bookings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT UNIQUE,
    customer_id INTEGER REFERENCES customers(id),
    program_id INTEGER REFERENCES programs(id),
    occupancy TEXT DEFAULT 'double',
    travelers INTEGER DEFAULT 1,
    children INTEGER DEFAULT 0,
    infants INTEGER DEFAULT 0,
    tickets INTEGER DEFAULT 0,
    visit_discount INTEGER DEFAULT 0,
    unit_price INTEGER DEFAULT 0,
    extras_total INTEGER DEFAULT 0,
    total INTEGER DEFAULT 0,
    deposit_percent INTEGER DEFAULT 60,
    deposit_amount INTEGER DEFAULT 0,
    paid_amount INTEGER DEFAULT 0,
    remaining INTEGER DEFAULT 0,
    booking_date TEXT,
    due_date TEXT,
    status TEXT DEFAULT 'جديد',
    notes TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS accounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id INTEGER REFERENCES customers(id),
    name TEXT NOT NULL,
    phone TEXT NOT NULL,
    phone_norm TEXT NOT NULL UNIQUE,
    pin_hash TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    failed_count INTEGER DEFAULT 0,
    locked_until TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    last_login_at TEXT
);

CREATE TABLE IF NOT EXISTS booking_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id INTEGER NOT NULL REFERENCES accounts(id),
    program_id INTEGER NOT NULL REFERENCES programs(id),
    occupancy TEXT NOT NULL DEFAULT 'double',
    travelers INTEGER DEFAULT 1,
    children INTEGER DEFAULT 0,
    infants INTEGER DEFAULT 0,
    notes TEXT,
    status TEXT NOT NULL DEFAULT 'pending',
    booking_id INTEGER REFERENCES bookings(id),
    reject_reason TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    decided_at TEXT
);

CREATE TABLE IF NOT EXISTS posters (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    filename TEXT NOT NULL,
    thumb TEXT,
    mime TEXT,
    size_bytes INTEGER DEFAULT 0,
    token TEXT UNIQUE,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS document_sets (
    booking_id INTEGER PRIMARY KEY REFERENCES bookings(id) ON DELETE CASCADE,
    account_id INTEGER NOT NULL,
    egyptian INTEGER DEFAULT 1,
    created_at TEXT,
    completed_at TEXT
);

CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    booking_id INTEGER NOT NULL REFERENCES bookings(id) ON DELETE CASCADE,
    account_id INTEGER NOT NULL,
    kind TEXT NOT NULL,
    filename TEXT NOT NULL,
    thumb TEXT,
    mime TEXT,
    size_bytes INTEGER DEFAULT 0,
    orig_bytes INTEGER DEFAULT 0,
    uploaded_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    booking_id INTEGER REFERENCES bookings(id) ON DELETE CASCADE,
    amount INTEGER NOT NULL,
    paid_at TEXT,
    note TEXT
);
"""

TERMS_INCLUDE = """١- التأشيرة والإقامة بمكة المكرمة والمدينة المنورة والزيارات والانتقالات بأتوبيسات حديثة مكيفة.
٢- تذكرة الطيران والباركود التنظيمي ومشرف مرافق للمجموعة طوال الرحلة.
٣- سعر الطفل بدون سرير من سنتين إلى ١٢ سنة (٤٤٠٠٠) جنيه، والرضيع أقل من سنتين (٢٥٠٠٠) جنيه.
٤- الزيارة العائلية والأعمال خصم ٨٥٠٠ جنيه.
٥- سعر تذكرة ق - جدة - مدينة - ق أو العكس (٢٥٠٠٠) جنيه، وسعر الريال ١٤.٤٠، وأي زيادة فيه أو في الريال ستضاف على البرنامج.
٦- التسكين بالمستوى الاقتصادي رباعي وخماسي لرحلات رمضان، والاقتصادي المميز رباعي."""

TERMS_DOCS = """١- جواز سفر صالح لمدة عام على الأقل قبل السفر.
٢- عدد ٢ صورة خلفية بيضاء.
٣- تصريح سفر لمن هم في سن التجنيد أو من يطلب منه ذلك.
٤- مقدم الحجز ٦٠٪ من قيمة البرنامج."""

DEFAULT_SETTINGS = {
    "company_ar": "مكتب 3M للسياحة",
    "company_en": "3M TRAVEL",
    "tagline": "الحج والعمرة | تأشيرات وإقامة وانتقالات ومرشدين",
    "contact_name": "حسن أبو الحسن",
    "contact_name2": "م/مصطفى حسن",
    "facebook_url": "https://www.facebook.com/share/1H7e8U5Vnn/",
    "phone1": "01008781918",
    "phone2": "01118052685",
    "phone3": "01110031959",
    "address": "القاهرة - مصر",
    "deposit_percent": "60",
    "price_child_no_bed": "44000",
    "price_infant": "25000",
    "visit_discount": "8500",
    "price_ticket": "25000",
    "sar_rate": "14.40",
    "terms_include": TERMS_INCLUDE,
    "terms_docs": TERMS_DOCS,
    "logo_path": "static/img/logo.png",
    "digits_style": "arabic",
    "signup_mode": "approval",
    "office_recovery_hash": "",
    "office_pin": "",
    "admin_email": "",
    "admin_password_hash": "",
}

SEED_PROGRAMS = [
    # level, days, itinerary, dates, makkah, madinah, double, triple, quad
    ("اقتصادي", 15, "ق - مدينة - جدة - ق", "2 رمضان / العودة 16 رمضان",
     "أبراج الوحدة", "مجموعة الزهراء منازل الرحمة", 72000, 64000, 58500),
    ("اقتصادي مميز", 15, "ق - مدينة - جدة - ق", "2 رمضان / العودة 16 رمضان",
     "شرفة الطلائع - قصر العليان جراند", "مجموعة الزهراء منازل الرحمة", 76000, 66000, 62000),
    ("اقتصادي", 35, "ق - مدينة - جدة - ق", "7 رمضان / العودة 7 شوال",
     "أبراج الوحدة", "مجموعة الزهراء منازل الرحمة", 107000, 88000, 75000),
    ("اقتصادي", 35, "ق - مدينة - جدة - ق", "6 أو 7 رمضان / العودة 10 شوال",
     "أبراج الوحدة", "مجموعة الزهراء منازل الرحمة", 102000, 84000, 73000),
    ("اقتصادي مميز", 35, "ق - مدينة - جدة - ق", "6 أو 7 رمضان / العودة 10 شوال",
     "شرفة الطلائع - قصر العليان جراند", "مجموعة الزهراء منازل الرحمة", 116000, 94000, 84000),
    ("اقتصادي", 27, "ق - مدينة - جدة - ق", "13 رمضان / العودة 10 شوال",
     "أبراج الوحدة", "مجموعة الزهراء منازل الرحمة", 94000, 79000, 69000),
    ("اقتصادي مميز", 27, "ق - مدينة - جدة - ق", "13 رمضان / العودة 10 شوال",
     "شرفة الطلائع - قصر العليان جراند", "مجموعة الزهراء منازل الرحمة", 105000, 87000, 77000),
]


def connect(path: str = DB_PATH) -> sqlite3.Connection:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(path: str = DB_PATH) -> None:
    conn = connect(path)
    with conn:
        conn.executescript(SCHEMA)
        conn.executescript("""
            CREATE INDEX IF NOT EXISTS idx_bookings_customer ON bookings(customer_id);
            CREATE INDEX IF NOT EXISTS idx_requests_status ON booking_requests(status);
            CREATE INDEX IF NOT EXISTS idx_accounts_status ON accounts(status);
            CREATE INDEX IF NOT EXISTS idx_posters_created ON posters(id DESC);
            CREATE INDEX IF NOT EXISTS idx_documents_booking ON documents(booking_id);
            CREATE INDEX IF NOT EXISTS idx_documents_account ON documents(account_id);
        """)
        for key, value in DEFAULT_SETTINGS.items():
            conn.execute("INSERT OR IGNORE INTO settings(key, value) VALUES (?,?)", (key, value))
        # الأعمدة اللي اتضافت بعد أول نسخة من قاعدة البيانات
        try:
            cols = {r[1] for r in conn.execute("PRAGMA table_info(booking_requests)")}
            if "notified_at" not in cols:
                conn.execute("ALTER TABLE booking_requests ADD COLUMN notified_at TEXT")
            # نية الدفع: العميل بيقول هيدفع كام دلوقتي وكام بعدين — مش دفعة مسجلة
            if "pay_now" not in cols:
                conn.execute("ALTER TABLE booking_requests ADD COLUMN pay_now INTEGER DEFAULT 0")
            if "pay_later" not in cols:
                conn.execute("ALTER TABLE booking_requests ADD COLUMN pay_later INTEGER DEFAULT 0")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_requests_notified ON booking_requests(status, notified_at)")
        except Exception:
            pass
        # قفل التطبيق الاختياري (PIN) لكل حساب
        try:
            accols = {r[1] for r in conn.execute("PRAGMA table_info(accounts)")}
            if "app_lock_hash" not in accols:
                conn.execute("ALTER TABLE accounts ADD COLUMN app_lock_hash TEXT")
            # حساب العميل بقى بإيميل وباسورد زي المكتب (والـPIN يفضل خيار دخول سريع)
            if "email" not in accols:
                conn.execute("ALTER TABLE accounts ADD COLUMN email TEXT")
            if "email_norm" not in accols:
                conn.execute("ALTER TABLE accounts ADD COLUMN email_norm TEXT")
            if "pwd_hash" not in accols:
                conn.execute("ALTER TABLE accounts ADD COLUMN pwd_hash TEXT")
            conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_accounts_email ON accounts(email_norm)")
        except Exception:
            pass
        # ترقية قواعد البيانات القديمة: عمود الحالة
        cols = [r[1] for r in conn.execute("PRAGMA table_info(programs)").fetchall()]
        if "status" not in cols:
            conn.execute("ALTER TABLE programs ADD COLUMN status TEXT DEFAULT 'متاح'")
        if "poster_id" not in cols:
            conn.execute("ALTER TABLE programs ADD COLUMN poster_id INTEGER")
        assign_poster_sections(conn)
        conn.execute(
            """UPDATE programs SET status = CASE WHEN COALESCE(active,1)=0 THEN 'منتهي' ELSE 'متاح' END
               WHERE status IS NULL OR status = ''""")
        n = conn.execute("SELECT COUNT(*) FROM programs").fetchone()[0]
        if n == 0:
            for i, row in enumerate(SEED_PROGRAMS, start=1):
                conn.execute(
                    """INSERT INTO programs
                       (issue, level, days, itinerary, dates_text, makkah_hotel, madinah_hotel,
                        price_double, price_triple, price_quad, sort_order, active)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,1)""",
                    ("الإصدار السابع", *row, i),
                )
    conn.close()


def assign_poster_sections(conn) -> int:
    """يربط كل برنامج بالبوستر اللي اتقرأ منه، مرة واحدة بس (الصفوف اللي poster_id فاضي)."""
    posters = {}
    try:
        for r in conn.execute("SELECT id, title FROM posters").fetchall():
            posters[(r["title"] or "").strip()] = r["id"]
    except sqlite3.OperationalError:
        return 0
    if not posters:
        return 0

    def poster_id(title):
        return posters.get(title.strip())

    I6J = poster_id("الإصدار السادس — يناير")
    I6S_UPD = poster_id("تحديث الإصدار السادس — شعبان / رمضان")
    I7 = poster_id("الإصدار السابع — رحلات رمضان")
    I7_UPD = poster_id("تحديث الإصدار السابع — رمضان المعظم")
    I8 = poster_id("الإصدار الثامن — مارس / شوال")

    changed = 0
    rows = conn.execute(
        "SELECT id, issue, days, level FROM programs WHERE poster_id IS NULL").fetchall()
    for r in rows:
        issue = (r["issue"] or "").strip()
        days = r["days"] or 0
        target = None
        if "الثامن" in issue:
            target = I8
        elif "يناير" in issue:
            target = I6J
        elif "تحديث" in issue:
            target = I6S_UPD
        elif issue == "الإصدار السابع":
            new_only = days == 25 or "نجوم" in (r["level"] or "")
            target = I7_UPD if new_only else I7
        if target:
            conn.execute("UPDATE programs SET poster_id=? WHERE id=?", (target, r["id"]))
            changed += 1
    return changed


def get_settings(conn) -> dict:
    rows = conn.execute("SELECT key, value FROM settings").fetchall()
    data = dict(DEFAULT_SETTINGS)
    data.update({r["key"]: r["value"] for r in rows})
    return data


def save_settings(conn, values: dict) -> None:
    with conn:
        for key, value in values.items():
            conn.execute(
                "INSERT INTO settings(key, value) VALUES (?,?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, str(value)),
            )
