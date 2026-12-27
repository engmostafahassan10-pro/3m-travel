# -*- coding: utf-8 -*-
"""توليد الإيصالات والعقود بصيغة PDF بالعربية (RTL)."""
from __future__ import annotations

import os

from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from arabic_text import FONT_FILE, RTL, fmt_money, tokenize

import i18n as _i18n


# الحروف اللي مش موجودة في خط الـ PDF بتطلع مربع فاضي — بنستبدلها بحاجة مدعومة
_GLYPH_FIX = {
    "\u2014": "-",   # em dash
    "\u2013": "-",   # en dash
    "\u2012": "-",
    "\u2015": "-",
    "\u00b7": "|",   # middle dot
    "\u2022": "-",
    "\u00a0": " ",
    "\u200f": "",
    "\u200e": "",
}


def _glyphs(txt):
    out = str(txt or "")
    for bad, good in _GLYPH_FIX.items():
        out = out.replace(bad, good)
    return out


def T(txt):
    return _glyphs(_i18n.t(txt))

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FONT_DIR = os.path.join(BASE_DIR, "static", "fonts")

NAVY = HexColor("#0B3C6B")
NAVY_DARK = HexColor("#072A4B")
BLUE = HexColor("#1B6FCC")
SKY = HexColor("#E8F1FB")
SOFT = HexColor("#F4F8FD")
LINE = HexColor("#DCE6F1")
TEXT = HexColor("#16232F")
MUTED = HexColor("#6B7F94")
RED = HexColor("#C0392B")
GREEN = HexColor("#1E8449")
PALE = HexColor("#BBD6F5")

PAGE_W, PAGE_H = A4
M = 40
RIGHT = PAGE_W - M
WIDTH = PAGE_W - 2 * M

# خطوط Noto الكوفية لا تحتوي صور الحروف المتصلة التي يحتاجها reportlab،
# لذلك نستخدم Noto Sans Arabic في كل مستندات الـ PDF.
F = {"ar": "Ar", "ar_bold": "ArB", "ar_med": "ArM", "naskh": "Naskh",
     "naskh_bold": "NaskhB", "kufi": "Ar", "kufi_bold": "ArB",
     "fb": "Fb", "fb_bold": "FbB"}

_registered = False


def register_fonts() -> None:
    global _registered
    if _registered:
        return
    for name, filename in FONT_FILE.items():
        pdfmetrics.registerFont(TTFont(name, os.path.join(FONT_DIR, filename)))
    _registered = True


def _d(value: str) -> str:
    if not value:
        return "-"
    try:
        y, m, dd = str(value)[:10].split("-")
        return f"{dd}/{m}/{y}"
    except Exception:
        return str(value)


