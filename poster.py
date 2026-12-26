# -*- coding: utf-8 -*-
"""مولّد البوسترات وكارت التواصل (صور PNG عالية الجودة) بهوية مكتب 3M."""
from __future__ import annotations

import os

from PIL import Image, ImageDraw, ImageFont

from arabic_text import fmt_money, to_arabic_digits
from font_coverage import font_for, mirror, segments

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FONT_DIR = os.path.join(BASE_DIR, "static", "fonts")
IMG_DIR = os.path.join(BASE_DIR, "static", "img")

NAVY = (11, 60, 107)
BLUE = (27, 111, 204)
RED = (192, 0, 0)
TEXT = (22, 35, 47)
MUTED = (107, 127, 148)
LINE_DARK = (26, 26, 26)
WHITE = (255, 255, 255)

FONT_FILES = {
    "ar": "NotoSansArabic-Regular.ttf",
    "ar_bold": "NotoSansArabic-Bold.ttf",
    "ar_med": "NotoSansArabic-Medium.ttf",
    "kufi": "NotoKufiArabic-Regular.ttf",
    "kufi_bold": "NotoKufiArabic-Bold.ttf",
    "kufi_black": "NotoKufiArabic-Black.ttf",
    "latin": "DejaVuSans.ttf",
    "latin_bold": "DejaVuSans-Bold.ttf",
}
_BOLD = {"ar_bold", "kufi_bold", "kufi_black", "latin_bold"}


class RTL:
    """رسم نص عربي من اليمين لليسار على صور Pillow (مع خط احتياطي للاتيني والرموز)."""

    def __init__(self):
        self._fonts: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}

    def font(self, name: str, size: int) -> ImageFont.FreeTypeFont:
        key = (name, int(size))
        if key not in self._fonts:
            path = os.path.join(FONT_DIR, FONT_FILES.get(name, FONT_FILES["ar"]))
            self._fonts[key] = ImageFont.truetype(path, int(size))
        return self._fonts[key]

    def _fallback(self, name: str) -> str:
        return "latin_bold" if name in _BOLD else "latin"

    def _seg_font(self, kind, text, name):
        return font_for(kind, text, FONT_FILES[name], name, self._fallback(name))

    def _seg_width(self, kind, text, name, size):
        f = self.font(self._seg_font(kind, text, name), size)
        if kind == "ar":
            return f.getlength(text, direction="rtl", language="ar")
        return f.getlength(mirror(text))

    def width(self, text: str, name: str, size: int) -> float:
        return sum(self._seg_width(k, t, name, size)
                   for k, t in segments(str(text), FONT_FILES[name]))

    def wrap(self, text, name, size, max_w):
        words = str(text).split()
        lines, cur = [], ""
        for word in words:
            candidate = (cur + " " + word).strip()
            if cur and self.width(candidate, name, size) > max_w:
                lines.append(cur)
                cur = word
            else:
                cur = candidate
        if cur:
            lines.append(cur)
        return lines

    def _word(self, d, x_right, y, word, name, size, fill):
        cur = x_right
        for kind, seg in segments(str(word), FONT_FILES[name]):
            f = self.font(self._seg_font(kind, seg, name), size)
            if kind == "ar":
                d.text((cur, y), seg, font=f, fill=fill, anchor="ra",
                       direction="rtl", language="ar")
            else:
                d.text((cur, y), mirror(seg), font=f, fill=fill, anchor="ra")
            cur -= self._seg_width(kind, seg, name, size)
        return cur

    def line(self, d, x_right, y, text, name, size, fill):
        space = self._seg_width("ltr", " ", name, size)
        cur = x_right
        for word in str(text).split():
            cur = self._word(d, cur, y, word, name, size, fill)
            cur -= space

    def center(self, d, cx, y, text, name, size, fill):
        w = self.width(text, name, size)
        self.line(d, cx + w / 2.0, y, text, name, size, fill)

    def text(self, d, x_right, y, text, name, size, fill, align="right", width=0):
        if align == "center" and width:
            w = self.width(text, name, size)
            self.line(d, x_right - (width - w) / 2.0, y, text, name, size, fill)
        else:
            self.line(d, x_right, y, text, name, size, fill)

    def paragraph(self, d, x_right, y, width, text, name, size, leading, fill,
                  align="right"):
        for ln in self.wrap(text, name, size, width):
            if align == "center":
                self.center(d, x_right - width / 2.0, y, ln, name, size, fill)
            else:
                self.line(d, x_right, y, ln, name, size, fill)
            y += leading
        return y


