# -*- coding: utf-8 -*-
"""
این فایل را با پایتون اجرا کن (بدون Kivy) و خروجی را بفرست اگر پرانتزها هنوز جابجا بودند:
    python bidi_check.py
"""
import sys

try:
    from importlib.metadata import version
except Exception:  # pragma: no cover
    version = None

import persian_text as pt

def ver(name):
    try:
        return version(name)
    except Exception:
        return "نصب نیست"

print("python           :", sys.version.split()[0])
print("python-bidi      :", ver("python-bidi"))
print("arabic-reshaper  :", ver("arabic-reshaper"))
print("HAS_SHAPING      :", pt.HAS_SHAPING)
if pt.HAS_SHAPING:
    probe = pt.get_display("(ا)", base_dir="R")
    print("آزمایش آینه      :", repr(probe), "→ کتابخانه آینه می‌کند" if probe == "(ا)" else "→ کتابخانه آینه نمی‌کند")
    print("MIRROR_BRACKETS  :", pt.MIRROR_BRACKETS)
    print("مدیریت پرانتز با :", "برنامه" if pt._need_manual_mirror() else "کتابخانه")
    # خروجی زیر ترتیب «دیداری» است؛ در ترمینال ممکن است خود ترمینال هم جابجا نشان بدهد
    for t in ["نام کاربری (انگلیسی)", "گیاه (Monstera) آبیاری شود [مهم]", "pH {6.5} <خاک>"]:
        print(repr(t), "→", repr(pt.shape_line(t)))
