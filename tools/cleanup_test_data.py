"""مسح بيانات التجربة (حساب/عميل «تجربة فحص» على 01000000000) من قاعدة البيانات الحقيقية."""
import os
import sqlite3

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(BASE, "data", "3m.db")
PHONE = "01000000000"
NORM = "201000000000"


def main():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=OFF")
    accs = con.execute("SELECT id, name, phone FROM accounts WHERE phone=? OR phone_norm=? "
                       "OR name LIKE '%تجربة فحص%'", (PHONE, NORM)).fetchall()
    for a in accs:
        reqs = con.execute("SELECT id, status FROM booking_requests WHERE account_id=?",
                           (a["id"],)).fetchall()
        print("account:", a["id"], a["name"], a["phone"], "requests:", [r["id"] for r in reqs])
        for r in reqs:
            con.execute("DELETE FROM booking_requests WHERE id=?", (r["id"],))
        con.execute("DELETE FROM documents WHERE account_id=?", (a["id"],))
        con.execute("DELETE FROM document_sets WHERE account_id=?", (a["id"],))
        con.execute("DELETE FROM accounts WHERE id=?", (a["id"],))
    custs = con.execute("SELECT id, name, phone FROM customers WHERE phone=? OR name LIKE '%تجربة فحص%'",
                        (PHONE,)).fetchall()
    for c in custs:
        bids = con.execute("SELECT id, code FROM bookings WHERE customer_id=?", (c["id"],)).fetchall()
        print("customer:", c["id"], c["name"], c["phone"], "bookings:", [b["code"] for b in bids])
        for b in bids:
            con.execute("DELETE FROM payments WHERE booking_id=?", (b["id"],))
            con.execute("DELETE FROM documents WHERE booking_id=?", (b["id"],))
            con.execute("DELETE FROM document_sets WHERE booking_id=?", (b["id"],))
            con.execute("DELETE FROM bookings WHERE id=?", (b["id"],))
        con.execute("DELETE FROM customers WHERE id=?", (c["id"],))
    con.commit()
    for table in ("accounts", "customers", "booking_requests", "bookings", "payments", "documents"):
        n = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        print(f"{table}: {n}")
    left = con.execute("SELECT COUNT(*) FROM accounts WHERE phone=?", (PHONE,)).fetchone()[0]
    print("left test accounts:", left)
    con.close()
    print("CLEANUP2_DONE")


if __name__ == "__main__":
    main()
