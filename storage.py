# -*- coding: utf-8 -*-
"""ذخیره کاربران، نشست و تاریخچه چت به شکل JSON محلی."""
import hashlib
import hmac
import json
import os
import secrets
from kivy.app import App

class AuthError(Exception):
    pass

def _dir():
    d = App.get_running_app().user_data_dir
    os.makedirs(d, exist_ok=True)
    return d

def _path(name):
    return os.path.join(_dir(), name)

def _read(name, default):
    try:
        with open(_path(name), "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default

def _write(name, data):
    tmp = _path(name) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, _path(name))

def _norm(username):
    return (username or "").strip().lower()

def _hash(password, salt_hex):
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), 100000).hex()

# حساب کاربری
def register(username, password):
    u = _norm(username)
    if len(u) < 3:
        raise AuthError("نام کاربری حداقل ۳ حرف باشد.")
    if len(password or "") < 6:
        raise AuthError("رمز عبور حداقل ۶ کاراکتر باشد.")
    users = _read("users.json", {})
    if u in users:
        raise AuthError("این نام کاربری قبلا ثبت شده.")
    salt = secrets.token_hex(16)
    users[u] = {"salt": salt, "hash": _hash(password, salt)}
    _write("users.json", users)

def login(username, password):
    u = _norm(username)
    users = _read("users.json", {})
    rec = users.get(u)
    if not rec or not hmac.compare_digest(rec["hash"], _hash(password or "", rec["salt"])):
        raise AuthError("نام کاربری یا رمز عبور اشتباه است.")
    return u

# نشست
def get_session():
    name = _read("session.json", {}).get("user")
    return name if name and name in _read("users.json", {}) else None

def set_session(username):
    _write("session.json", {"user": username})

def clear_session():
    _write("session.json", {})

# تاریخچه قدیمی، برای سازگاری
def _history_file(username):
    return "history_%s.json" % hashlib.sha1(username.encode("utf-8")).hexdigest()[:16]

def load_history(username):
    data = _read(_history_file(username), [])
    return data if isinstance(data, list) else []

def save_history(username, history):
    _write(_history_file(username), history)

# تاریخچه چندگفت‌وگویی
def _chats_file(username):
    return "chats_%s.json" % hashlib.sha1(username.encode("utf-8")).hexdigest()[:16]

def load_chats(username):
    data = _read(_chats_file(username), None)
    if isinstance(data, list):
        return data
    # مکالمات نسخه قبلی را در اولین اجرا به عنوان یک چت منتقل می‌کند.
    old = load_history(username)
    if old:
        chat = {"id": "legacy", "title": "گفت‌وگوی قبلی", "messages": old}
        data = [chat]
        save_chats(username, data)
        return data
    return []

def save_chats(username, chats):
    _write(_chats_file(username), chats)