class Doc:
    """راسم صفحات بسيط بإحداثيات من أعلى الصفحة للأسفل."""

    def __init__(self, path: str, settings: dict):
        register_fonts()
        self.settings = settings
        self.c = canvas.Canvas(path, pagesize=A4)
        self.c.setTitle(f"{settings.get('company_ar', '3M')} - {T('مستند')}")
        self.rtl = RTL(self.c)
        self.page = 1
        self.logo = self._logo_path()

    def _logo_path(self):
        rel = self.settings.get("logo_path") or "static/img/logo.png"
        path = rel if os.path.isabs(rel) else os.path.join(BASE_DIR, rel)
        return path if os.path.exists(path) else None

    # ---------- أدوات ----------
    def text(self, x_right, y, txt, font, size, color=TEXT, align="right", width=0):
        txt = T(txt)
        self.rtl.text(x_right, PAGE_H - y, txt, font, size, color, align, width)

    def center(self, cx, y, txt, font, size, color=TEXT):
        w = self.rtl.line_width(tokenize(txt), font, size)
        self.rtl.text(cx + w / 2.0, PAGE_H - y, txt, font, size, color)

    def text_left(self, x_left, y, txt, font, size, color=TEXT):
        w = self.rtl.line_width(tokenize(txt), font, size)
        self.rtl.text(x_left + w, PAGE_H - y, txt, font, size, color)

    def width_of(self, txt, font, size):
        return self.rtl.line_width(tokenize(txt), font, size)

    def clip(self, txt, font, size, maxw):
        """يقص النص لو أطول من المساحة المتاحة عشان مايتداخلش مع العمود اللي جنبه."""
        txt = T(txt)
        if maxw <= 0 or self.width_of(txt, font, size) <= maxw:
            return txt
        cut = txt
        while cut and self.width_of(cut + "...", font, size) > maxw:
            cut = cut[:-1]
        return (cut.rstrip() + "...") if cut else ""

    def label_value(self, x_right, y, label, value, size=9.5, label_color=MUTED,
                    value_color=TEXT, value_font=None):
        value_font = value_font or F["ar_bold"]
        lw = self.width_of(label, F["ar"], size)
        self.text(x_right, y, label, F["ar"], size, label_color)
        self.text(x_right - lw - 6, y, value, value_font, size, value_color)

    def paragraph(self, x_right, y, width, txt, size=8.2, leading=12.5, color=TEXT,
                  font=None, align="right"):
        txt = T(txt)
        y2 = self.rtl.paragraph(x_right, PAGE_H - y, width, txt, font or F["ar"],
                                size, leading, color, align)
        return PAGE_H - y2

    def box(self, x, y_top, w, h, fill=SOFT, stroke=LINE, radius=6):
        self.c.setFillColor(fill)
        self.c.setStrokeColor(stroke)
        self.c.setLineWidth(0.7)
        self.c.roundRect(x, PAGE_H - y_top - h, w, h, radius, stroke=1, fill=1)

    def band(self, y_top, h, fill=NAVY, radius=5):
        self.c.setFillColor(fill)
        self.c.setStrokeColor(fill)
        self.c.roundRect(M, PAGE_H - y_top - h, WIDTH, h, radius, stroke=0, fill=1)

    def hline(self, y, x0=M, x1=RIGHT, color=LINE, width=0.8):
        self.c.setStrokeColor(color)
        self.c.setLineWidth(width)
        self.c.line(x0, PAGE_H - y, x1, PAGE_H - y)

    # ---------- رأس وتذييل ----------
    def header(self, title, subtitle=""):
        if self.logo:
            try:
                self.c.drawImage(self.logo, M + 2, PAGE_H - 90, width=82, height=60,
                                 mask="auto", preserveAspectRatio=True)
            except Exception:
                pass
        s = self.settings
        self.text(RIGHT, 40, s.get("company_ar", ""), F["kufi_bold"], 19, NAVY)
        self.text(RIGHT, 58, s.get("company_en", ""), F["ar_bold"], 10.5, BLUE)
        self.text(RIGHT, 74, s.get("tagline", ""), F["ar"], 8.4, MUTED)
        self.text(RIGHT, 90, f"{s.get('phone1', '')} - {s.get('phone2', '')}",
                  F["ar_bold"], 9.6, TEXT)
        self.hline(102, color=NAVY, width=1.1)

        self.band(112, 30)
        self.text(RIGHT - 14, 132, title, F["kufi_bold"], 13.5, white)
        if subtitle:
            self.text_left(M + 14, 132, subtitle, F["ar"], 9.2, PALE)
        return 162

    def footer(self):
        self.c.setFillColor(SKY)
        self.c.rect(0, 0, PAGE_W, 46, stroke=0, fill=1)
        self.hline(PAGE_H - 46, color=BLUE, width=0.8)
        s = self.settings
        self.text(RIGHT, PAGE_H - 26, f"{s.get('company_ar', '')}  |  {s.get('contact_name', '')}  |  "
                                      f"{s.get('phone1', '')} - {s.get('phone2', '')}",
                  F["ar_bold"], 8.4, NAVY)
        self.text(RIGHT, PAGE_H - 38, "شكراً لثقتكم في مكتب 3M للسياحة", F["ar"], 7.6, MUTED)
        self.text_left(M, PAGE_H - 28, f"{T('صفحة')} {self.page}", F["ar"], 7.6, MUTED)

    def new_page(self, title, subtitle=""):
        self.footer()
        self.c.showPage()
        self.page += 1
        return self.header(title, subtitle)

    def finish(self, path):
        self.footer()
        self.c.save()
        return path


