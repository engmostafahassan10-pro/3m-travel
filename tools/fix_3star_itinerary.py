"""يكمّل خط السير لبرنامج ٣ نجوم (درة الصلاح) من بوستر رمضان.

البوستر مكتوب فيه للصف ده: ق - جدة - مدينة - ق (عكس باقي الصفوف).
"""
import os
import sqlite3

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(BASE, "data", "3m.db")
ROUTE = "ق - جدة - مدينة - ق"


def main():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    rows = con.execute(
        "SELECT id, level, days, itinerary, poster_id FROM programs "
        "WHERE level LIKE '%نجوم%' AND (itinerary IS NULL OR TRIM(itinerary)='')").fetchall()
    for r in rows:
        print("before:", tuple(r))
        con.execute("UPDATE programs SET itinerary=? WHERE id=?", (ROUTE, r["id"]))
    con.commit()
    for r in con.execute("SELECT id, level, days, itinerary, poster_id FROM programs "
                         "WHERE level LIKE '%نجوم%'"):
        print("after:", tuple(r))
    empty = con.execute("SELECT COUNT(*) FROM programs WHERE itinerary IS NULL OR TRIM(itinerary)=''").fetchone()[0]
    print("programs with empty itinerary:", empty)
    con.close()
    print("STAR_ITINERARY_DONE")


if __name__ == "__main__":
    main()
