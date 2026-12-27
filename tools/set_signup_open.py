"""يفتح التسجيل: أي عميل يسجل يقدر يحجز على طول، والحسابات المعلّقة تتفعّل."""
import os
import sqlite3

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(BASE, "data", "3m.db")


def main():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    before = con.execute("SELECT value FROM settings WHERE key='signup_mode'").fetchone()
    print("signup_mode before:", before["value"] if before else "(none)")
    pend = con.execute("SELECT id, name, phone, status FROM accounts WHERE status='pending'").fetchall()
    print("pending accounts:", [tuple(r) for r in pend])
    with con:
        con.execute("INSERT INTO settings(key, value) VALUES('signup_mode','open') "
                    "ON CONFLICT(key) DO UPDATE SET value='open'")
        con.execute("UPDATE accounts SET status='active' WHERE status='pending'")
    after = con.execute("SELECT value FROM settings WHERE key='signup_mode'").fetchone()
    print("signup_mode after:", after["value"])
    print("accounts:", [tuple(r) for r in con.execute("SELECT id, name, status FROM accounts")])
    con.close()
    print("SIGNUP_OPEN_DONE")


if __name__ == "__main__":
    main()