rtl = RTL()


def _vgrad(size, top, bottom):
    w, h = size
    base = Image.new("RGB", (1, h))
    px = base.load()
    for y in range(h):
        t = y / max(1, h - 1)
        px[0, y] = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
    return base.resize((w, h))


def _num(value, style: str) -> str:
    if style == "arabic":
        return to_arabic_digits(fmt_money(value).replace(",", ""))
    return fmt_money(value)


# ------------------------------------------------------------------ البوستر
def build_poster(settings: dict, programs: list, opts: dict, out_path: str) -> str:
    W, H = 2480, 3508
    margin = 90
    right = W - margin
    content_w = W - 2 * margin

    img = Image.new("RGB", (W, H), WHITE)
    d = ImageDraw.Draw(img)

    digits = opts.get("digits") or settings.get("digits_style", "arabic")
    issue = opts.get("issue") or "الإصدار السابع"
    title = opts.get("title") or "رحلات ( شهر رمضان المعظم )"
    subtitle = opts.get("subtitle") or \
        "يتشرف مكتب 3M بأن يقدم لعملائه الكرام أسعار برامج العمرة لعام ١٤٤٨ هـ / ٢٠٢٧"

    # ---------- الرأس ----------
    logo_path = os.path.join(IMG_DIR, "logo.png")
    if os.path.exists(logo_path):
        logo = Image.open(logo_path).convert("RGBA")
        lw = 560
        lh = int(logo.height * lw / logo.width)
        img.paste(logo, (margin, 60), logo)

    word_path = os.path.join(IMG_DIR, "wordmark.png")
    if os.path.exists(word_path):
        word = Image.open(word_path).convert("RGBA")
        ww = 700
        img.paste(word, (right - ww, 80), word)

    d.line([(right - 1000, 392), (right, 392)], fill=NAVY, width=5)
    rtl.line(d, right, 420, issue + " :-", "kufi_bold", 62, RED)

    rtl.center(d, W / 2, 508, title, "kufi_bold", 84, RED)
    tw = rtl.width(title, "kufi_bold", 84)
    d.line([((W - tw) / 2, 648), ((W + tw) / 2, 648)], fill=RED, width=4)
    rtl.center(d, W / 2, 678, subtitle, "ar", 34, NAVY)

    # ---------- الجدول ----------
    top = 790
    widths = [0.215, 0.155, 0.155, 0.155, 0.107, 0.107, 0.106]
    col_w = [int(content_w * p) for p in widths]
    col_w[-1] += content_w - sum(col_w)
    x_edges = [right]
    for w in col_w:
        x_edges.append(x_edges[-1] - w)

    head_h1, head_h2 = 88, 88
    row_h = 168
    head_bottom = top + head_h1 + head_h2

    for i, head in enumerate(["المستوي", "خط السير", "مكة المكرمة", "المدينة المنورة"]):
        rtl.center(d, (x_edges[i] + x_edges[i + 1]) / 2, top + (head_h1 + head_h2) / 2 - 26,
                   head, "kufi_bold", 40, NAVY)
    rtl.center(d, (x_edges[4] + right) / 2, top + 26, "السعر", "kufi_bold", 40, NAVY)
    for i, head in enumerate(["ثنائي", "ثلاثي", "رباعي"]):
        rtl.center(d, (x_edges[4 + i] + x_edges[5 + i]) / 2, head_bottom - head_h2 + 26,
                   head, "kufi_bold", 38, NAVY)

    y_row = head_bottom
    for prog in programs:
        rtl.center(d, (x_edges[0] + x_edges[1]) / 2, y_row + 26, prog["level"],
                   "kufi_bold", 42, NAVY)
        rtl.center(d, (x_edges[0] + x_edges[1]) / 2, y_row + 98,
                   f"( {_num(prog['days'], digits)} يوم )", "kufi_bold", 36, NAVY)
        for i, ln in enumerate(rtl.wrap(prog["itinerary"], "kufi_bold", 34, col_w[1] - 26)[:2]):
            rtl.center(d, (x_edges[1] + x_edges[2]) / 2, y_row + 20 + i * 42, ln,
                       "kufi_bold", 34, NAVY)
        for i, ln in enumerate(rtl.wrap(prog["dates_text"], "kufi_bold", 29, col_w[1] - 26)[:2]):
            rtl.center(d, (x_edges[1] + x_edges[2]) / 2, y_row + 78 + i * 38, ln,
                       "kufi_bold", 29, RED)
        for i, ln in enumerate(rtl.wrap(prog["makkah_hotel"], "kufi", 30, col_w[2] - 24)[:3]):
            rtl.center(d, (x_edges[2] + x_edges[3]) / 2, y_row + 24 + i * 40, ln, "kufi", 30, NAVY)
        for i, ln in enumerate(rtl.wrap(prog["madinah_hotel"], "kufi", 30, col_w[3] - 24)[:3]):
            rtl.center(d, (x_edges[3] + x_edges[4]) / 2, y_row + 24 + i * 40, ln, "kufi", 30, NAVY)
        for i, key in enumerate(["price_double", "price_triple", "price_quad"]):
            rtl.center(d, (x_edges[4 + i] + x_edges[5 + i]) / 2, y_row + 62,
                       _num(prog[key], digits), "kufi_bold", 42, NAVY)
        y_row += row_h

    # شبكة الجدول
    d.rectangle([margin, top, right, y_row], outline=LINE_DARK, width=4)
    d.line([(x_edges[4], top + head_h1), (right, top + head_h1)], fill=LINE_DARK, width=3)
    d.line([(margin, head_bottom), (right, head_bottom)], fill=LINE_DARK, width=4)
    for i in range(1, len(x_edges) - 1):
        d.line([(x_edges[i], top), (x_edges[i], y_row)], fill=LINE_DARK, width=3)
    for i in range(1, len(programs)):
        yy = head_bottom + i * row_h
        d.line([(margin, yy), (right, yy)], fill=LINE_DARK, width=2)

    # ---------- الشروط ----------
    y = y_row + 46
    rtl.line(d, right, y, "الأسعار تشمل :-", "kufi_bold", 42, NAVY)
    y += 64
    terms_include = opts.get("terms_include") or settings.get("terms_include", "")
    for line in [ln for ln in terms_include.splitlines() if ln.strip()]:
        y = rtl.paragraph(d, right, y, content_w, line, "kufi", 30, 52, NAVY)
    y += 30
    rtl.line(d, right, y, "المستندات المطلوبة :-", "kufi_bold", 42, NAVY)
    y += 64
    terms_docs = opts.get("terms_docs") or settings.get("terms_docs", "")
    for line in [ln for ln in terms_docs.splitlines() if ln.strip()]:
        y = rtl.paragraph(d, right, y, content_w, line, "kufi", 30, 52, NAVY)

    d.line([(margin, y + 18), (right, y + 18)], fill=LINE_DARK, width=3)

    # ---------- بيانات التواصل ----------
    yb = H - 300
    rtl.line(d, right, yb, settings.get("contact_name", ""), "kufi_bold", 60, NAVY)
    rtl.line(d, right, yb + 90, settings.get("phone1", ""), "kufi_bold", 52, NAVY)
    rtl.line(d, right, yb + 160, settings.get("phone2", ""), "kufi_bold", 52, NAVY)

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    img.save(out_path, "PNG", optimize=True)
    return out_path


