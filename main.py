# -*- coding: utf-8 -*-
"""
پزشک گیاه — چت‌بات تشخیص و درمان مشکلات گیاهان (Kivy)

    main.py        منطق برنامه
    chatbot.kv     ظاهر (kv)
    api_client.py  اتصال به API
    storage.py     کاربران، نشست و تاریخچه‌ی چت
    fonts/         فونت فارسی
"""

import hashlib
import os

from kivy.config import Config

Config.set("input", "mouse", "mouse,disable_multitouch")
import shutil
import threading
import uuid
from datetime import datetime

from kivy.animation import Animation
from kivy.app import App
from kivy.clock import Clock
from kivy.core.text import LabelBase
from kivy.core.window import Window
from kivy.graphics import Color, PopMatrix, PushMatrix, Rectangle, Translate
from kivy.metrics import dp, sp
from kivy.properties import (
    BooleanProperty,
    ColorProperty,
    NumericProperty,
    StringProperty,
)
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.filechooser import FileChooserListView
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.image import Image
from kivy.uix.scrollview import ScrollView
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import Screen, ScreenManager, SlideTransition
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget
from kivy.utils import get_color_from_hex, platform

import api_client
import storage


BASE_DIR = os.path.dirname(os.path.abspath(__file__))

FONT_FILE = ""

SYSTEM_FONTS = [
    "/system/fonts/NotoNaskhArabic-Regular.ttf",
    "/system/fonts/NotoSansArabic-Regular.ttf",
    "/system/fonts/NotoSansArabicUI-Regular.ttf",
    "/system/fonts/DroidNaskh-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]


# ------------------------- شکل‌دهی متن فارسی -------------------------
# منطق شکستن خط، اتصال حروف و راست‌به‌چپ در فایل persian_text.py است.

import persian_text as pt
from persian_text import (
    HAS_SHAPING,
    clean_markdown,
    layout_text,
    line_px,
    shape_line,
    space_px,
    text_px,
)


def _log(*args):
    """print امن: روی کنسول‌هایی که فارسی را نمی‌فهمند (cp1252 ویندوز) خطا نمی‌دهد."""
    try:
        print(*args)
    except Exception:
        try:
            print(" ".join(str(a) for a in args).encode("ascii", "replace").decode("ascii"))
        except Exception:
            pass

IMAGE_REQUEST_CODE = 7314  # کد درخواست انتخابگر عکس اندروید


# ------------------------------ رنگ‌ها ------------------------------

C_USER = get_color_from_hex("#2E9E5B")
C_BOT = get_color_from_hex("#1D2A22")
C_ERR_BG = get_color_from_hex("#4A2626")
C_BG = get_color_from_hex("#121A15")
C_MUTED = get_color_from_hex("#8FA397")
C_TEXT = get_color_from_hex("#E8F0EA")


GREETING = (
    "سلام مشتری خَش قصرگل! من پزشک گیاه هَسَم. اسم گیات و مشکلش رو بنویس، "
    "یا یتا دونه عکس واضح از برگا و ساقه‌ی گیاه بفرس تا نگاش کنم و برت بگم چه کنی."
)

TYPING = "یلوک دندون بِلِه رو جِگر نازت شم"

SUGGESTIONS = [
    "برگ‌هایم ریخته",
    "روی برگ‌ها لکه قهوه‌ای هه",
    "برگ‌ها پژمرده و اولنگون شده",
    "روی گیاه آخوندک مانند هه",
    "چطو درست اُو بدم بَرشون؟",
]

IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".bmp")
MAX_IMAGE_MB = 15


# ------------------------------ ویجت‌ها ------------------------------

class Card(BoxLayout):
    bg_color = ColorProperty([0.18, 0.18, 0.18, 1])
    radius = NumericProperty(dp(12))


class RButton(ButtonBehavior, Label):
    bg_color = ColorProperty([0.18, 0.18, 0.18, 1])
    radius = NumericProperty(dp(12))
    press_amt = NumericProperty(0)  # ۰ = رها، ۱ = فشرده؛ برای تیره‌شدن نرم دکمه

    def __init__(self, **kw):
        super().__init__(**kw)
        self.bind(state=self._anim_press)

    def _anim_press(self, inst, value):
        Animation.cancel_all(self, "press_amt")
        if value == "down":
            Animation(press_amt=1, d=0.06, t="out_quad").start(self)
        else:
            Animation(press_amt=0, d=0.22, t="out_quad").start(self)


