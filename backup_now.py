# -*- coding: utf-8 -*-
"""يعمل نسخة احتياطية على السيرفر من غير ما تفتح الموقع.
بيتستخدم في تبويب Tasks على PythonAnywhere:
    python3 /home/m3travel/3m-travel/backup_now.py
"""
import os
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

import db as dbm          # noqa: E402
import backup as backupmod  # noqa: E402

if __name__ == "__main__":
    conn = dbm.connect()
    st = dbm.get_settings(conn)
    poster_dir = os.path.join(dbm.DATA_DIR, "posters")
    name = backupmod.write_backup(conn, st, poster_dir, BASE_DIR, dbm.DATA_DIR)
    print("backup:", name)
