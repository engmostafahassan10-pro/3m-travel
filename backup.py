# -*- coding: utf-8 -*-
"""نسخ احتياطية كاملة للمكتب: ملف تنزيل، ونسخ تلقائية محفوظة على السيرفر."""
from __future__ import annotations

import io
import json
import os
import shutil
import sqlite3
import tempfile
import time
import zipfile
from datetime import date, datetime

import tzutil as tz

BACKUP_TABLES = ("settings", "customers", "programs", "bookings", "payments",
                 "accounts", "booking_requests", "posters",
                 "documents", "document_sets")

# كل نسخة مضغوطة حجمها ~١.٦ ميجا. الباقة المجانية ٥١٢ ميجا، فبنحفظ:
#   - آخر ٤٥ نسخة يومية (~٧٢ ميجا)
#   - ونسخة أول كل شهر لمدة سنتين (~٣٨ ميجا)
# يعني أقدم نسخة على السيرفر بتبقى من سنتين، ومفيش يوم بيضيع من آخر ٤٥ يوم.
KEEP_BACKUPS = 45          # آخر ٤٥ نسخة يومية
KEEP_MONTHLY = 24          # وكمان نسخة أول الشهر لمدة ٢٤ شهر
AUTO_EVERY_HOURS = 24      # نسخة تلقائية كل ٢٤ ساعة

RESTORE_STEPS_AR = """نسخة 3M للسياحة الاحتياطية: إزاي ترجّعها
==================================================

الملف ده فيه كل بيانات المكتب في يوم {day}:
  - 3m.db                 قاعدة البيانات كاملة (نفس ملف التطبيق بالظبط)
  - 3m-data.json          نفس البيانات بصيغة مقروءة (نسخة احتياطية تانية)
  - posters/              صور البوسترات اللي اترفعت
  - docs/                 مستندات العملاء (الجواز وبطاقة الرقم القومي)
  - logo/                 شعار المكتب لو كان مرفوع
  - restore-steps-AR.txt  الملف ده

النسخ التلقائية على السيرفر:
  - التطبيق بيعمل نسخة لوحده كل يوم في المجلد: data/backups
    (المسار الكامل على PythonAnywhere: /home/m3travel/3m-travel/data/backups)
  - آخر ٤٥ نسخة يومية بتتحفظ، وكمان نسخة أول كل شهر لمدة سنتين.
  - تنزّل أي نسخة منهم من صفحة الإعدادات ← «نسخ محفوظة على السيرفر».

الخطوات (على PythonAnywhere):
  1. نزّل الملف المضغوط ده واحفظه على جهازك أو على درايف.
  2. فك الضغط عنه.
  3. ادخل pythonanywhere.com بحسابك، وافتح تبويب Files.
  4. روح لمجلد المشروع ثم مجلد data: المسار /home/m3travel/3m-travel/data — هتلاقي جواه ملف اسمه 3m.db.
  5. ارفع ملف 3m.db اللي في النسخة فوق القديم بنفس الاسم (Upload / Overwrite).
  6. لو كنت رفعت بوسترات جديدة، ارفع صور مجلد posters جوه مجلد data/posters بنفس الأسماء.
  6ب. ولو فيه مستندات عملاء، ارفع صور مجلد docs جوه مجلد data/docs بنفس الأسماء —
      من غيرهم الحجوزات هتفضل موجودة بس صور المستندات هتبان ناقصة.
  7. ارجع لتبويب Web واضغط Reload.
  8. افتح التطبيق: لازم تلاقي العملاء والحجوزات والمدفوعات رجعوا زي يوم النسخة.

ملاحظات مهمة:
  - خد نسخة من ملف 3m.db الحالي قبل ما تستبدله، لو حبيت ترجع للوضع الحالي.
  - النسخة فيها أرقام سرية وكلمات سر مشفّرة — متبعتهاش لأي حد وخليها في مكان أمين.
  - 3m-data.json مش بيتقرأ في التطبيق لوحده، هو للقراءة والتأكد بس (تقدر تفتحه بأي محرر نصوص).
"""


def _rows(conn, table: str) -> list:
    try:
        return [dict(r) for r in conn.execute(f"SELECT * FROM {table}").fetchall()]
    except Exception:
        return []


