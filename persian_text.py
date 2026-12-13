# -*- coding: utf-8 -*-
"""
شکل‌دهی و چیدمان متن فارسی برای Kivy.

چرا این فایل لازم است؟
  Kivy خودش متن راست‌به‌چپ را نه به هم می‌چسباند و نه جهت‌بندی می‌کند. پس باید:
    ۱) متن را «منطقی» (به همان ترتیبی که نوشته شده) به خط‌ها بشکنیم،
    ۲) بعد هر خط را جدا به arabic-reshaper و bidi بدهیم تا به ترتیب «دیداری» دربیاید.
  اگر متن اول شکل‌دهی شود و بعد Kivy آن را بشکند (یا اگر متن چندخطی یک‌جا به bidi
  داده شود)، ترتیب خط‌ها و جای پرانتزها و علامت‌ها به هم می‌ریزد.

  عرض کلمه‌ها با خود فونت اندازه‌گیری می‌شود، پس شکستن خط دقیق است و حباب هر پیام
  به اندازه‌ی همان متن می‌شود.
"""
import math
import re
import unicodedata
from functools import lru_cache

try:
    import arabic_reshaper

    try:
        from bidi import get_display
    except ImportError:  # نسخه‌های قدیمی
        from bidi.algorithm import get_display

    _reshaper = arabic_reshaper.ArabicReshaper()
    HAS_SHAPING = True
except Exception:
    _reshaper = None
    get_display = None
    HAS_SHAPING = False

RTL_RE = re.compile("[؀-ۿݐ-ݿﭐ-﷿ﹰ-﻿]")
# نیم‌فاصله و نشانه‌های جهت؛ بعد از شکل‌دهی لازم نیستند و در بعضی فونت‌ها مربع می‌افتند
_INVISIBLE_RE = re.compile("[‌‍‎‏‪-‮⁦-⁩﻿]")

FONT_NAME = "Roboto"

# آینه‌کردن پرانتز و [] {} <> در متن راست‌به‌چپ:
#   "auto"    : برنامه خودش تشخیص می‌دهد کتابخانه‌ی bidi نصب‌شده پرانتز را آینه می‌کند یا نه (پیشنهادی)
#   "manual"  : همیشه خود برنامه آینه می‌کند (اگر پرانتزها هنوز برعکس‌اند این را امتحان کن)
#   "library" : همیشه به کتابخانه‌ی bidi اعتماد می‌کند (اگر با "auto" دو بار آینه می‌شوند این را امتحان کن)
MIRROR_BRACKETS = "auto"

_BRACKETS = {
    "(": ")", ")": "(", "[": "]", "]": "[", "{": "}", "}": "{",
    "<": ">", ">": "<", "\u00ab": "\u00bb", "\u00bb": "\u00ab",
    "\u2039": "\u203a", "\u203a": "\u2039",
}

_CORE = {}
_WORD_PX = {}
_LINE_PX = {}


def set_font(name):
    """بعد از ثبت فونت فارسی صدا زده می‌شود."""
    global FONT_NAME
    FONT_NAME = name
    _CORE.clear()
    _WORD_PX.clear()
    _LINE_PX.clear()


# ------------------------------ شکل‌دهی ------------------------------
def _strip_invisible(s):
    return _INVISIBLE_RE.sub("", s)


def _lib_mirrors():
    """
    آزمایش: "(ا)" با ترتیب دیداری راست‌به‌چپ باید دوباره "(ا)" شود (جایشان عوض و شکلشان آینه).
    اگر کتابخانه آینه نکند ")ا(" برمی‌گردد.
    """
    try:
        return get_display("(\u0627)", base_dir="R") == "(\u0627)"
    except Exception:
        return True


_MANUAL_MIRROR = None


def _need_manual_mirror():
    global _MANUAL_MIRROR
    if _MANUAL_MIRROR is None:
        if MIRROR_BRACKETS == "manual":
            _MANUAL_MIRROR = True
        elif MIRROR_BRACKETS == "library":
            _MANUAL_MIRROR = False
        else:
            _MANUAL_MIRROR = HAS_SHAPING and not _lib_mirrors()
        print("[bidi] آینه‌کردن پرانتز: %s" % ("توسط برنامه" if _MANUAL_MIRROR else "توسط کتابخانه"))
    return _MANUAL_MIRROR


def _strong(s, i, step):
    """نزدیک‌ترین حرف «قوی» قبل/بعد از i؛ 'L' لاتین، 'R' فارسی/عربی، None اگر نبود."""
    j = i + step
    while 0 <= j < len(s):
        b = unicodedata.bidirectional(s[j])
        if b == "L":
            return "L"
        if b in ("R", "AL"):
            return "R"
        j += step
    return None


def _premirror(s):
    """
    پرانتزهایی که داخل بخش راست‌به‌چپ می‌افتند را از قبل برعکس می‌کند
    (وقتی کتابخانه‌ی bidi خودش آینه نمی‌کند). پرانتزی که هر دو طرفش حرف لاتین است
    مثل f(x) داخل بخش چپ‌به‌راست است و دست نمی‌خورد.
    """
    out = list(s)
    for i, ch in enumerate(s):
        m = _BRACKETS.get(ch)
        if m and not (_strong(s, i, -1) == "L" and _strong(s, i, 1) == "L"):
            out[i] = m
    return "".join(out)


@lru_cache(maxsize=4096)
def _shape_cached(line):
    out = _reshaper.reshape(line)
    if _need_manual_mirror():
        out = _premirror(out)
    try:
        out = get_display(out, base_dir="R")
    except TypeError:
        out = get_display(out)
    return _strip_invisible(out)


