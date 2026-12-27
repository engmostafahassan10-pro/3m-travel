# -*- coding: utf-8 -*-
"""مستندات الحجز: صور جواز السفر وبطاقة الرقم القومي.

الفكرة: بعد ما المكتب يوافق على طلب حجز، العميل بيرفع صور مستنداته من حسابه،
والحجز مش بيتأكد نهائيًا غير لما المستندات توصل. المكتب بس (وصاحب المستند
نفسه) بيشوفوا الصور.

المساحة: الباقة المجانية على PythonAnywhere مساحتها محدودة، فكل صورة بتتصغّر
لـ ١٦٠٠ بكسل وبتتحول JPEG بجودة ٨٢ قبل التخزين (عادة ٢٠٠-٥٠٠ كيلوبايت بدل
٣-٥ ميجا)، وفيه سقف لكل حجز. الصور بتتخزن في data/docs باسم عشوائي — مش جوه
static، فمفيش حد بيوصلها بلينك مباشر.
"""
from __future__ import annotations

import io
import os
import secrets
from datetime import datetime

import tzutil as tz

import db as dbm

DOC_DIR = os.path.join(dbm.DATA_DIR, "docs")

MAX_UPLOAD_BYTES = 12 * 1024 * 1024      # أقصى حجم للملف اللي بيترفع من الموبايل
MAX_SIDE = 1600                          # أطول ضلع بعد التصغير
JPEG_QUALITY = 82
THUMB_SIDE = 420
THUMB_QUALITY = 76
MAX_BOOKING_BYTES = 6 * 1024 * 1024      # سقف تخزين الحجز الواحد بعد الضغط
ALLOWED_EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".heic", ".heif"}

KINDS = [
    ("passport_front", "جواز السفر — الصفحة الأولى (الصورة والبيانات)"),
    ("passport_back", "جواز السفر — الصفحة الأخيرة"),
    ("national_id", "بطاقة الرقم القومي — الوجهين في صورة واحدة"),
]
KIND_KEYS = [k for k, _ in KINDS]
KIND_LABEL = dict(KINDS)


def doc_dir() -> str:
    os.makedirs(DOC_DIR, exist_ok=True)
    return DOC_DIR


def required_kinds(egyptian: bool) -> list:
    """المستندات المطلوبة: الجواز للكل، وبطاقة الرقم القومي للمصريين بس."""
    return list(KIND_KEYS) if egyptian else ["passport_front", "passport_back"]


def from_request(conn, booking_id: int) -> bool:
    """الحجز ده جاي من طلب عميل؟ المستندات بتتطلب للحجوزات دي بس."""
    try:
        return bool(conn.execute(
            "SELECT 1 FROM booking_requests WHERE booking_id=? LIMIT 1", (booking_id,)).fetchone())
    except Exception:
        return False


def _account_of(conn, booking_id: int):
    row = conn.execute(
        "SELECT account_id FROM booking_requests WHERE booking_id=? LIMIT 1", (booking_id,)).fetchone()
    return row["account_id"] if row else None


def ensure_set(conn, booking_id: int, account_id: int):
    """صف حالة المستندات للحجز (بيتعمل أول مرة بس)."""
    row = conn.execute("SELECT * FROM document_sets WHERE booking_id=?", (booking_id,)).fetchone()
    if row:
        return row
    with conn:
        conn.execute(
            "INSERT OR IGNORE INTO document_sets(booking_id, account_id, egyptian, created_at)"
            " VALUES (?,?,1,?)",
            (booking_id, account_id, tz.now().isoformat(timespec="seconds")))
    return conn.execute("SELECT * FROM document_sets WHERE booking_id=?", (booking_id,)).fetchone()


def set_egyptian(conn, booking_id: int, account_id: int, egyptian: bool) -> None:
    ensure_set(conn, booking_id, account_id)
    with conn:
        conn.execute("UPDATE document_sets SET egyptian=? WHERE booking_id=?",
                     (1 if egyptian else 0, booking_id))
    _refresh_completed(conn, booking_id)


def _docs_map(conn, booking_id: int) -> dict:
    out = {}
    for d in conn.execute("SELECT * FROM documents WHERE booking_id=? ORDER BY id", (booking_id,)).fetchall():
        out[d["kind"]] = d
    return out