class AttachButton(RButton):
    """دکمه پیوست با ثبت مستقل رویداد موس و نشانگر دست روی ویندوز."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self._hand_cursor = False
        Window.bind(mouse_pos=self._update_mouse_cursor)

    def _update_mouse_cursor(self, window, pos):
        if platform != "win" or self.get_root_window() is None:
            return
        try:
            local_x, local_y = self.to_widget(*pos)
            hovering = 0 <= local_x <= self.width and 0 <= local_y <= self.height
            if hovering != self._hand_cursor:
                Window.set_system_cursor("hand" if hovering else "arrow")
                self._hand_cursor = hovering
        except Exception as exc:
            _log("[picker] cursor update failed:", repr(exc))

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            _log("[picker] attach button received touch_down at", tuple(round(v, 1) for v in touch.pos))
        return super().on_touch_down(touch)

    def on_touch_up(self, touch):
        if self.collide_point(*touch.pos):
            _log("[picker] attach button received touch_up at", tuple(round(v, 1) for v in touch.pos))
            was_down = self.state == "down"
            result = super().on_touch_up(touch)
            if not was_down:
                _log("[picker] touch_up fallback: dispatching on_release")
                self.dispatch("on_release")
            return True if result is None else result
        return super().on_touch_up(touch)


class GalleryCell(ButtonBehavior, Image):
    """یک خانه‌ی گالری؛ تا آماده‌شدن کوچک‌شده‌ی عکس، مربع خاکستری نشان می‌دهد."""

    path = StringProperty("")

    def __init__(self, **kw):
        super().__init__(**kw)
        self.fit_mode = "cover"
        with self.canvas.before:
            Color(0.18, 0.22, 0.2, 1)
            self._bg = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync, size=self._sync)

    def _sync(self, *a):
        self._bg.pos = self.pos
        self._bg.size = self.size


class MsgRow(BoxLayout):
    """ردیف پیام؛ هنگام اضافه‌شدن کمی از پایین بالا می‌آید و محو می‌شود."""

    slide = NumericProperty(0)

    def __init__(self, **kw):
        super().__init__(**kw)
        with self.canvas.before:
            PushMatrix()
            self._tr = Translate(0, 0)
        with self.canvas.after:
            PopMatrix()
        self.bind(slide=self._on_slide)

    def _on_slide(self, inst, value):
        self._tr.y = value

    def appear(self):
        Animation.cancel_all(self)
        self.opacity = 0
        self.slide = -dp(14)
        Animation(opacity=1, slide=0, d=0.28, t="out_cubic").start(self)


class PersianInput(FloatLayout):
    """کادر تایپ فارسی با Label نمایشی و TextInput نامرئی."""

    text = StringProperty("")
    hint_text = StringProperty("")
    font_size = NumericProperty(sp(15))
    focus = BooleanProperty(False)
    min_h = NumericProperty(dp(46))
    max_h = NumericProperty(dp(140))

    PAD_X = dp(16)
    PAD_Y = dp(12)

    def __init__(self, **kw):
        super().__init__(size_hint_y=None, **kw)

        self.height = self.min_h
        self._rtl = True
        self._empty = True
        self._on = True
        self._last = ""
        self._nlines = 1
        self._trail_w = 0

        self._ti = TextInput(
            multiline=False,
            write_tab=False,
            size_hint=(1, 1),
            background_normal="",
            background_active="",
            background_color=(0, 0, 0, 0),
            foreground_color=(0, 0, 0, 0),
            cursor_color=(0, 0, 0, 0),
            selection_color=(0, 0, 0, 0),
            use_bubble=False,
            use_handles=False,
            font_size=self.font_size,
        )

        self._view = Label(size_hint=(None, None), font_size=self.font_size)

        self.add_widget(self._ti)
        self.add_widget(self._view)

        with self.canvas.after:
            self._caret_color = Color(*C_USER[:3], 0)
            self._caret = Rectangle(size=(dp(2), self.font_size * 1.3))

        self._ti.bind(
            text=self._on_ti_text,
            focus=self._on_ti_focus,
            on_text_validate=self._on_ti_validate,
        )

        self.bind(
            text=self._on_text,
            focus=self._on_focus,
            hint_text=self._refresh,
            width=self._refresh,
            pos=self._place,
            size=self._place,
        )

        self._view.bind(texture_size=self._on_texture)

        Clock.schedule_interval(self._blink, 0.5)
        Clock.schedule_once(self._refresh, 0)

    def _on_ti_text(self, inst, value):
        if self.text != value:
            self.text = value

    def _on_text(self, inst, value):
        if self._ti.text != value:
            self._ti.text = value
        self._refresh()

    def _on_ti_focus(self, inst, value):
        if self.focus != value:
            self.focus = value

    def _on_ti_validate(self, inst):
        # Enter sends the message instead of inserting a newline.
        app = App.get_running_app()
        if app and app.root:
            try:
                chat = app.root.get_screen("chat")
                chat.send()
            except Exception:
                pass

    def _on_focus(self, inst, value):
        if self._ti.focus != value:
            self._ti.focus = value
        self._on = True
        self._update_caret_alpha()

    def _refresh(self, *args):
        w = self.width - 2 * self.PAD_X
        if w < dp(40):
            return

        fs = self.font_size
        empty = not self.text
        src = self.hint_text if empty else self.text

        # فاصله‌های آخر متن دیده نمی‌شوند؛ جای مکان‌نما را با عرض فاصله جابجا می‌کنیم
        trailing = 0 if empty else len(src) - len(src.rstrip(" "))

        shaped, rtl, _ = layout_text(src, w, fs)
        lines = shaped.split("\n")

        max_lines = max(1, int((self.max_h - 2 * self.PAD_Y) / line_px(fs)))
        if len(lines) > max_lines:
            lines = lines[-max_lines:]

        v = self._view
        v.text = "\n".join(lines)
        v.color = C_MUTED if empty else C_TEXT
        v.halign = "right" if (rtl or empty) else "left"

        self._rtl = rtl or empty
        self._empty = empty
        self._last = lines[-1]
        self._nlines = len(lines)
        self._trail_w = trailing * space_px(fs)

        self._on = True
        self._place()

    def _on_texture(self, inst, size):
        new_h = min(
            max(size[1] + 2 * self.PAD_Y, self.min_h),
            self.max_h,
        )

        if abs(self.height - new_h) > 0.5:
            self.height = new_h

        self._place()

    def _place(self, *args):
        v = self._view
        v.size = v.texture_size
        v.y = self.y + (self.height - v.height) / 2.0

        if self._rtl:
            v.right = self.right - self.PAD_X
        else:
            v.x = self.x + self.PAD_X

        line_h = v.height / max(1, self._nlines)

        if self._empty:
            cx = self.right - self.PAD_X + 2
        else:
            lw = text_px(self._last, self.font_size)
            if self._rtl:
                # آخر متن فارسی در انتهای چپِ خط است
                cx = v.right - lw - 3 - self._trail_w
            else:
                cx = v.x + lw + 1 + self._trail_w

        self._caret.pos = (cx, v.y)
        self._caret.size = (dp(2), line_h)

    def _update_caret_alpha(self):
        self._caret_color.a = 1 if (self.focus and self._on) else 0

    def _blink(self, dt):
        self._on = not self._on
        self._update_caret_alpha()


class Bubble(Card):
    """
    حباب پیام. عرض هر حباب به اندازه‌ی متن خودش است و از ۸۲٪ عرض صفحه
    (حداکثر ۵۶۰dp روی صفحه‌های بزرگ) بیشتر نمی‌شود. با تغییر اندازه‌ی پنجره
    (چرخش گوشی، تغییر اندازه روی کامپیوتر) خودش دوباره چیده می‌شود.
    """

    FONT = sp(15)
    PAD = dp(12)
    MAX_FRAC = 0.82
    MAX_ABS = dp(560)
    IMG_W = dp(220)
    IMG_H = dp(160)

    def __init__(self, text, is_user, image=None, error=False, **kw):
        super().__init__(
            orientation="vertical",
            size_hint=(None, None),
            padding=Bubble.PAD,
            spacing=dp(8),
            **kw
        )
        self.bg_color = C_ERR_BG if error else (C_USER if is_user else C_BOT)
        self.radius = dp(16)
        self.is_user = is_user
        self.text_label = None
        self._img = None
        self._raw = ""
        # تا وقتی ردیف عرض واقعی را اعلام کند، حدس اولیه
        self._avail = max(dp(120), min(Window.width * self.MAX_FRAC, self.MAX_ABS))

        self.bind(minimum_height=self.setter("height"))

        if image and os.path.exists(image):
            self._img = Image(
                source=image,
                size_hint=(None, None),
                size=(self.IMG_W, self.IMG_H),
                pos_hint={"center_x": 0.5},
            )
            self.add_widget(self._img)

        if text or not is_user:
            self.text_label = Label(
                text="",
                size_hint=(None, None),
                font_size=self.FONT,
                color=(1, 1, 1, 1),
                halign="right",
                valign="top",
            )
            self.add_widget(self.text_label)

        self.set_text(text)

    def set_max_width(self, row_width):
        """عرض ردیف را از بیرون می‌گیرد و در صورت تغییر دوباره می‌چیند."""
        w = max(dp(120), min(row_width * self.MAX_FRAC, self.MAX_ABS))
        if abs(w - self._avail) > 0.5:
            self._avail = w
            self._relayout()

    def set_text(self, text):
        self._raw = str(text or "")
        self._relayout()

    def _relayout(self):
        pad2 = 2 * self.PAD
        inner_max = max(dp(60), self._avail - pad2)

        img_w = 0
        if self._img is not None:
            img_w = min(self.IMG_W, inner_max)
            self._img.size = (img_w, img_w * self.IMG_H / self.IMG_W)

        text_w = 0
        lbl = self.text_label
        if lbl is not None:
            shown = self._raw if self.is_user else clean_markdown(self._raw)
            shaped, rtl, text_w = layout_text(shown, inner_max, self.FONT)
            lbl.text = shaped
            lbl.halign = "right" if rtl else "left"

        content_w = max(text_w, img_w, dp(8))

        if lbl is not None:
            lbl.width = content_w
            lbl.text_size = (content_w, None)
            lbl.texture_update()
            lbl.height = max(lbl.texture_size[1], dp(18))

        self.width = content_w + pad2


# ------------------------------ صفحه ورود ------------------------------

class LoginScreen(Screen):
    mode = StringProperty("login")

    _APPEAR = ("logo_box", "title_lbl", "subtitle_lbl", "f_user", "f_pass", "f_btn", "f_switch")

    def on_pre_enter(self, *args):
        # عناصر صفحه یکی‌یکی و پشت سر هم ظاهر می‌شوند
        for i, name in enumerate(self._APPEAR):
            w = self.ids[name]
            Animation.cancel_all(w, "opacity")
            w.opacity = 0
            (
                Animation(d=0.05 + 0.06 * i)
                + Animation(opacity=1, d=0.35, t="out_quad")
            ).start(w)

    def _flash_error(self):
        err = self.ids.err
        Animation.cancel_all(err, "opacity")
        err.opacity = 0
        Animation(opacity=1, d=0.25, t="out_quad").start(err)

    def toggle_mode(self):
        self.mode = "signup" if self.mode == "login" else "login"
        self.ids.err.text = ""

    def submit(self):
        app = App.get_running_app()
        user = self.ids.user_input.text
        pwd = self.ids.pass_input.text

        try:
            if self.mode == "signup":
                storage.register(user, pwd)
            name = storage.login(user, pwd)
        except storage.AuthError as e:
            self.ids.err.text = app.fa(str(e))
            self._flash_error()
            return

        app.current_user = name
        storage.set_session(name)

        self.ids.user_input.text = ""
        self.ids.pass_input.text = ""
        self.ids.err.text = ""
        self.mode = "login"
        app.go("chat", "left")


# ------------------------------ صفحه چت ------------------------------

class ChatScreen(Screen):
    busy = BooleanProperty(False)
    pending_image = StringProperty("")
    show_chips = BooleanProperty(True)
    chips_h = NumericProperty(dp(46))    # ارتفاع نوار پیشنهادها (انیمیشنی)
    preview_h = NumericProperty(0)       # ارتفاع پیش‌نمایش عکس (انیمیشنی)

    def __init__(self, **kw):
        super().__init__(**kw)
        self.history = []
        self.chats = []
        self.current_chat_id = None
        self.typing_row = None
        self.gen = 0
        self._chips_built = False
        self._typing_event = None
        self._activity_bound = False

    def on_show_chips(self, inst, value):
        Animation.cancel_all(self, "chips_h")
        Animation(chips_h=dp(46) if value else 0, d=0.25, t="out_cubic").start(self)

    def on_pending_image(self, inst, value):
        Animation.cancel_all(self, "preview_h")
        Animation(preview_h=dp(64) if value else 0, d=0.22, t="out_cubic").start(self)

    def on_pre_enter(self, *args):
        app = App.get_running_app()

        if not self._chips_built:
            self._build_chips()

        self.gen += 1
        self._cancel_typing()
        self.busy = False
        self.pending_image = ""

        self.chats = storage.load_chats(app.current_user)
        if self.chats:
            selected = next((c for c in self.chats if c.get("id") == self.current_chat_id), self.chats[-1])
            self.current_chat_id = selected.get("id")
            self.history = selected.get("messages", [])
        else:
            self.history = []
            self.current_chat_id = None
        self._render_all()

    def _ensure_chat(self):
        if not self.current_chat_id:
            self.current_chat_id = uuid.uuid4().hex
            self.chats.append({"id": self.current_chat_id, "title": "گفت‌وگوی جدید", "messages": []})
        chat = next((c for c in self.chats if c.get("id") == self.current_chat_id), None)
        if chat is None:
            chat = {"id": self.current_chat_id, "title": "گفت‌وگوی جدید", "messages": []}
            self.chats.append(chat)
        chat["messages"] = self.history
        return chat

    def _save_chats(self):
        app = App.get_running_app()
        if not app.current_user:
            return
        chat = self._ensure_chat()
        chat["messages"] = self.history
        if chat.get("title") in ("", "گفت‌وگوی جدید"):
            first = next((m.get("text", "").strip() for m in self.history if m.get("role") == "user" and m.get("text", "").strip()), "")
            if first:
                chat["title"] = first[:38] + ("…" if len(first) > 38 else "")
        chat["updated"] = datetime.now().isoformat(timespec="seconds")
        storage.save_chats(app.current_user, self.chats)

    def open_history(self):
        app = App.get_running_app()
        self.chats = storage.load_chats(app.current_user)
        content = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(8))
        title_label = Label(text=app.fa("تاریخچه گفت‌وگوها"), font_name=app.font_name, size_hint_y=None, height=dp(42), font_size=sp(16))
        content.add_widget(title_label)
        listing = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(6))
        listing.bind(minimum_height=listing.setter("height"))
        scroll = ScrollView()
        scroll.add_widget(listing)
        if not self.chats:
            listing.add_widget(Label(text=app.fa("هنوز گفت‌وگویی ذخیره نشده."), size_hint_y=None, height=dp(50)))
        for chat in reversed(self.chats):
            title = chat.get("title") or "گفت‌وگوی بدون عنوان"
            btn = RButton(text=app.fa(title), size_hint_y=None, height=dp(48), bg_color=C_BOT, radius=dp(10), font_size=sp(14))
            btn.bind(on_release=lambda _btn, cid=chat.get("id"): select_chat(cid))
            listing.add_widget(btn)
        content.add_widget(scroll)
        close_btn = RButton(text=app.fa("بستن"), size_hint_y=None, height=dp(44), bg_color=C_USER)
        content.add_widget(close_btn)
        popup = Popup(title="", content=content, size_hint=(.92,.82), background="", background_color=C_BG)
        def select_chat(cid):
            popup.dismiss()
            self.gen += 1
            self._cancel_typing()
            self.busy = False
            self.pending_image = ""
            self.chats = storage.load_chats(app.current_user)
            item = next((c for c in self.chats if c.get("id") == cid), None)
            if item:
                self.current_chat_id = cid
                self.history = item.get("messages", [])
                self._render_all()
        close_btn.bind(on_release=lambda *_: popup.dismiss())
        popup.open()

    def _build_chips(self):
        app = App.get_running_app()

        for s in SUGGESTIONS:
            b = RButton(
                text=app.fa(s),
                size_hint=(None, 1),
                font_size=sp(13),
                bg_color=C_BOT,
                radius=dp(16),
            )

            b.bind(
                texture_size=lambda w, ts: setattr(w, "width", ts[0] + dp(28))
            )
            b.bind(on_release=lambda w, t=s: self.use_suggestion(t))
            self.ids.chips.add_widget(b)

        self._chips_built = True

    def use_suggestion(self, text):
        ti = self.ids.msg_input
        ti.text = text
        ti.focus = True

    def _render_all(self):
        self._cancel_typing()
        box = self.ids.msg_box
        box.clear_widgets()
        self.typing_row = None
        self.show_chips = not self.history

        # تعویض گفت‌وگو: کل لیست پیام‌ها نرم ظاهر می‌شود
        Animation.cancel_all(box, "opacity")
        box.opacity = 0
        Animation(opacity=1, d=0.25, t="out_quad").start(box)

        self.add_message(GREETING, False, animate=False)

        for m in self.history:
            img = m.get("image")
            if img and not os.path.exists(img):
                img = None

            self.add_message(
                m.get("text", ""),
                m["role"] == "user",
                img,
                m.get("error", False),
                animate=False,
            )

    def add_message(self, text, is_user, image=None, error=False, animate=True):
        bubble = Bubble(text, is_user, image, error)

        row = MsgRow(size_hint_y=None, padding=[dp(10), 0])
        row.bubble = bubble

        if is_user:
            row.add_widget(Widget())
            row.add_widget(bubble)
        else:
            row.add_widget(bubble)
            row.add_widget(Widget())

        bubble.bind(height=lambda w, h: setattr(row, "height", h))
        # با هر تغییر عرض صفحه، حباب خودش دوباره اندازه می‌گیرد
        row.bind(width=lambda r, w: bubble.set_max_width(w - dp(20)))
        bubble.set_max_width(self.ids.sv.width - dp(20))

        self.ids.msg_box.add_widget(row)
        if animate:
            row.appear()
        self.scroll_bottom()
        return row

    def scroll_bottom(self):
        sv = self.ids.sv

        Clock.schedule_once(lambda dt: setattr(sv, "scroll_y", 0), 0.1)
        Clock.schedule_once(lambda dt: setattr(sv, "scroll_y", 0), 0.4)

    # ---------------- انتخاب عکس ----------------

    def debug_log(self, text):
        """ثبت اطلاعات عیب‌یابی فقط در ترمینال؛ هرگز وارد گفت‌وگوی کاربر نمی‌شود."""
        _log("[picker]", text)

    def open_picker(self):
        """
        دکمه‌ی +:
          اندروید : انتخابگر خود سیستم (فایل‌ها/گالری)؛ بدون نیاز به مجوز. در Pydroid انتخابگر داخل برنامه
          ویندوز  : پنجره‌ی استاندارد Open (File Explorer)
          لینوکس/مک : پنجره‌ی tkinter، وگرنه انتخابگر داخل برنامه

        نکته: خود پنجره‌ی انتخاب یک فریم بعد باز می‌شود تا رها شدن لمس/کلیک کامل تمام شود
        (باز کردن پنجره‌ی مودال وسط رویداد لمس باعث گیر کردن دکمه می‌شد).
        """
        self.debug_log("+ release; platform=%s busy=%s" % (platform, self.busy))
        Clock.schedule_once(self._launch_picker, 0.05)

    def _launch_picker(self, dt=0):
        try:
            if platform == "android":
                ok, why = self._open_android_picker()
                if ok:
                    self.debug_log("android system picker opened")
                    return
                self.debug_log("android picker unavailable (%s); using in-app picker" % why)
            elif platform in ("win", "linux", "macosx"):
                if self._open_desktop_dialog():
                    return
                self.debug_log("system dialog unavailable; using in-app picker")

            self._open_popup()
        except Exception as exc:
            # خطای callbackهای Kivy فقط در ترمینال چاپ می‌شود و برنامه ساکت می‌ماند؛
            # اینجا علاوه بر ترمینال، داخل چت هم نشان داده می‌شود
            import traceback

            traceback.print_exc()
            self.add_message("باز کردن انتخابگر عکس ممکن نشد: %s" % exc, False, error=True)
            try:
                self._open_popup()
            except Exception as exc2:
                _log("[picker] in-app popup failed:", repr(exc2))

    def _open_desktop_dialog(self):
        """
        ویندوز: پنجره‌ی واقعی انتخاب فایل ویندوز را مستقیماً از Win32 باز می‌کند.
        نیازی به tkinter، نصب کتابخانه یا اجرای پردازش جداگانه نیست.
        """
        if platform == "win":
            try:
                path = self._win_native_dialog(None)
                # رشته خالی یعنی کاربر پنجره را بسته یا Cancel زده است.
                # در این حالت نباید انتخابگر دیگری باز شود.
                if path:
                    self.set_image(path)
                _log("[picker] Windows native dialog result:", repr(path))
                return True
            except Exception as exc:
                _log("[picker] Windows native dialog failed; trying tkinter:", repr(exc))
                # اگر API بومی ویندوز در این سیستم خطا داد، به انتخابگر استاندارد
                # Tkinter می‌رویم و در نهایت _launch_picker انتخابگر داخلی را باز می‌کند.
                return self._open_desktop_dialog_inprocess()

        # در سیستم‌های دسکتاپ غیر ویندوز، Tkinter راه جایگزین است.
        return self._open_desktop_dialog_inprocess()

    @staticmethod
    def _win_native_dialog(hwnd):
        """پنجره‌ی استاندارد «Open» ویندوز (همان File Explorer)، با مالک = پنجره‌ی برنامه."""
        import ctypes
        from ctypes import wintypes

        class OPENFILENAMEW(ctypes.Structure):
            _fields_ = [
                ("lStructSize", wintypes.DWORD),
                ("hwndOwner", wintypes.HWND),
                ("hInstance", wintypes.HINSTANCE),
                ("lpstrFilter", ctypes.c_void_p),
                ("lpstrCustomFilter", ctypes.c_void_p),
                ("nMaxCustFilter", wintypes.DWORD),
                ("nFilterIndex", wintypes.DWORD),
                ("lpstrFile", ctypes.c_void_p),
                ("nMaxFile", wintypes.DWORD),
                ("lpstrFileTitle", ctypes.c_void_p),
                ("nMaxFileTitle", wintypes.DWORD),
                ("lpstrInitialDir", ctypes.c_void_p),
                ("lpstrTitle", ctypes.c_void_p),
                ("Flags", wintypes.DWORD),
                ("nFileOffset", wintypes.WORD),
                ("nFileExtension", wintypes.WORD),
                ("lpstrDefExt", ctypes.c_void_p),
                ("lCustData", ctypes.c_void_p),
                ("lpfnHook", ctypes.c_void_p),
                ("lpTemplateName", ctypes.c_void_p),
                ("pvReserved", ctypes.c_void_p),
                ("dwReserved", wintypes.DWORD),
                ("FlagsEx", wintypes.DWORD),
            ]

        flt = ctypes.create_unicode_buffer(
            "Images\0*.png;*.jpg;*.jpeg;*.webp;*.bmp\0All files\0*.*\0\0", 128
        )
        title = ctypes.create_unicode_buffer("Select plant photo")
        buf = ctypes.create_unicode_buffer(32768)

        ofn = OPENFILENAMEW()
        ofn.lStructSize = ctypes.sizeof(OPENFILENAMEW)
        ofn.hwndOwner = hwnd or None
        ofn.lpstrFilter = ctypes.cast(flt, ctypes.c_void_p)
        ofn.nFilterIndex = 1
        ofn.lpstrFile = ctypes.cast(buf, ctypes.c_void_p)
        ofn.nMaxFile = 32768
        ofn.lpstrTitle = ctypes.cast(title, ctypes.c_void_p)
        # FILEMUSTEXIST | PATHMUSTEXIST | EXPLORER | NOCHANGEDIR
        ofn.Flags = 0x1000 | 0x800 | 0x80000 | 0x8

        comdlg32 = ctypes.WinDLL("comdlg32", use_last_error=True)
        get_open_file_name = comdlg32.GetOpenFileNameW
        get_open_file_name.argtypes = [ctypes.POINTER(OPENFILENAMEW)]
        get_open_file_name.restype = wintypes.BOOL

        ok = get_open_file_name(ctypes.byref(ofn))
        if not ok:
            err = comdlg32.CommDlgExtendedError()

            if err:
                raise OSError("CommDlgExtendedError=%d" % err)
            return ""  # کاربر انصراف داد
        return buf.value

    def _open_desktop_dialog_inprocess(self):
        """راه پشتیبان (برای نسخه‌ی exe): tkinter داخل همین پردازش."""
        try:
            import tkinter
            from tkinter import filedialog
        except Exception as exc:
            _log("[picker] tkinter unavailable:", repr(exc))
            return False

        root = None
        try:
            root = tkinter.Tk()
            root.withdraw()
            try:
                root.attributes("-topmost", True)
                root.lift()
                root.focus_force()
            except Exception:
                pass
            root.update_idletasks()
            path = filedialog.askopenfilename(
                parent=root,
                title="Select plant photo",
                filetypes=[
                    ("Images", "*.png *.jpg *.jpeg *.webp *.bmp"),
                    ("All files", "*.*"),
                ],
            )
        except Exception as exc:
            _log("[picker] tkinter dialog error:", repr(exc))
            return False
        finally:
            if root is not None:
                try:
                    root.destroy()
                except Exception:
                    pass

        _log("[picker] selected:", repr(path))
        if path:
            self.set_image(path)
        return True

    def _open_android_picker(self):
        """
        انتخابگر استاندارد اندروید (گالری/فایل‌ها). فقط در APK ساخته‌شده با buildozer کار می‌کند.
        در Pydroid ماژول android وجود ندارد؛ اینجا False برمی‌گردد و انتخابگر داخل برنامه باز می‌شود.
        """
        try:
            from android import activity
            from jnius import autoclass
        except Exception as exc:
            return False, "import: %r" % (exc,)

        try:
            Intent = autoclass("android.content.Intent")
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            BuildVersion = autoclass("android.os.Build$VERSION")

            # Android 13+: سیستم Photo Picker، بدون مجوز دسترسی سراسری به گالری.
            # نسخه‌های قدیمی‌تر: انتخابگر استاندارد فایل/تصویر اندروید.
            if BuildVersion.SDK_INT >= 33:
                intent = Intent("android.provider.action.PICK_IMAGES")
                intent.setType("image/*")
            else:
                intent = Intent(Intent.ACTION_GET_CONTENT)
                intent.setType("image/*")
                intent.addCategory(Intent.CATEGORY_OPENABLE)

            # فقط یک بار listener نتیجه ثبت می‌شود.
            if not self._activity_bound:
                activity.bind(on_activity_result=self._on_android_result)
                self._activity_bound = True

            try:
                PythonActivity.mActivity.startActivityForResult(intent, IMAGE_REQUEST_CODE)
            except Exception:
                # اگر Photo Picker روی رام دستگاه موجود نبود، به انتخابگر عمومی برگرد.
                if BuildVersion.SDK_INT < 33:
                    raise
                intent = Intent(Intent.ACTION_GET_CONTENT)
                intent.setType("image/*")
                intent.addCategory(Intent.CATEGORY_OPENABLE)
                PythonActivity.mActivity.startActivityForResult(intent, IMAGE_REQUEST_CODE)
            return True, ""
        except Exception as exc:
            _log("[Android picker]", repr(exc))
            return False, repr(exc)



    # ---------------- گالری داخل برنامه (اندروید) ----------------


    @staticmethod
    def _make_thumb(path, out, size=256):
        """کوچک‌شده‌ی عکس را با خود اندروید می‌سازد (بدون بارگذاری عکس کامل)."""
        from jnius import autoclass

        Factory = autoclass("android.graphics.BitmapFactory")
        Options = autoclass("android.graphics.BitmapFactory$Options")
        CompressFormat = autoclass("android.graphics.Bitmap$CompressFormat")
        FileOutputStream = autoclass("java.io.FileOutputStream")

        opts = Options()
        opts.inJustDecodeBounds = True
        Factory.decodeFile(path, opts)
        w, h = int(opts.outWidth), int(opts.outHeight)
        sample = 1
        while w > 0 and min(w, h) // (sample * 2) >= size:
            sample *= 2

        opts = Options()
        opts.inSampleSize = sample
        bmp = Factory.decodeFile(path, opts)
        if bmp is None:
            raise ValueError("decode failed")
        fos = FileOutputStream(out)
        bmp.compress(CompressFormat.JPEG, 80, fos)
        fos.close()
        bmp.recycle()


    def _on_android_result(self, request_code, result_code, intent):
        # این تابع روی thread خود اندروید صدا زده می‌شود؛ ویجتی را مستقیم لمس نمی‌کنیم
        if request_code != IMAGE_REQUEST_CODE or result_code != -1 or intent is None:
            return  # -1 یعنی RESULT_OK؛ غیر از آن کاربر انصراف داده

        try:
            uri = intent.getData()
        except Exception as exc:
            _log("[Android result]", exc)
            return
        if uri is None:
            return

        def start(dt):
            folder = os.path.join(App.get_running_app().user_data_dir, "picked")
            threading.Thread(
                target=self._copy_android_uri, args=(uri, folder), daemon=True
            ).start()

        Clock.schedule_once(start, 0)

    def _copy_android_uri(self, uri, folder):
        """عکس انتخاب‌شده (content://) را در حافظه‌ی برنامه کپی می‌کند."""
        try:
            path = self._copy_uri_to_file(uri, folder)
        except Exception as exc:
            _log("[Android copy]", exc)
            Clock.schedule_once(
                lambda dt: self.add_message(
                    "خواندن عکس انتخاب‌شده ناموفق بود.", False, error=True
                ),
                0,
            )
            return

        Clock.schedule_once(lambda dt: self.set_image(path), 0)

    @staticmethod
    def _copy_uri_to_file(uri, folder):
        from jnius import autoclass

        activity_obj = autoclass("org.kivy.android.PythonActivity").mActivity
        resolver = activity_obj.getContentResolver()

        mime = str(resolver.getType(uri) or "").lower()
        ext = {"image/png": ".png", "image/webp": ".webp", "image/bmp": ".bmp"}.get(
            mime, ".jpg"
        )
        os.makedirs(folder, exist_ok=True)
        target = os.path.join(folder, uuid.uuid4().hex + ext)

        try:
            # سریع: شناسه‌ی فایل را می‌گیریم و با پایتون یک‌جا کپی می‌کنیم
            # (خواندن بایت‌به‌بایت از InputStream با jnius برای یک عکس چند مگابایتی ده‌ها ثانیه طول می‌کشد)
            pfd = resolver.openFileDescriptor(uri, "r")
            fd = pfd.detachFd()
            with os.fdopen(fd, "rb") as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst, 256 * 1024)
            return target
        except Exception as exc:
            _log("[fd copy failed, trying bitmap]", exc)

        # راه پشتیبان: بارگذاری عکس با خود اندروید و ذخیره‌ی JPEG
        try:
            os.remove(target)
        except OSError:
            pass
        target = os.path.splitext(target)[0] + ".jpg"
        Media = autoclass("android.provider.MediaStore$Images$Media")
        CompressFormat = autoclass("android.graphics.Bitmap$CompressFormat")
        FileOutputStream = autoclass("java.io.FileOutputStream")
        bitmap = Media.getBitmap(resolver, uri)
        fos = FileOutputStream(target)
        bitmap.compress(CompressFormat.JPEG, 90, fos)
        fos.close()
        return target

    def _open_popup(self):
        """انتخابگر عکس داخل برنامه (Pydroid و کامپیوتر)."""
        app = App.get_running_app()

        # میان‌برها فقط برای پوشه‌هایی که واقعا وجود دارند
        places = []
        for label, p in (
            ("دوربین", "/storage/emulated/0/DCIM/Camera"),
            ("تصاویر", "/storage/emulated/0/Pictures"),
            ("دانلود", "/storage/emulated/0/Download"),
            ("حافظه", "/storage/emulated/0"),
            ("خانه", os.path.expanduser("~")),
        ):
            if os.path.isdir(p) and all(p != q for _, q in places):
                places.append((label, p))
        start = places[0][1] if places else BASE_DIR

        def listable(p):
            try:
                os.listdir(p)
                return True
            except OSError:
                return False

        chooser = FileChooserListView(
            path=start,
            # بدون حساسیت به بزرگی/کوچکی حروف (JPG و jpg هر دو)
            filters=[lambda folder, name: name.lower().endswith(IMAGE_EXTS)],
            size_hint=(1, 1),
        )

        content = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(8))

        if places:
            quick = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
            for label, p in places:
                b = RButton(
                    text=app.fa(label), font_size=sp(13), bg_color=C_BOT, radius=dp(10)
                )
                b.bind(on_release=lambda _b, p=p: setattr(chooser, "path", p))
                quick.add_widget(b)
            content.add_widget(quick)

        if platform == "android" and not any(listable(p) for _, p in places):
            content.add_widget(
                Label(
                    text=app.fa("اجازه‌ی دسترسی به حافظه را از تنظیمات بده"),
                    size_hint_y=None,
                    height=dp(28),
                    font_size=sp(12),
                    color=C_MUTED,
                )
            )

        content.add_widget(chooser)

        hint = Label(
            text="", size_hint_y=None, height=dp(22), font_size=sp(12), color=C_MUTED
        )
        content.add_widget(hint)

        popup = Popup(
            title=app.fa("انتخاب عکس گیاه"),
            title_font=app.font_name,
            title_align="center",
            content=content,
            size_hint=(0.96, 0.9),
            background="",
            background_color=C_BG,
            separator_color=C_USER,
        )

        def choose(*_):
            selection = chooser.selection or []
            if selection and os.path.isfile(selection[0]):
                path = os.path.abspath(selection[0])
                popup.dismiss()
                Clock.schedule_once(lambda dt: self.set_image(path), 0)
            else:
                hint.text = app.fa("اول یک عکس را انتخاب کن")

        buttons = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
        buttons.add_widget(
            RButton(text=app.fa("انتخاب"), bg_color=C_USER, on_release=choose)
        )
        buttons.add_widget(
            RButton(
                text=app.fa("لغو"),
                bg_color=C_BOT,
                on_release=lambda *_: popup.dismiss(),
            )
        )
        content.add_widget(buttons)

        chooser.bind(on_submit=lambda _c, path, *_: choose())
        popup.open()
    def set_image(self, path):
        try:
            ok = os.path.isfile(path) and path.lower().endswith(IMAGE_EXTS)
            too_big = ok and os.path.getsize(path) > MAX_IMAGE_MB * 1024 * 1024
        except OSError:
            ok, too_big = False, False

        if not ok:
            self.add_message("فایل انتخاب‌شده عکس معتبری نیست.", False, error=True)
        elif too_big:
            self.add_message(
                "حجم عکس بیشتر از %d مگابایت است." % MAX_IMAGE_MB,
                False,
                error=True,
            )
        else:
            self.pending_image = path

    def remove_image(self):
        self.pending_image = ""

    # ---------------- ارسال پیام ----------------

    def send(self):
        if self.busy:
            return

        app = App.get_running_app()
        ti = self.ids.msg_input

        text = ti.text.strip()
        image = self.pending_image or None

        if not text and not image:
            return

        snapshot = list(self.history)

        self.history.append({"role": "user", "text": text, "image": image})
        self._save_chats()

        self.show_chips = False
        self.add_message(text, True, image)

        ti.text = ""
        self.pending_image = ""

        self.busy = True
        row = self.typing_row = self.add_message(TYPING, False)
        Clock.schedule_once(lambda dt, r=row: self._pulse(r), 0.35)

        threading.Thread(
            target=self._worker,
            args=(self.gen, app.current_user, snapshot, text, image),
            daemon=True,
        ).start()

    def _worker(self, gen, user, history, text, image):
        try:
            reply = api_client.ask_ai(history, text, image)
            error = False
        except api_client.ApiError as e:
            reply = str(e)
            error = True
        except Exception as e:
            reply = "خطای غیرمنتظره: %s" % e
            error = True

        Clock.schedule_once(
            lambda dt: self._finish(gen, user, reply, error),
            0,
        )

    def _finish(self, gen, user, reply, error):
        if (
            gen != self.gen
            or user != App.get_running_app().current_user
        ):
            return

        if self.typing_row is not None:
            Animation.cancel_all(self.typing_row)
            self.ids.msg_box.remove_widget(self.typing_row)
            self.typing_row = None

        self._start_typing_reply(gen, user, str(reply), error)

    # ---------------- تایپ تدریجی پاسخ ----------------

    def _pulse(self, row):
        """حباب «در حال بررسی...» آرام کم‌رنگ و پررنگ می‌شود."""
        if row is not self.typing_row:
            return
        anim = (
            Animation(opacity=0.4, d=0.7, t="in_out_sine")
            + Animation(opacity=1, d=0.7, t="in_out_sine")
        )
        anim.repeat = True
        anim.start(row)

    def _cancel_typing(self):
        if self.typing_row is not None:
            Animation.cancel_all(self.typing_row)
        if self._typing_event is not None:
            self._typing_event.cancel()
            self._typing_event = None

    def _start_typing_reply(self, gen, user, reply, error):
        """پاسخ را کم‌کم نمایش می‌دهد و متن کامل را ذخیره می‌کند."""

        self._cancel_typing()

        row = self.add_message("", False, error=error)
        bubble = row.bubble
        # مارک‌داون (ستاره، # و ...) یک‌بار روی کل متن پاک می‌شود، بعد پیشوندهایش نمایش داده می‌شود
        shown = reply if error else clean_markdown(reply)

        def finish():
            self._typing_event = None
            self.history.append({"role": "assistant", "text": reply, "error": error})
            self._save_chats()
            self.busy = False

        if not shown:
            finish()
            return

        state = {"i": 0}
        step = max(2, len(shown) // 100)  # پاسخ‌های بلند هم حدود چند ثانیه طول می‌کشند

        def update_text(dt):
            if gen != self.gen or user != App.get_running_app().current_user:
                self._cancel_typing()
                return False

            try:
                state["i"] = min(state["i"] + step, len(shown))
                bubble.set_text(shown[: state["i"]])
                self.scroll_bottom()
            except Exception as exc:
                # هر خطایی در نمایش نباید دکمه‌ها را برای همیشه قفل کند
                _log("[typing]", exc)
                state["i"] = len(shown)
                try:
                    bubble.set_text(shown)
                except Exception:
                    pass

            if state["i"] >= len(shown):
                finish()
                return False
            return True

        self._typing_event = Clock.schedule_interval(update_text, 0.03)

    # ---------------- منو ----------------

    def new_chat(self):
        app = App.get_running_app()

        self.gen += 1
        self._cancel_typing()
        self.busy = False
        self.pending_image = ""
        # مکالمه جاری حفظ می‌شود؛ چت جدید یک شناسه مستقل می‌گیرد.
        if self.history:
            self._save_chats()
        self.current_chat_id = None
        self.history = []
        self._render_all()

    def logout(self):
        app = App.get_running_app()

        self.gen += 1
        self._cancel_typing()
        self.busy = False
        storage.clear_session()
        app.current_user = ""
        app.go("login", "right")


# ------------------------- اندازه‌ی پنجره روی کامپیوتر -------------------------

def _screen_size():
    """اندازه‌ی صفحه‌ی نمایش؛ اگر پیدا نشد یک لپ‌تاپ معمولی فرض می‌شود."""
    if platform in ("win", "linux"):
        try:
            import tkinter

            r = tkinter.Tk()
            r.withdraw()
            size = (r.winfo_screenwidth(), r.winfo_screenheight())
            r.destroy()
            return size
        except Exception:
            pass
    return 1366, 768


def fit_window_like_phone():
    """
    پنجره را به شکل یک گوشی (نسبت تقریبی ۹ به ۱۹) و وسط صفحه باز می‌کند، طوری که
    روی لپ‌تاپ‌های کوچک هم نوار تایپ پایین صفحه بیرون نزند. بعدا می‌شود اندازه‌اش را
    عوض کرد و رابط خودش تطبیق پیدا می‌کند.
    """
    sw, sh = _screen_size()
    h = int(min(820, sh * 0.80))
    w = int(min(430, max(340, h * 0.47)))
    Window.size = (w, h)
    try:
        Window.left = max(0, int((sw - w) / 2))
        Window.top = max(0, int((sh - h) / 2 * 0.8))
    except Exception:
        pass
    Window.minimum_width = 320
    Window.minimum_height = 480


# ------------------------------ برنامه ------------------------------

class ChatbotApp(App):
    # Kivy این فایل را پیش از build و فقط یک بار بارگذاری می‌کند.
    # نام فایل با نام برنامه (chatbot.kv) یکسان است؛ مسیر را صریح می‌کنیم.
    kv_file = os.path.join(BASE_DIR, "chatbot.kv")
    logo_path = os.path.join(BASE_DIR, "assets", "logo.webp")
    font_name = StringProperty("Roboto")
    current_user = StringProperty("")

    def fa(self, text):
        return shape_line(text)

    def _find_font(self):
        fonts_dir = os.path.join(BASE_DIR, "fonts")

        names = (
            ([FONT_FILE] if FONT_FILE else [])
            + ["Vazir.ttf", "Vazir-Regular.ttf", "Vazirmatn-Regular.ttf"]
        )

        for n in names:
            p = os.path.join(fonts_dir, n)
            if os.path.exists(p):
                return p

        if os.path.isdir(fonts_dir):
            ttfs = sorted(
                f for f in os.listdir(fonts_dir) if f.lower().endswith(".ttf")
            )
            if ttfs:
                return os.path.join(fonts_dir, ttfs[0])

        for p in SYSTEM_FONTS:
            if os.path.exists(p):
                return p

        return None

    def _register_font(self):
        regular = self._find_font()

        if not regular:
            _log(
                "[هشدار] فونت فارسی پیدا نشد؛ "
                "فایل فونت را در پوشه fonts بگذار."
            )
            return

        d = os.path.dirname(regular)
        bold = next(
            (
                os.path.join(d, n)
                for n in ("Vazir-Bold.ttf", "Vazirmatn-Bold.ttf")
                if os.path.exists(os.path.join(d, n))
            ),
            regular,
        )

        LabelBase.register(name="Vazir", fn_regular=regular, fn_bold=bold)
        self.font_name = "Vazir"
        pt.set_font(self.font_name)
        _log("[فونت]", regular)

    def build(self):
        self.title = "پزشک گیاه"

        if not HAS_SHAPING:
            _log(
                "[هشدار] arabic-reshaper و python-bidi نصب نیستند؛ "
                "فارسی درست نمایش داده نمی‌شود."
            )

        Window.clearcolor = C_BG
        Window.softinput_mode = "below_target"

        if platform in ("win", "linux", "macosx"):
            fit_window_like_phone()

        self._register_font()

        # chatbot.kv پیش از build توسط App.kv_file بارگذاری شده است.
        # اینجا نباید Builder.load_file را دوباره صدا بزنیم.
        sm = ScreenManager(transition=SlideTransition(duration=0.3))
        sm.add_widget(LoginScreen(name="login"))
        sm.add_widget(ChatScreen(name="chat"))

        user = storage.get_session()
        if user:
            self.current_user = user
            sm.current = "chat"

        return sm

    def go(self, screen, direction="left"):
        """رفتن به یک صفحه با انیمیشن اسلاید."""
        self.root.transition.direction = direction
        self.root.current = screen

    def on_pause(self):
        # مهم: بدون این، اندروید برنامه را هنگام باز شدن انتخابگر عکس (یا هر
        # برنامه‌ی دیگر) کاملا می‌بندد و دکمه‌ی + «کار نمی‌کند».
        return True

    def on_resume(self):
        pass


if __name__ == "__main__":
    ChatbotApp().run()