def build_zip(conn, st: dict, poster_dir: str, base_dir: str, day: str | None = None,
              doc_dir: str | None = None) -> bytes:
    """يبني ملف النسخة الاحتياطية كامل ويرجّعه كـ bytes.

    جواز السفر وبطاقة الرقم القومي اللي العملاء رفعوهم بياخدوا نفس مسار
    البوسترات: الصور بتتحفظ في الأرشيف مع قاعدة البيانات، عشان الاستعادة
    ترجّع المستندات نفسها مش صفوف فاضية.
    """
    day = day or tz.today().isoformat()
    if doc_dir is None:
        doc_dir = os.path.join(os.path.dirname(os.path.abspath(poster_dir)), "docs")
    tmpdir = tempfile.mkdtemp(prefix="3m-backup-")
    try:
        snap = os.path.join(tmpdir, "3m.db")
        dest = sqlite3.connect(snap)
        with dest:
            conn.backup(dest)
        dest.close()

        tables = {t: _rows(conn, t) for t in BACKUP_TABLES}
        payload = {
            "app": "3M Travel",
            "office": (st or {}).get("company_ar"),
            "format": 1,
            "created_at": tz.now().isoformat(timespec="seconds"),
            "counts": {t: len(rows) for t, rows in tables.items()},
            "tables": tables,
        }

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(snap, "3m.db")
            z.writestr("3m-data.json", json.dumps(payload, ensure_ascii=False, indent=1))
            z.writestr("restore-steps-AR.txt", RESTORE_STEPS_AR.format(day=day))
            for row in tables.get("posters", []):
                for name in (row.get("filename"), row.get("thumb")):
                    if not name:
                        continue
                    path = os.path.join(poster_dir, name)
                    if os.path.exists(path):
                        z.write(path, f"posters/{name}", compress_type=zipfile.ZIP_STORED)
            for row in tables.get("documents", []):
                for name in (row.get("filename"), row.get("thumb")):
                    if not name:
                        continue
                    path = os.path.join(doc_dir, os.path.basename(name))
                    if os.path.exists(path):
                        z.write(path, f"docs/{os.path.basename(name)}",
                                compress_type=zipfile.ZIP_STORED)
            logo = ((st or {}).get("logo_path") or "").strip()
            if logo:
                logo_path = os.path.join(base_dir, logo)
                if os.path.exists(logo_path):
                    z.write(logo_path, "logo/" + os.path.basename(logo_path),
                            compress_type=zipfile.ZIP_STORED)
        return buf.getvalue()
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def backups_dir(data_dir: str) -> str:
    path = os.path.join(data_dir, "backups")
    os.makedirs(path, exist_ok=True)
    return path


def _is_month_keeper(name: str) -> bool:
    """نسخة أول الشهر (3m-backup-YYYY-MM-01-HHMMSS.zip) بتتحفظ سنتين."""
    return len(name) >= 20 and name[10:20].endswith("-01")


def prune(bdir: str, keep: int = KEEP_BACKUPS, monthly_keep: int = KEEP_MONTHLY) -> None:
    """بيمسح الأقدم بس بعد ما يتأكد إن فيه نسخة أحدث منه ومن نفس الشهر محفوظة."""
    names = sorted((f for f in os.listdir(bdir)
                    if f.startswith("3m-backup-") and f.endswith(".zip")), reverse=True)
    keepers = set(names[:keep])
    monthly = [n for n in names if _is_month_keeper(n)]
    keepers.update(monthly[:monthly_keep])
    for name in names:
        if name in keepers:
            continue
        try:
            os.remove(os.path.join(bdir, name))
        except OSError:
            pass


def write_backup(conn, st: dict, poster_dir: str, base_dir: str, data_dir: str,
                 keep: int = KEEP_BACKUPS, monthly_keep: int = KEEP_MONTHLY) -> str:
    """يحفظ نسخة على السيرفر في data/backups ويرجّع اسمها."""
    bdir = backups_dir(data_dir)
    stamp = tz.now().strftime("%Y-%m-%d-%H%M%S")
    name = f"3m-backup-{stamp}.zip"
    data = build_zip(conn, st, poster_dir, base_dir)
    part = os.path.join(bdir, name + ".part")
    with open(part, "wb") as fh:
        fh.write(data)
    os.replace(part, os.path.join(bdir, name))
    prune(bdir, keep, monthly_keep)
    return name


def list_backups(data_dir: str) -> list:
    """قائمة النسخ المحفوظة على السيرفر، الأحدث الأول."""
    bdir = backups_dir(data_dir)
    out = []
    for name in os.listdir(bdir):
        if not (name.startswith("3m-backup-") and name.endswith(".zip")):
            continue
        path = os.path.join(bdir, name)
        try:
            st = os.stat(path)
        except OSError:
            continue
        out.append({
            "name": name,
            "size": st.st_size,
            "size_mb": round(st.st_size / (1024 * 1024), 2),
            "when": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M"),
            "mtime": st.st_mtime,
        })
    out.sort(key=lambda r: r["mtime"], reverse=True)
    return out


def auto_backup_if_due(conn_factory, settings_fn, poster_dir_fn, base_dir: str,
                       data_dir: str, hours: int = AUTO_EVERY_HOURS,
                       keep: int = KEEP_BACKUPS):
    """نسخة تلقائية لو عدّت المدة من آخر نسخة. آمن لو اتنادى من أكتر من طلب."""
    bdir = backups_dir(data_dir)
    newest = 0.0
    for name in os.listdir(bdir):
        if name.endswith(".zip"):
            try:
                newest = max(newest, os.path.getmtime(os.path.join(bdir, name)))
            except OSError:
                pass
    if newest and (time.time() - newest) < hours * 3600:
        return None
    lock = os.path.join(data_dir, ".backup.lock")
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except OSError:
        return None
    try:
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        return write_backup(conn_factory(), settings_fn(), poster_dir_fn(), base_dir,
                            data_dir, keep=keep)
    finally:
        try:
            os.remove(lock)
        except OSError:
            pass