# ------------------------------------------------------------------ الإيصال
def build_receipt(path: str, customer, program, booking, breakdown, settings) -> str:
    doc = Doc(path, settings)
    s, b, p = settings, booking, breakdown
    y = doc.header("إيصال حجز", f"{T('رقم:')} {b['code']}   |   {_d(b['booking_date'])}")

    # بيانات العميل
    doc.box(M, y, WIDTH, 64)
    doc.text(RIGHT - 14, y + 18, "بيانات العميل", F["ar_bold"], 9.4, NAVY)
    doc.label_value(RIGHT - 14, y + 38, "الاسم:", customer["name"] or "-", 10.5)
    doc.label_value(M + 300, y + 38, "الموبايل:", customer["phone"] or "-", 10.5)
    doc.label_value(RIGHT - 14, y + 55, "رقم الجواز:", customer["passport_no"] or "-", 9.5)
    doc.label_value(M + 300, y + 55, "المصدر:", customer["referral"] or "-", 9.5)
    y += 64 + 14

    # بيانات البرنامج
    doc.box(M, y, WIDTH, 104, fill=white)
    doc.text(RIGHT - 14, y + 18, "بيانات البرنامج", F["ar_bold"], 9.4, NAVY)
    _plabel = "البرنامج:"
    _pavail = (RIGHT - 14) - (M + 300) - doc.width_of(_plabel, F["ar"], 10) - 18
    doc.label_value(RIGHT - 14, y + 38, _plabel,
                    doc.clip(str(program["issue"] or "-"), F["ar_bold"], 10, _pavail), 10)
    doc.label_value(M + 300, y + 38, "نوع الغرفة:", p["occupancy_label"], 10)
    _mlabel = "المستوى والمدة:"
    _mavail = (RIGHT - 14) - (M + 300) - doc.width_of(_mlabel, F["ar"], 9.5) - 18
    doc.label_value(RIGHT - 14, y + 54, _mlabel,
                    doc.clip(f"{program['level']} - {program['days']} {T('يوم')}", F["ar_bold"], 9.5, _mavail), 9.5)
    doc.label_value(M + 300, y + 54, "عدد الأفراد:", str(p["travelers"]), 9.5)
    doc.label_value(RIGHT - 14, y + 70, "خط السير:", program["itinerary"] or "-", 9.2)
    doc.label_value(RIGHT - 14, y + 86, "التواريخ:", program["dates_text"] or "-", 9.2)
    doc.label_value(RIGHT - 14, y + 102, "فندق مكة:", program["makkah_hotel"] or "-", 8.6)
    doc.label_value(M + 300, y + 102, "فندق المدينة:", program["madinah_hotel"] or "-", 8.6)
    y += 104 + 14

    # جدول الحساب
    cols = [214, 58, 106, 137]
    edges = [RIGHT]
    for w in cols:
        edges.append(edges[-1] - w)

    def cell(i, txt, font, size, color=TEXT, align="center"):
        if align == "center":
            doc.center((edges[i] + edges[i + 1]) / 2.0, baseline, txt, font, size, color)
        else:
            doc.text(edges[i] - 8, baseline, txt, font, size, color)

    doc.c.setFillColor(NAVY)
    doc.c.rect(M, PAGE_H - y - 24, WIDTH, 24, stroke=0, fill=1)
    baseline = y + 16
    for i, head in enumerate(["البيان", "العدد", "سعر الوحدة", "الإجمالي"]):
        cell(i, head, F["ar_bold"], 9.4, white, "center" if i else "right")
    y += 24

    rows = [("إقامة البرنامج - غرفة " + p["occupancy_label"], p["travelers"],
             fmt_money(p["unit_price"]), fmt_money(p["base"]))]
    if p["children"]:
        rows.append(("أطفال بدون سرير", p["children"], fmt_money(p["child_price"]),
                     fmt_money(p["children_total"])))
    if p["infants"]:
        rows.append(("رضع أقل من سنتين", p["infants"], fmt_money(p["infant_price"]),
                     fmt_money(p["infants_total"])))
    if p["tickets"]:
        rows.append(("تذاكر طيران", p["tickets"], fmt_money(p["ticket_price"]),
                     fmt_money(p["tickets_total"])))
    if p["discount"]:
        rows.append(("خصم زيارة عائلية / أعمال", 1, fmt_money(p["discount"]),
                     "-" + fmt_money(p["discount"])))

    for idx, row in enumerate(rows):
        h = 21
        if idx % 2 == 0:
            doc.c.setFillColor(SOFT)
            doc.c.rect(M, PAGE_H - y - h, WIDTH, h, stroke=0, fill=1)
        baseline = y + 14.5
        cell(0, row[0], F["ar"], 9.2, TEXT, "right")
        cell(1, str(row[1]), F["ar"], 9.2, TEXT)
        cell(2, row[2], F["ar"], 9.2, TEXT)
        cell(3, row[3], F["ar_bold"], 9.2, RED if p["discount"] and idx == len(rows) - 1 else TEXT)
        y += h
    doc.c.setStrokeColor(LINE)
    doc.c.setLineWidth(0.7)
    doc.c.rect(M, PAGE_H - y, WIDTH, 0.1, stroke=1, fill=0)
    y += 14

    # الإجماليات
    box_h = 72
    doc.c.setFillColor(NAVY)
    doc.c.roundRect(M + WIDTH - 172, PAGE_H - y - box_h, 172, box_h, 6, stroke=0, fill=1)
    doc.text(M + WIDTH - 14, y + 20, "الإجمالي الكلي", F["ar"], 8.6, PALE)
    doc.text(M + WIDTH - 14, y + 50, fmt_money(p["total"]) + " ج.م", F["kufi_bold"], 16, white)

    doc.box(M, y, WIDTH - 184, box_h)
    x2 = M + WIDTH - 196
    doc.label_value(x2, y + 20, T("المقدم المطلوب") + f" {p['deposit_percent']}%:",
                    fmt_money(p["deposit_amount"]) + " ج.م", 8.8, MUTED, NAVY)
    doc.label_value(x2, y + 40, "المدفوع:", fmt_money(b["paid_amount"]) + " ج.م",
                    8.8, MUTED, GREEN)
    remaining = int(b["remaining"] or 0)
    doc.label_value(x2, y + 60, "المتبقي:", fmt_money(remaining) + " ج.م", 8.8, MUTED,
                    RED if remaining else GREEN)
    x3 = M + 150
    doc.label_value(x3, y + 20, "الاستحقاق:", _d(b["due_date"]), 8.6)
    doc.label_value(x3, y + 40, "الحالة:", b["status"] or "-", 8.6)
    doc.label_value(x3, y + 60, "التاريخ:", _d(b["booking_date"]), 8.6)
    y += box_h + 26

    # الشروط
    doc.text(RIGHT, y, "الأسعار تشمل :-", F["ar_bold"], 9, NAVY)
    y += 15
    for line in [ln for ln in ((s.get("terms_include_en") if _i18n.current() == "en" and s.get("terms_include_en") else s.get("terms_include")) or "").splitlines() if ln.strip()]:
        y = doc.paragraph(RIGHT, y, WIDTH, line, 7.6, 11, MUTED)
    y += 8
    doc.text(RIGHT, y, "المستندات المطلوبة :-", F["ar_bold"], 9, NAVY)
    y += 15
    for line in [ln for ln in ((s.get("terms_docs_en") if _i18n.current() == "en" and s.get("terms_docs_en") else s.get("terms_docs")) or "").splitlines() if ln.strip()]:
        y = doc.paragraph(RIGHT, y, WIDTH, line, 7.6, 11, MUTED)

    # التوقيع
    y = max(y + 24, PAGE_H - 150)
    doc.hline(y, M + 40, M + 220, LINE)
    doc.hline(y, RIGHT - 220, RIGHT - 40, LINE)
    doc.text(M + 220, y + 14, "توقيع العميل", F["ar"], 8.4, MUTED)
    doc.text(RIGHT - 40, y + 14, "توقيع المكتب", F["ar"], 8.4, MUTED)

    return doc.finish(path)