def _refresh_completed(conn, booking_id: int) -> None:
    """يختم وقت اكتمال المستندات أول مرة بتكتمل فيها."""
    s = conn.execute("SELECT * FROM document_sets WHERE booking_id=?", (booking_id,)).fetchone()
    if not s:
        return
    docs = _docs_map(conn, booking_id)
    missing = [k for k in required_kinds(bool(s["egyptian"])) if k not in docs]
    if not missing and not s["completed_at"]:
        with conn:
            conn.execute("UPDATE document_sets SET completed_at=? WHERE booking_id=?",
                         (tz.now().isoformat(timespec="seconds"), booking_id))


def state(conn, booking_id: int, account_id: int | None = None) -> dict:
    """حالة مستندات حجز واحد — للعميل وللمكتب."""
    if not from_request(conn, booking_id):
        return {"required": False, "complete": True, "missing": [], "docs": {}, "kinds": [],
                "egyptian": True, "completed_at": None}
    acc_id = account_id or _account_of(conn, booking_id)
    s = ensure_set(conn, booking_id, acc_id)
    egyptian = bool(s["egyptian"])
    kinds = required_kinds(egyptian)
    docs = _docs_map(conn, booking_id)
    missing = [k for k in kinds if k not in docs]
    _refresh_completed(conn, booking_id)
    s = conn.execute("SELECT * FROM document_sets WHERE booking_id=?", (booking_id,)).fetchone()
    return {"required": True, "complete": not missing, "missing": missing, "docs": docs,
            "kinds": kinds, "egyptian": egyptian, "completed_at": s["completed_at"] if s else None}


def states_for(conn, booking_ids) -> dict:
    """حالة المستندات لمجموعة حجوزات مرة واحدة (لقوايم المكتب)."""
    ids = [int(b) for b in booking_ids if b]
    if not ids:
        return {}
    marks = ",".join("?" * len(ids))
    req_books = {r["booking_id"] for r in conn.execute(
        f"SELECT DISTINCT booking_id FROM booking_requests WHERE booking_id IN ({marks})", ids).fetchall()}
    out = {}
    for bid in ids:
        out[bid] = {"required": bid in req_books, "complete": bid not in req_books,
                    "missing": [], "docs": {}, "kinds": [], "egyptian": True, "completed_at": None}
    if not req_books:
        return out
    sets = {r["booking_id"]: r for r in conn.execute(
        f"SELECT * FROM document_sets WHERE booking_id IN ({marks})", ids).fetchall()}
    docs = {}
    for d in conn.execute(
            f"SELECT * FROM documents WHERE booking_id IN ({marks}) ORDER BY id", ids).fetchall():
        docs.setdefault(d["booking_id"], {})[d["kind"]] = d
    for bid in req_books:
        s = sets.get(bid)
        egyptian = bool(s["egyptian"]) if s else True
        kinds = required_kinds(egyptian)
        have = docs.get(bid, {})
        missing = [k for k in kinds if k not in have]
        out[bid] = {"required": True, "complete": not missing, "missing": missing,
                    "docs": have, "kinds": kinds, "egyptian": egyptian,
                    "completed_at": (s["completed_at"] if s else None)}
    return out


def _compress(data: bytes):
    """يصغّر الصورة ويحوّلها JPEG (وبيمسح بيانات التصوير زي الموقع)."""
    from PIL import Image, ImageOps
    im = Image.open(io.BytesIO(data))
    im = ImageOps.exif_transpose(im)
    if im.mode in ("RGBA", "LA", "P"):
        bg = Image.new("RGB", im.size, (255, 255, 255))
        conv = im.convert("RGBA")
        bg.paste(conv, mask=conv.split()[-1])
        im = bg
    else:
        im = im.convert("RGB")
    im.thumbnail((MAX_SIDE, MAX_SIDE))
    full = im.copy()
    quality = JPEG_QUALITY
    for _ in range(4):
        buf = io.BytesIO()
        full.save(buf, "JPEG", quality=quality, optimize=True)
        if buf.tell() <= 900 * 1024:
            break
        quality -= 12
    thumb = full.copy()
    thumb.thumbnail((THUMB_SIDE, THUMB_SIDE))
    tbuf = io.BytesIO()
    thumb.save(tbuf, "JPEG", quality=THUMB_QUALITY, optimize=True)
    return buf.getvalue(), tbuf.getvalue(), full.size


