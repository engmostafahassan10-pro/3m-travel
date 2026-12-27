"""تحويل أوقات المكتب القديمة من توقيت السيرفر (UTC) لتوقيت القاهرة — مرة واحدة بس.

بيتسجل مفتاح tz_local في الإعدادات بعد ما يشتغل، فلو اتشغل تاني مبيعملش حاجة.
"""
import os
import sqlite3
import sys
from datetime import datetime, timedelta

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
import tzutil as tz  # noqa: E402

DB = os.path.join(BASE, "data", "3m.db")

COLS = {
    "customers": ["created_at"],
    "accounts": ["created_at", "locked_until", "last_login_at"],
    "booking_requests": ["created_at", "decided_at"],
    "documents": ["uploaded_at"],
    "document_sets": ["created_at", "completed_at"],
    "posters": ["created_at"],
    "payments": ["paid_at"],
    "bookings": ["created_at"],
}


def _shift(value, delta):
    if not value:
        return None
    text = str(value).strip()
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(text, fmt)
        except ValueError:
            continue
        return (dt + delta).strftime(fmt)
    return None


def main():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    done = con.execute("SELECT value FROM settings WHERE key='tz_local'").fetchone()
    if done and str(done["value"]).strip() == "1":
        print("already local — skip")
        con.close()
        return
    delta = tz.offset_now()
    print("offset:", delta)
    changed = 0
    for table, cols in COLS.items():
        try:
            rows = con.execute(f"SELECT id, {', '.join(cols)} FROM {table}").fetchall()
        except sqlite3.OperationalError as exc:
            print("skip", table, exc)
            continue
        for row in rows:
            sets, vals = [], []
            for col in cols:
                new = _shift(row[col], delta)
                if new and new != row[col]:
                    sets.append(f"{col}=?")
                    vals.append(new)
            if sets:
                con.execute(f"UPDATE {table} SET {', '.join(sets)} WHERE id=?", (*vals, row["id"]))
                changed += 1
    con.execute("INSERT INTO settings(key, value) VALUES('tz_local','1') "
                "ON CONFLICT(key) DO UPDATE SET value='1'")
    con.commit()
    con.close()
    print("rows shifted:", changed)
    print("TIMES_LOCAL_DONE")


if __name__ == "__main__":
    main()