# ------------------------------------------------------------------ العقد
CLAUSES = [
    "يلتزم الطرف الأول (المكتب) بتوفير البرنامج الموضح أعلاه بالكامل، من تأشيرة وإقامة وانتقالات وزيارات ومشرف مرافق، وبالمستوى الفندقي المذكور.",
    "يلتزم الطرف الثاني (العميل) بسداد مقدم الحجز وقدره ٦٠٪ من قيمة البرنامج عند التوقيع، ويُسدد الباقي قبل موعد السفر المتفق عليه.",
    "يلتزم العميل بتقديم المستندات المطلوبة كاملة قبل السفر: جواز سفر صالح لمدة عام على الأقل، وصور شخصية بخلفية بيضاء، وتصريح السفر لمن هم في سن التجنيد.",
    "الأسعار تشمل التأشيرة والإقامة بمكة المكرمة والمدينة المنورة والزيارات والانتقالات بأتوبيسات حديثة مكيفة، وتذكرة الطيران والباركود التنظيمي والمشرف المرافق.",
    "أي زيادة تطرأ على سعر الريال السعودي أو أسعار تذاكر الطيران تُضاف على قيمة البرنامج بعد إخطار العميل.",
    "في حال إلغاء الحجز من جانب العميل، يُرد المقدم بعد خصم المصاريف الفعلية المدفوعة للتأشيرة والفنادق والطيران.",
    "التسكين بالمستوى الاقتصادي رباعي وخماسي لرحلات رمضان، والاقتصادي المميز رباعي، ما لم يُتفق كتابةً على غير ذلك.",
    "يقر الطرفان بقراءة كافة البنود والموافقة عليها، ويُعد هذا العقد سنداً بينهما عند أي خلاف.",
]


