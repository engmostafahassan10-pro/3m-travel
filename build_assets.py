# -*- coding: utf-8 -*-
"""يبني ملفات static من src-assets (نسخة مقروءة) بعد الضغط.

الطريقة: عدّل في src-assets/<file>، وبعدها شغّل:
    python3 build_assets.py
الملفات المضغوطة هي اللي بتتخدم للمتصفح، والأصل المقروء بيفضل في src-assets.
"""
import os
import shutil

import csscompressor
import rjsmin

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "src-assets")
DST = os.path.join(HERE, "static")

CSS = ["client.css", "client-look.css", "app-ui.css", "app.css", "office-ui.css"]
JS = ["theme.js"]


def main() -> None:
    for name in CSS:
        s = open(os.path.join(SRC, name), encoding="utf-8").read()
        out = csscompressor.compress(s, preserve_exclamation_comments=False)
        open(os.path.join(DST, name), "w", encoding="utf-8").write(out)
        print("%-18s %7d -> %7d" % (name, len(s.encode()), len(out.encode())))
    for name in JS:
        s = open(os.path.join(SRC, name), encoding="utf-8").read()
        out = rjsmin.jsmin(s)
        open(os.path.join(DST, name), "w", encoding="utf-8").write(out)
        print("%-18s %7d -> %7d" % (name, len(s.encode()), len(out.encode())))


if __name__ == "__main__":
    main()
