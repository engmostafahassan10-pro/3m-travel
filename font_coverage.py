# -*- coding: utf-8 -*-
"""تغطية الخطوط وتقسيم النص إلى مقاطع حسب الخط الذي يرسمه.

خطوط Noto العربية لا تحتوي الحروف اللاتينية ولا بعض الرموز مثل ( ) / % | ،
لذلك نستخدم DejaVu كخط احتياطي لهذه الحروف. القوائم محسوبة من ملفات الخطوط
المرفقة مع التطبيق.
"""
from __future__ import annotations

MISSING = {
    "NotoKufiArabic-Regular.ttf": "!\"#$%&'()*+,-./:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\]^_`"
                                   "abcdefghijklmnopqrstuvwxyz{|}~",
    "NotoKufiArabic-Bold.ttf": "!\"#$%&'()*+,-./:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\]^_`"
                               "abcdefghijklmnopqrstuvwxyz{|}~",
    "NotoSansArabic-Regular.ttf": "\"#$%&'()*+/;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\]^_`"
                                  "abcdefghijklmnopqrstuvwxyz{|}~",
    "NotoSansArabic-Bold.ttf": "\"#$%&'()*+/;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\]^_`"
                               "abcdefghijklmnopqrstuvwxyz{|}~",
    "NotoSansArabic-Medium.ttf": "\"#$%&'()*+/;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\]^_`"
                                 "abcdefghijklmnopqrstuvwxyz{|}~",
    "NotoSansArabic-SemiBold.ttf": "\"#$%&'()*+/;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\]^_`"
                                   "abcdefghijklmnopqrstuvwxyz{|}~",
    "NotoNaskhArabic-Regular.ttf": "\"#$%&'()*+-/;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\]^_`"
                                   "abcdefghijklmnopqrstuvwxyz{|}~",
    "NotoNaskhArabic-Bold.ttf": "\"#$%&'()*+-/;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\]^_`"
                                "abcdefghijklmnopqrstuvwxyz{|}~",
    "DejaVuSans.ttf": "",
    "DejaVuSans-Bold.ttf": "",
}

MIRROR = {"(": ")", ")": "(", "[": "]", "]": "[", "{": "}", "}": "{", "<": ">", ">": "<"}

_ARABIC_RANGES = ((0x0600, 0x06FF), (0x0750, 0x077F), (0x08A0, 0x08FF),
                  (0xFB50, 0xFDFF), (0xFE70, 0xFEFF))


def needs_fallback(font_file: str, ch: str) -> bool:
    return ch in MISSING.get(font_file, "")


def is_latin(ch: str) -> bool:
    return ("A" <= ch <= "Z") or ("a" <= ch <= "z")


def is_digit(ch: str) -> bool:
    cp = ord(ch)
    return ch in "0123456789" or 0x0660 <= cp <= 0x0669 or 0x06F0 <= cp <= 0x06F9


def is_arabic(ch: str) -> bool:
    cp = ord(ch)
    return any(a <= cp <= b for a, b in _ARABIC_RANGES) and not is_digit(ch)


def mirror(text: str) -> str:
    return "".join(MIRROR.get(ch, ch) for ch in text)


def segments(text: str, font_file: str):
    """تقسيم النص إلى مقاطع (نوع, نص منطقي).

    النوع: 'ar' عربي (يمين ← يسار)، 'ltr' أرقام أو حروف لاتينية،
           'sym' رموز وعلامات تُرسم من اليسار لليمين مع عكس الأقواس.
    """
    out: list[list] = []
    for ch in text:
        if ch.isspace():
            if out:
                out[-1][1] += ch
            else:
                out.append(["ar", ch])
            continue
        if is_arabic(ch):
            kind = "ar"
        elif 0x20 <= ord(ch) <= 0x7E:
            kind = "ltr"
        else:
            kind = "sym"
        if out and out[-1][0] == kind:
            out[-1][1] += ch
        else:
            out.append([kind, ch])
    return [(k, t) for k, t in out]


def font_for(kind: str, text: str, font_file: str, primary: str, fallback: str) -> str:
    """اختيار الخط: الأساسي للعربي والأرقام التي يدعمها، والاحتياطي لغيره."""
    if kind == "ar":
        return primary
    if all(not needs_fallback(font_file, ch) for ch in text if not ch.isspace()):
        return primary
    return fallback