def shape_line(text):
    """
    متن را برای نمایش آماده می‌کند. هر خط جدا پردازش می‌شود
    (bidi نباید متنِ چندخطی را یک‌جا ببیند).
    """
    text = str(text or "")
    if "\n" in text:
        return "\n".join(shape_line(part) for part in text.split("\n"))
    if HAS_SHAPING and RTL_RE.search(text):
        return _shape_cached(text)
    return text


def _reshape_only(word):
    """فقط اتصال حروف (برای اندازه‌گیری عرض؛ ترتیب دیداری روی عرض اثر ندارد)."""
    if HAS_SHAPING and RTL_RE.search(word):
        return _strip_invisible(_reshaper.reshape(word))
    return word


# ------------------------------ اندازه‌گیری ------------------------------
def _core(fs):
    key = (FONT_NAME, round(float(fs), 2))
    cl = _CORE.get(key)
    if cl is None:
        from kivy.core.text import Label as CoreLabel

        cl = CoreLabel(font_name=FONT_NAME, font_size=fs)
        _CORE[key] = cl
    return cl


def text_px(s, fs):
    """عرض متن (پیکسل) با فونت فعلی."""
    if not s:
        return 0
    try:
        return _core(fs).get_extents(s)[0]
    except Exception:
        return int(len(s) * fs * 0.55)


def line_px(fs):
    """ارتفاع یک خط متن."""
    try:
        h = _core(fs).get_extents("Ag")[1]
        if h > 0:
            return h
    except Exception:
        pass
    return fs * 1.6


def space_px(fs):
    w = text_px("a a", fs) - text_px("aa", fs)
    return w if w > 0 else fs * 0.3


def _word_px(word, fs):
    key = (FONT_NAME, round(float(fs), 2), word)
    w = _WORD_PX.get(key)
    if w is None:
        if len(_WORD_PX) > 20000:
            _WORD_PX.clear()
        w = text_px(_reshape_only(word), fs)
        _WORD_PX[key] = w
    return w


def _line_px(shaped, fs):
    key = (FONT_NAME, round(float(fs), 2), shaped)
    w = _LINE_PX.get(key)
    if w is None:
        if len(_LINE_PX) > 5000:
            _LINE_PX.clear()
        w = text_px(shaped, fs)
        _LINE_PX[key] = w
    return w


# ------------------------------ شکستن خط ------------------------------
def _split_long_word(word, max_px, fs):
    """کلمه‌ی خیلی بلند (مثلا آدرس) را حرف‌به‌حرف می‌شکند."""
    parts, cur = [], ""
    for ch in word:
        if cur and _word_px(cur + ch, fs) > max_px:
            parts.append(cur)
            cur = ch
        else:
            cur += ch
    parts.append(cur)
    return parts


def wrap_paragraph(para, max_px, fs, space_w):
    """یک بند را (به ترتیب منطقی) به خط‌هایی که از max_px بیشتر نمی‌شوند می‌شکند."""
    words = [w for w in para.split(" ") if w]
    if not words:
        return [""]

    lines, cur, cur_w = [], [], 0
    for word in words:
        ww = _word_px(word, fs)

        if ww > max_px:
            if cur:
                lines.append(" ".join(cur))
                cur, cur_w = [], 0
            parts = _split_long_word(word, max_px, fs)
            lines.extend(parts[:-1])
            cur, cur_w = [parts[-1]], _word_px(parts[-1], fs)
            continue

        new_w = ww if not cur else cur_w + space_w + ww
        if new_w <= max_px:
            cur.append(word)
            cur_w = new_w
        else:
            lines.append(" ".join(cur))
            cur, cur_w = [word], ww

    if cur:
        lines.append(" ".join(cur))
    return lines


def layout_text(text, max_px, fs):
    """
    متن را می‌شکند و هر خط را شکل‌دهی می‌کند.
    خروجی: (متن آماده برای Label, آیا فارسی دارد, عرض لازم برای پهن‌ترین خط)
    """
    text = str(text or "")
    max_px = max(float(max_px), 20.0)
    space_w = space_px(fs)

    out, widest = [], 0
    for para in text.split("\n"):
        for logical in wrap_paragraph(para, max_px, fs, space_w):
            shaped = shape_line(logical)
            out.append(shaped)
            if shaped:
                widest = max(widest, _line_px(shaped, fs))

    # چند پیکسل حاشیه تا Kivy خودش خط را دوباره نشکند
    return "\n".join(out), bool(RTL_RE.search(text)), int(math.ceil(widest)) + 3


# ------------------------- تمیز کردن مارک‌داون -------------------------
def clean_markdown(text):
    """
    ستاره، #، ``` و … که هوش مصنوعی می‌نویسد در Kivy فقط به صورت نماد نمایش داده می‌شوند
    و در متن راست‌به‌چپ جابجا می‌افتند؛ پس قبل از نمایش حذف می‌شوند.
    """
    t = str(text or "")
    t = re.sub(r"```[A-Za-z0-9_+-]*\n?", "", t)
    t = re.sub(r"`([^`\n]*)`", r"\1", t)
    t = re.sub(r"\*\*(.+?)\*\*", r"\1", t, flags=re.S)
    t = re.sub(r"__(.+?)__", r"\1", t, flags=re.S)
    t = re.sub(r"(?m)^[ \t]{0,3}#{1,6}[ \t]*", "", t)
    t = re.sub(r"(?m)^([ \t]*)[-*+][ \t]+", "\\1• ", t)
    t = re.sub(r"(?<![*\w])\*(?=\S)([^*\n]+?)(?<=\S)\*(?![*\w])", r"\1", t)
    t = re.sub(r"\[([^\]\n]+)\]\((https?://[^)\s]+)\)", r"\1 (\2)", t)
    return t
