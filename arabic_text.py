# -*- coding: utf-8 -*-
"""تشكيل الحروف العربية وتنسيق النص من اليمين لليسار لمحرك PDF.

reportlab لا يدعم تشكيل الحروف العربية ولا ترتيب الاتجاه، لذلك نقوم نحن بـ:
  1) تقسيم النص إلى مقاطع حسب الخط الذي يرسمه (العربي / اللاتيني / الرموز)
  2) تشكيل الحروف (arabic_reshaper) وترتيبها بصرياً (bidi)
  3) رسم كل مقطع بإحداثيات محسوبة من اليمين لليسار
"""
from __future__ import annotations

import re

import arabic_reshaper
from bidi.algorithm import get_display
from reportlab.pdfbase import pdfmetrics

from font_coverage import font_for, mirror, segments

_resh = arabic_reshaper.ArabicReshaper(
    configuration={"delete_harakat": False, "support_ligatures": True}
)

_ARABIC_DIGITS = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")

FONT_FILE = {
    "Ar": "NotoSansArabic-Regular.ttf",
    "ArM": "NotoSansArabic-Medium.ttf",
    "ArB": "NotoSansArabic-Bold.ttf",
    "Naskh": "NotoNaskhArabic-Regular.ttf",
    "NaskhB": "NotoNaskhArabic-Bold.ttf",
    "Kufi": "NotoKufiArabic-Regular.ttf",
    "KufiB": "NotoKufiArabic-Bold.ttf",
    "Fb": "DejaVuSans.ttf",
    "FbB": "DejaVuSans-Bold.ttf",
}
FALLBACK = {"Ar": "Fb", "ArM": "Fb", "ArB": "FbB", "Naskh": "Fb", "NaskhB": "FbB",
            "Kufi": "Fb", "KufiB": "FbB", "Fb": "Fb", "FbB": "FbB"}


def shape(text: str) -> str:
    """تشكيل نص عربي بالكامل وإرجاعه بصرياً (للاستخدام في Pillow بدون raqm)."""
    if not text:
        return ""
    return get_display(_resh.reshape(text), base_dir="R")


def to_arabic_digits(text: str) -> str:
    return str(text).translate(_ARABIC_DIGITS)


def fmt_money(value, arabic_digits: bool = False) -> str:
    try:
        n = int(round(float(value)))
    except (TypeError, ValueError):
        return str(value)
    s = f"{n:,}"
    return to_arabic_digits(s) if arabic_digits else s


def tokenize(text: str):
    """كلمات النص بترتيب منطقي: [('ar'|'ltr', كلمة)]"""
    out = []
    for word in str(text).split():
        if re.fullmatch(r"[A-Za-z0-9@#$&*+\.,:/\-_'\"!?=<>|~^%()\[\]{}]+", word):
            if out and out[-1][0] == "ltr":
                out[-1] = ("ltr", out[-1][1] + " " + word)
            else:
                out.append(("ltr", word))
        else:
            out.append(("ar", word))
    return out


class RTL:
    """راسم نص عربي على canvas الخاص بـ reportlab."""

    def __init__(self, canvas):
        self.c = canvas

    # ---------- قياس ----------
    def _piece(self, kind: str, text: str, font: str):
        if kind == "ar":
            return font, get_display(_resh.reshape(text), base_dir="R")
        chosen = font_for(kind, text, FONT_FILE.get(font, FONT_FILE["Ar"]), font,
                          FALLBACK.get(font, "Fb"))
        return chosen, mirror(text)

    def w(self, text, font, size):
        font = font if font in FONT_FILE else "Ar"
        total = 0.0
        for kind, seg in segments(str(text), FONT_FILE[font]):
            f, txt = self._piece(kind, seg, font)
            total += pdfmetrics.stringWidth(txt, f, size)
        return total

    def _space(self, font, size):
        return pdfmetrics.stringWidth(" ", FALLBACK.get(font, "Fb"), size)

    # ---------- التفاف ----------
    def wrap(self, text, font, size, max_width):
        lines, cur, cur_w = [], [], 0.0
        sp = self._space(font, size)
        for tok in tokenize(text):
            tw = self.w(tok[1], font, size)
            add = tw + (sp if cur else 0)
            if cur and cur_w + add > max_width:
                lines.append(cur)
                cur, cur_w = [tok], tw
            else:
                cur.append(tok)
                cur_w += add
        if cur:
            lines.append(cur)
        return lines

    def line_width(self, toks, font, size):
        sp = self._space(font, size)
        return sum(self.w(t[1], font, size) for t in toks) + sp * max(0, len(toks) - 1)

    # ---------- رسم ----------
    def _draw_word(self, x_right, y, word, font, size, color):
        cur = x_right
        for kind, seg in segments(str(word), FONT_FILE[font]):
            f, txt = self._piece(kind, seg, font)
            self.c.setFont(f, size)
            self.c.setFillColor(color)
            self.c.drawRightString(cur, y, txt)
            cur -= pdfmetrics.stringWidth(txt, f, size)
        return cur

    def line(self, x_right, y, toks, font, size, color):
        sp = self._space(font, size)
        cur = x_right
        for tok in toks:
            cur = self._draw_word(cur, y, tok[1], font, size, color)
            cur -= sp

    def text(self, x_right, y, text, font, size, color, align="right", width=0.0):
        toks = tokenize(text)
        if align == "center" and width:
            total = self.line_width(toks, font, size)
            self.line(x_right - (width - total) / 2.0, y, toks, font, size, color)
        else:
            self.line(x_right, y, toks, font, size, color)

    def paragraph(self, x_right, y_top, width, text, font, size, leading, color,
                  align="right"):
        y = y_top
        for toks in self.wrap(text, font, size, width):
            if align == "center":
                total = self.line_width(toks, font, size)
                self.line(x_right - (width - total) / 2.0, y, toks, font, size, color)
            else:
                self.line(x_right, y, toks, font, size, color)
            y -= leading
        return y