def stored_bytes(conn, booking_id: int) -> int:
    row = conn.execute("SELECT COALESCE(SUM(size_bytes),0) FROM documents WHERE booking_id=?",
                       (booking_id,)).fetchone()
    return int(row[0] or 0)


def _drop_files(doc) -> None:
    for name in (doc["filename"], doc["thumb"] if "thumb" in doc.keys() else None):
        if not name:
            continue
        try:
            os.remove(os.path.join(DOC_DIR, os.path.basename(name)))
        except Exception:
            pass


def save_upload(conn, booking_id: int, account_id: int, kind: str, upload) -> tuple:
    """يحفظ صورة مستند. بيرجع (تم؟, رسالة)."""
    if kind not in KIND_KEYS:
        return False, "نوع المستند مش معروف"
    st = state(conn, booking_id, account_id)
    if not st["required"]:
        return False, "الحجز ده مش محتاج مستندات"
    if kind not in st["kinds"]:
        return False, "المستند ده مش مطلوب في حجزك"
    if not upload or not upload.filename:
        return False, "اختار صورة الأول"
    ext = os.path.splitext(upload.filename)[1].lower()
    if ext not in ALLOWED_EXT:
        return False, "لازم صورة (JPG أو PNG أو WEBP)"
    data = upload.stream.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        return False, "الصورة أكبر من %d ميجا — صوّرها تاني بجودة أقل" % (MAX_UPLOAD_BYTES // (1024 * 1024))
    try:
        full, thumb, _size = _compress(data)
    except Exception:
        return False, "الملف مش صورة سليمة — جرّب صورة تانية"

    old = _docs_map(conn, booking_id).get(kind)
    used = stored_bytes(conn, booking_id) - (int(old["size_bytes"] or 0) if old else 0)
    if used + len(full) + len(thumb) > MAX_BOOKING_BYTES:
        return False, "مساحة مستندات الحجز خلصت — كلّم المكتب"

    stamp = tz.now().strftime("%Y%m%d-%H%M%S")
    token = secrets.token_hex(8)
    folder = doc_dir()
    name = f"{stamp}-{token}.jpg"
    thumb_name = f"{stamp}-{token}-t.jpg"
    with open(os.path.join(folder, name), "wb") as fh:
        fh.write(full)
    with open(os.path.join(folder, thumb_name), "wb") as fh:
        fh.write(thumb)

    if old:
        _drop_files(old)
        with conn:
            conn.execute("DELETE FROM documents WHERE id=?", (old["id"],))
    with conn:
        conn.execute(
            """INSERT INTO documents(booking_id, account_id, kind, filename, thumb, mime,
               size_bytes, orig_bytes, uploaded_at) VALUES (?,?,?,?,?,?,?,?,?)""",
            (booking_id, account_id, kind, name, thumb_name, "image/jpeg", len(full),
             len(data), tz.now().isoformat(timespec="seconds")))
    _refresh_completed(conn, booking_id)
    return True, "تم رفع %s" % KIND_LABEL.get(kind, "المستند")


def get_doc(conn, doc_id: int):
    return conn.execute("SELECT * FROM documents WHERE id=?", (doc_id,)).fetchone()


def purge_booking(conn, booking_id: int) -> None:
    """يمسح ملفات المستندات وصفوفها قبل حذف الحجز.

    الصفوف بتتمسح هنا صريح، مش اعتماداً على cascade، لأن قواعد البيانات القديمة
    اللي اتعملت قبل ما الـ cascade يتضاف بترفض حذف الحجز لو فيه مستندات.
    """
    try:
        rows = conn.execute("SELECT * FROM documents WHERE booking_id=?", (booking_id,)).fetchall()
    except Exception:
        rows = []
    for d in rows:
        _drop_files(d)
    try:
        with conn:
            conn.execute("DELETE FROM documents WHERE booking_id=?", (booking_id,))
            conn.execute("DELETE FROM document_sets WHERE booking_id=?", (booking_id,))
    except Exception:
        pass


def purge_bookings_of_customer(conn, customer_id: int) -> None:
    try:
        rows = conn.execute(
            "SELECT id FROM bookings WHERE customer_id=?", (customer_id,)).fetchall()
    except Exception:
        return
    for r in rows:
        purge_booking(conn, r["id"])