# ------------------------------------------------------- كارت التواصل
def build_card(settings: dict, opts: dict, out_path: str) -> str:
    W, H = 1200, 1800
    img = _vgrad((W, H), (255, 255, 255), (212, 228, 246)).convert("RGB")
    d = ImageDraw.Draw(img, "RGBA")

    d.arc([-320, -420, 420, 320], start=20, end=120, fill=(150, 190, 235, 210), width=3)
    d.arc([-250, -350, 350, 250], start=30, end=110, fill=(150, 190, 235, 140), width=2)
    d.arc([W - 420, H - 320, W + 320, H + 420], start=200, end=300,
          fill=(150, 190, 235, 210), width=3)
    d.arc([W - 350, H - 250, W + 250, H + 350], start=210, end=290,
          fill=(150, 190, 235, 140), width=2)

    logo_path = os.path.join(IMG_DIR, "logo.png")
    logo_bottom = 470
    if os.path.exists(logo_path):
        logo = Image.open(logo_path).convert("RGBA")
        lw = 400
        lh = int(logo.height * lw / logo.width)
        img.paste(logo, ((W - lw) // 2, 110), logo)
        logo_bottom = 110 + lh

    y = logo_bottom + 26
    label = "3M TRAVEL"
    f = rtl.font("latin_bold", 56)
    spaced = "  ".join(list(label))
    wl = d.textlength(spaced, font=f)
    d.text(((W - wl) / 2, y), spaced, font=f, fill=NAVY)
    d.line([(W / 2 - 140, y + 92), (W / 2 + 140, y + 92)], fill=NAVY, width=3)

    y = y + 140
    pill_h = 122
    pill = [150, y, W - 150, y + pill_h]
    grad = _vgrad((pill[2] - pill[0], pill_h), (30, 92, 158), (6, 36, 68))
    mask = Image.new("L", grad.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, grad.size[0] - 1, grad.size[1] - 1],
                                           radius=22, fill=255)
    img.paste(grad, (pill[0], pill[1]), mask)
    d.rounded_rectangle(pill, radius=22, outline=(176, 203, 236), width=2)
    rtl.center(d, W / 2, y + 30, settings.get("company_ar", "مكتب 3M للسياحة"),
               "kufi_bold", 62, WHITE)

    y = y + pill_h + 40
    tagline = opts.get("tagline") or settings.get("tagline", "")
    rtl.center(d, W / 2, y, tagline, "kufi_bold", 32, NAVY)

    y += 96
    d.line([(190, y), (W / 2 - 46, y)], fill=BLUE, width=2)
    d.line([(W / 2 + 46, y), (W - 190, y)], fill=BLUE, width=2)
    d.ellipse([W / 2 - 24, y - 24, W / 2 + 24, y + 24], outline=BLUE, width=2)
    d.polygon([(W / 2 - 9, y + 7), (W / 2 + 11, y - 9), (W / 2 + 2, y + 2)], fill=BLUE)

    y += 56
    # كل اسم جنب رقمه: البطاقة بقت سطر لكل شخص بدل اسم واحد فوق الرقمين
    people = [(settings.get("contact_name", ""), settings.get("phone1", "")),
              (settings.get("contact_name", ""), settings.get("phone3", "")),
              (settings.get("contact_name2", ""), settings.get("phone2", ""))]
    people = [(str(n or "").strip(), str(p or "").strip()) for n, p in people]
    people = [(n, p) for n, p in people if p]
    pill_h, gap = 168, 56
    y = y + 26
    for name, phone in people:
        ph = [120, y, W - 120, y + pill_h]
        d.rounded_rectangle(ph, radius=pill_h // 2, fill=(255, 255, 255), outline=BLUE, width=3)
        icon_sz = 104
        icon = [W - 120 - 40 - icon_sz, y + (pill_h - icon_sz) // 2,
                W - 120 - 40, y + (pill_h - icon_sz) // 2 + icon_sz]
        d.rounded_rectangle(icon, radius=18, fill=BLUE)
        d.text(((icon[0] + icon[2]) / 2, (icon[1] + icon[3]) / 2 - 2), "\u260E",
               font=rtl.font("latin", 50), fill=WHITE, anchor="mm")
        fnum = rtl.font("latin_bold", 54)
        num_w = d.textlength(phone, font=fnum)
        name_w = rtl.width(name, "kufi_bold", 40) if name else 0
        sep = 30 if name else 0
        total = name_w + sep + num_w
        left_in, right_in = 150, icon[0] - 26
        room = right_in - left_in
        if total > room:                      # أسماء طويلة: نصغّر لحد ما تدخل
            k = room / total
            fnum = rtl.font("latin_bold", max(34, int(54 * k)))
            num_w = d.textlength(phone, font=fnum)
            name_sz = max(28, int(40 * k))
            name_w = rtl.width(name, "kufi_bold", name_sz) if name else 0
            total = name_w + sep + num_w
        else:
            name_sz = 40
        group_right = left_in + room / 2 + total / 2
        if name:
            rtl.line(d, group_right, y + (pill_h - name_sz - 14) / 2, name, "kufi_bold",
                     name_sz, NAVY)
        d.text((group_right - name_w - sep - num_w, y + (pill_h - 66) / 2), phone,
               font=fnum, fill=NAVY)
        y += pill_h + gap

    yb = H - 120
    d.line([(W / 2 - 250, yb), (W / 2 - 30, yb)], fill=BLUE, width=2)
    d.line([(W / 2 + 30, yb), (W / 2 + 250, yb)], fill=BLUE, width=2)
    d.ellipse([W / 2 - 14, yb - 14, W / 2 + 14, yb + 14], outline=BLUE, width=2)

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    img.save(out_path, "PNG", optimize=True)
    return out_path
