"""يظبط برامج بوستر رمضان على اللي مطبوع في البوستر بالظبط، وينضّف بيانات التجربة.

بيتشتغل مرة واحدة وبيبقى آمن لو اشتغل تاني.
الاستخدام: python3 tools/fix_ramadan_programs.py
"""
import os
import sqlite3
import sys

BASE = "/home/m3travel/3m-travel"
DB = os.environ.get("M3_DB") or os.path.join(BASE, "data", "3m.db")

MAKKAH_UNIT = "أبراج الوحدة"
MAKKAH_TAIE = "شرفة الطلائع - قصر العليان جراند"
MAKKAH_DURRA = "درة الصلاح"
MADINAH = "مجموعة الزهراء منازل الرحمة"

# (id, level, days, dates_text, makkah, madinah, double, triple, quad, sort_order)
ROWS = [
    (1, "اقتصادي", 15, "2 رمضان / العودة 16 رمضان", MAKKAH_UNIT, MADINAH,
     72000, 64000, 58500, 1),
    (2, "اقتصادي مميز", 15, "2 رمضان / العودة 16 رمضان", MAKKAH_TAIE, MADINAH,
     76000, 66000, 62000, 2),
    (3, "اقتصادي", 35, "2 رمضان / العودة 7 شوال", MAKKAH_UNIT, MADINAH,
     107000, 88000, 75000, 3),
    (4, "اقتصادي", 35, "6 رمضان / العودة 10 شوال", MAKKAH_UNIT, MADINAH,
     102000, 84000, 73000, 4),
    (5, "اقتصادي مميز", 35, "6 رمضان / العودة 10 شوال", MAKKAH_TAIE, MADINAH,
     116000, 94000, 84000, 5),
    (31, "اقتصادي", 25, "13 رمضان / العودة 7 شوال", MAKKAH_UNIT, MADINAH,
     95000, 80000, 70000, 9),
    (32, "اقتصادي مميز", 25, "13 رمضان / العودة 7 شوال", MAKKAH_TAIE, MADINAH,
     105000, 87000, 77000, 10),
]

NEW_STAR = ("٣ نجوم", 35, "6 رمضان / العودة 10 شوال", MAKKAH_DURRA, MADINAH,
            143000, 112000, 96000, 6)


def main():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    print("BEFORE:")
    for r in con.execute("SELECT id, level, days, dates_text, price_double, price_triple,"
                         " price_quad, sort_order FROM programs WHERE poster_id=1"
                         " ORDER BY sort_order"):
        print("  ", tuple(r))

    for (pid, level, days, dates, makkah, madinah, dbl, trp, quad, sort) in ROWS:
        con.execute(
            "UPDATE programs SET level=?, days=?, dates_text=?, makkah_hotel=?,"
            " madinah_hotel=?, price_double=?, price_triple=?, price_quad=?,"
            " sort_order=? WHERE id=? AND poster_id=1",
            (level, days, dates, makkah, madinah, dbl, trp, quad, sort, pid))

    exists = con.execute(
        "SELECT id FROM programs WHERE poster_id=1 AND level=? AND days=?",
        (NEW_STAR[0], NEW_STAR[1])).fetchone()
    if exists:
        con.execute(
            "UPDATE programs SET dates_text=?, makkah_hotel=?, madinah_hotel=?,"
            " price_double=?, price_triple=?, price_quad=?, sort_order=?, status='متاح',"
            " active=1 WHERE id=?",
            (NEW_STAR[2], NEW_STAR[3], NEW_STAR[4], NEW_STAR[5], NEW_STAR[6],
             NEW_STAR[7], NEW_STAR[8], exists["id"]))
        print("star program updated:", exists["id"])
    else:
        cur = con.execute(
            "INSERT INTO programs(issue, level, days, itinerary, dates_text, makkah_hotel,"
            " madinah_hotel, price_double, price_triple, price_quad, sort_order, status,"
            " poster_id, active) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,1)",
            ("", NEW_STAR[0], NEW_STAR[1], "", NEW_STAR[2], NEW_STAR[3], NEW_STAR[4],
             NEW_STAR[5], NEW_STAR[6], NEW_STAR[7], NEW_STAR[8], "متاح", 1))
        print("star program inserted:", cur.lastrowid)
    con.commit()

    print("AFTER:")
    for r in con.execute("SELECT id, level, days, dates_text, makkah_hotel, price_double,"
                         " price_triple, price_quad, sort_order FROM programs"
                         " WHERE poster_id=1 ORDER BY sort_order"):
        print("  ", tuple(r))
    con.close()
    print("RAMADAN_DATA_DONE")


def cleanup_test():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=OFF")
    accs = con.execute(
        "SELECT id, name, phone FROM accounts WHERE phone='01000000000'"
        " OR phone_norm='201000000000' OR name LIKE '%تجربة فحص%'").fetchall()
    for a in accs:
        print("test account:", tuple(a))
        reqs = con.execute("SELECT id FROM booking_requests WHERE account_id=?",
                           (a["id"],)).fetchall()
        print("  requests:", [r["id"] for r in reqs])
        for r in reqs:
            con.execute("DELETE FROM booking_requests WHERE id=?", (r["id"],))
        con.execute("DELETE FROM documents WHERE account_id=?", (a["id"],))
        con.execute("DELETE FROM accounts WHERE id=?", (a["id"],))
    custs = con.execute(
        "SELECT id, name, phone FROM customers WHERE phone='01000000000'"
        " OR name LIKE '%تجربة فحص%'").fetchall()
    for c in custs:
        print("test customer:", tuple(c))
        bids = con.execute("SELECT id FROM bookings WHERE customer_id=?", (c["id"],)).fetchall()
        for b in bids:
            con.execute("DELETE FROM payments WHERE booking_id=?", (b["id"],))
            con.execute("DELETE FROM documents WHERE booking_id=?", (b["id"],))
            con.execute("DELETE FROM document_sets WHERE booking_id=?", (b["id"],))
            con.execute("DELETE FROM bookings WHERE id=?", (b["id"],))
        con.execute("DELETE FROM customers WHERE id=?", (c["id"],))
    con.commit()
    left_a = con.execute("SELECT COUNT(*) FROM accounts WHERE phone='01000000000'").fetchone()[0]
    left_c = con.execute("SELECT COUNT(*) FROM customers WHERE phone='01000000000'").fetchone()[0]
    left_r = con.execute("SELECT COUNT(*) FROM booking_requests WHERE id=4").fetchone()[0]
    print("left accounts:", left_a, "customers:", left_c, "request#4:", left_r)
    print("requests now:", [tuple(r) for r in con.execute(
        "SELECT id, account_id, status FROM booking_requests").fetchall()])
    con.close()
    print("CLEANUP_DONE")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "cleanup":
        cleanup_test()
    else:
        main()
        cleanup_test()