def build_contract(path: str, customer, program, booking, breakdown, settings) -> str:
    doc = Doc(path, settings)
    s, b, p = settings, booking, breakdown
    y = doc.header("عقد حجز عمرة", f"{T('رقم:')} {b['code']}   |   {_d(b['booking_date'])}")

    # الأطراف
    doc.box(M, y, WIDTH, 78, fill=SOFT)
    doc.text(RIGHT - 14, y + 18, "الطرف الأول (المكتب)", F["ar_bold"], 9.4, NAVY)
    doc.label_value(RIGHT - 14, y + 38, "الاسم:", s.get("company_ar", ""), 9.6)
    doc.label_value(RIGHT - 14, y + 56, "المسؤول:", s.get("contact_name", ""), 9.6)
    doc.label_value(M + 300, y + 38, "الموبايل:", s.get("phone1", ""), 9.6)
    doc.label_value(M + 300, y + 56, "الموبايل:", s.get("phone2", ""), 9.6)
    y += 78 + 12

    doc.box(M, y, WIDTH, 78, fill=white)
    doc.text(RIGHT - 14, y + 18, "الطرف الثاني (العميل)", F["ar_bold"], 9.4, NAVY)
    doc.label_value(RIGHT - 14, y + 38, "الاسم:", customer["name"] or "-", 9.6)
    doc.label_value(M + 300, y + 38, "الموبايل:", customer["phone"] or "-", 9.6)
    doc.label_value(RIGHT - 14, y + 56, "رقم الجواز:", customer["passport_no"] or "-", 9.6)
    doc.label_value(M + 300, y + 56, "المصدر:", customer["referral"] or "-", 9.6)
    y += 78 + 14

    # بيانات البرنامج
    doc.c.setFillColor(NAVY)
    doc.c.rect(M, PAGE_H - y - 22, WIDTH, 22, stroke=0, fill=1)
    doc.text(RIGHT - 12, y + 15, "بيانات البرنامج والحساب", F["ar_bold"], 9.4, white)
    y += 22
    pairs = [
        ("البرنامج", f"{program['issue']} - {program['level']} {program['days']} {T('يوم')}"),
        ("خط السير", program["itinerary"] or "-"),
        ("التواريخ", program["dates_text"] or "-"),
        ("فندق مكة", program["makkah_hotel"] or "-"),
        ("فندق المدينة", program["madinah_hotel"] or "-"),
        ("الغرفة / الأفراد", f"{p['occupancy_label']} / {p['travelers']} {T('فرد')}"),
        ("الإجمالي", fmt_money(p["total"]) + " ج.م"),
        (T("المقدم") + f" {p['deposit_percent']}%", fmt_money(p["deposit_amount"]) + " ج.م"),
        ("المدفوع", fmt_money(b["paid_amount"]) + " ج.م"),
        ("المتبقي / الاستحقاق", f"{fmt_money(b['remaining'])} ج.م - {_d(b['due_date'])}"),
    ]
    row_h = 19
    for i in range(0, len(pairs), 2):
        if (i // 2) % 2 == 0:
            doc.c.setFillColor(SOFT)
            doc.c.rect(M, PAGE_H - y - row_h, WIDTH, row_h, stroke=0, fill=1)
        doc.label_value(RIGHT - 12, y + 13, pairs[i][0] + ":", pairs[i][1], 9)
        if i + 1 < len(pairs):
            doc.label_value(M + 250, y + 13, pairs[i + 1][0] + ":", pairs[i + 1][1], 9)
        y += row_h
    y += 18

    # البنود
    doc.text(RIGHT, y, "بنود العقد", F["ar_bold"], 10.5, NAVY)
    y += 20
    for num, clause in enumerate(CLAUSES, start=1):
        need = 15 * len(doc.rtl.wrap(clause, F["ar"], 8.6, WIDTH - 26))
        if y + need > PAGE_H - 90:
            y = doc.new_page("عقد حجز عمرة (تكملة)", f"{T('رقم:')} {b['code']}")
        doc.text(RIGHT, y, f"{num}-", F["ar_bold"], 8.6, NAVY)
        y = doc.paragraph(RIGHT - 22, y, WIDTH - 22, clause, 8.6, 13.5, TEXT)
        y += 4

    # التوقيعات
    y = max(y + 18, PAGE_H - 130)
    doc.hline(y, M + 40, M + 220, LINE)
    doc.hline(y, RIGHT - 220, RIGHT - 40, LINE)
    doc.text(M + 220, y + 14, "توقيع الطرف الثاني (العميل)", F["ar"], 8.4, MUTED)
    doc.text(RIGHT - 40, y + 14, "توقيع الطرف الأول (المكتب)", F["ar"], 8.4, MUTED)

    return doc.finish(path)
