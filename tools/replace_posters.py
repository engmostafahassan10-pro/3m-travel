"""يستبدل صور بوسترات موجودة بنفس اسم الملف (نفس الرابط) ويجدد الصورة المصغرة.

الاستخدام:  python3 tools/replace_posters.py <commit-sha> [id ...]
"""
import glob
import os
import shutil
import sqlite3
import subprocess
import sys

BASE = "/home/m3travel/3m-travel"
POSTERS = os.path.join(BASE, "data", "posters")
DB = os.path.join(BASE, "data", "3m.db")
SHA = sys.argv[1]
IDS = [int(x) for x in sys.argv[2:]] or [1, 3, 6, 7]
RAW = ("https://raw.githubusercontent.com/engmostafahassan10-pro/3m-travel/"
       f"{SHA}/posters-update")
BACKUP = os.path.join(POSTERS, "_before_contact_block")

from PIL import Image  # noqa: E402

os.makedirs(BACKUP, exist_ok=True)
con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row
rows = {r["id"]: r for r in con.execute("SELECT * FROM posters")}
print("POSTERS IN DB:", [(r["id"], r["filename"]) for r in rows.values()])

for pid in IDS:
    r = rows.get(pid)
    if not r:
        print("MISSING ROW", pid)
        continue
    fn = r["filename"]
    tmp = "/tmp/repl-%d.jpg" % pid
    rc = subprocess.run(["curl", "-sSfL", "-o", tmp, "%s/new-%d.jpg" % (RAW, pid)])
    if rc.returncode != 0:
        print("DOWNLOAD FAIL", pid)
        continue
    im = Image.open(tmp)
    im.verify()
    dst = os.path.join(POSTERS, fn)
    keep = os.path.join(BACKUP, fn)
    if os.path.exists(dst) and not os.path.exists(keep):
        shutil.copy2(dst, keep)
    shutil.move(tmp, dst)
    thumb = r["thumb"] or (fn.rsplit(".", 1)[0] + "-thumb.jpg")
    tpath = os.path.join(POSTERS, thumb)
    im2 = Image.open(dst)
    im2 = im2.convert("RGB")
    im2.thumbnail((700, 700))
    im2.save(tpath, "JPEG", quality=82)
    con.execute("UPDATE posters SET thumb=?, size_bytes=? WHERE id=?",
                (thumb, os.path.getsize(dst), pid))
    con.commit()
    removed = 0
    for f in glob.glob(os.path.join(POSTERS, "small-*-" + thumb)) + \
            glob.glob(os.path.join(POSTERS, "small-*-" + fn)):
        os.remove(f)
        removed += 1
    print("OK", pid, fn, "size=%d" % os.path.getsize(dst),
          "dims=%s" % (Image.open(dst).size,), "thumb=%s" % thumb,
          "small_removed=%d" % removed)

print("REPLACE_DONE")
