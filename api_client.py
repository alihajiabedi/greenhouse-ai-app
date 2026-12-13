# -*- coding: utf-8 -*-
"""
اتصال به API هوش مصنوعی (پزشک گیاه).

"""
import base64
import io
import mimetypes

import requests

# ====================== تنظیم API ها ======================
# کلیدهای API داخل این فایل نوشته نمی‌شوند (تا روی گیت‌هاب لو نروند).
# آن‌ها را در فایل secrets_local.py بنویس. نمونه: secrets_local.example.py
try:
    from secrets_local import API_PROVIDERS
except ImportError:
    API_PROVIDERS = []  # فایل secrets_local.py ساخته نشده است
# ============================================================

SYSTEM_PROMPT = (
    "تو پزشک گیاه و متخصص نگهداری گیاهان آپارتمانی و باغچه هستی. "
    "به فارسی ساده و محترمانه پاسخ بده، مگر کاربر زبان دیگری بخواهد. "
    "پاسخ را کوتاه و کاربردی نگه دار: معمولاً ۳ تا ۵ جمله یا حداکثر ۴ نکته. "
    "از مقدمه، تکرار سؤال و توضیحات طولانی خودداری کن. "
    "اگر عکس فرستاده شد، فقط نشانه‌های مهم قابل مشاهده را بگو و تشخیص را قطعی جلوه نده. "
    "محتمل‌ترین علت و اقدام عملی بعدی را پیشنهاد بده. "
    "اگر اطلاعات ضروری کم است، حداکثر ۲ سؤال کوتاه بپرس و یک توصیه اولیه بی‌خطر بده. "
    "در پیشنهاد سم یا قارچ‌کش، اول راهکار کم‌خطر را بگو و تأکید کن دستور برچسب رعایت شود. "
    "اگر موضوع نامرتبط است، کوتاه توضیح بده که تخصصت گیاه‌پزشکی است."
)

DEFAULT_IMAGE_PROMPT = (
    "این عکس گیاه من است. لطفا نوع گیاه، مشکل احتمالی و روش درمان را بگو."
)
MAX_HISTORY = 8
MAX_HISTORY_CHARS = 900
MAX_OUTPUT_TOKENS = 320
TIMEOUT = 90
MAX_IMAGE_SIDE = 1024


class ApiError(Exception):
    """خطایی که پیامش مستقیم به کاربر نشان داده می‌شود."""


def _encode_image(path):
    """عکس را (در صورت وجود Pillow) کوچک می‌کند و به data-URL تبدیل می‌کند."""
    try:
        from PIL import Image
        img = Image.open(path)
        img.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=78)
        data, mime = buf.getvalue(), "image/jpeg"
    except Exception:
        with open(path, "rb") as f:
            data = f.read()
        mime = mimetypes.guess_type(path)[0] or "image/jpeg"
    return "data:%s;base64,%s" % (mime, base64.b64encode(data).decode("ascii"))


def _build_payload(history, user_text, image_path, model=None):
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    for m in history[-MAX_HISTORY:]:
        if m.get("error"):
            continue
        content = m.get("text") or ("(عکس گیاه)" if m.get("image") else "")
        if content:
            content = content.strip()
            if len(content) > MAX_HISTORY_CHARS:
                content = content[:MAX_HISTORY_CHARS].rstrip() + "…"
            messages.append({
                "role": "user" if m["role"] == "user" else "assistant",
                "content": content,
            })

    if image_path:
        content = [
            {"type": "text", "text": user_text or DEFAULT_IMAGE_PROMPT},
            {"type": "image_url", "image_url": {"url": _encode_image(image_path)}},
        ]
    else:
        content = user_text
    messages.append({"role": "user", "content": content})

    return {
        "model": model or "model",
        "messages": messages,
        "temperature": 0.3,
        "max_tokens": MAX_OUTPUT_TOKENS,
    }


def _parse_response(data):
    """متن جواب را از پاسخ API بیرون می‌کشد."""
    try:
        return data["choices"][0]["message"]["content"].strip()
    except Exception:
        raise ApiError("پاسخ API قابل خواندن نبود. تابع _parse_response را با فرمت API خودت تنظیم کن.")


def _error_text(resp):
    """متن خطای سرویس را بدون افشای کلید API استخراج می‌کند."""
    try:
        data = resp.json()
        err = data.get("error", data)
        if isinstance(err, dict):
            return str(err.get("message") or err.get("code") or err)
        return str(err)
    except Exception:
        return (resp.text or "")[:500]


def _should_failover(status_code, error_text):
    """
    مشخص می‌کند خطا موقتی/مرتبط با سهمیه است و باید API بعدی امتحان شود.
    خطاهای واضح مربوط به درخواست نامعتبر، جز در خطاهای محدودیت توکن، تکرار نمی‌شوند.
    """
    message = (error_text or "").lower()

    # خطاهای احراز هویت، سهمیه، محدودیت نرخ، زمان و سرور
    if status_code in (401, 403, 402, 408, 425, 429):
        return True
    if 500 <= status_code <= 599:
        return True
    if status_code == 404:
        # ممکن است آدرس یا مدل در این سرویس وجود نداشته باشد؛ سرویس بعدی را امتحان کن.
        return True

    # بعضی ارائه‌دهنده‌ها محدودیت Context/Token را با HTTP 400 برمی‌گردانند.
    token_errors = (
        "context_length", "context length", "maximum context",
        "max context", "token limit", "too many tokens",
        "prompt is too long", "request too large",
        "max_tokens", "input is too long",
    )
    return status_code == 400 and any(x in message for x in token_errors)


def ask_ai(history, user_text, image_path=None):
    """
    ارسال درخواست به API ها به ترتیب اولویت.
    در خطای موقت، اتمام سهمیه، timeout یا کلید نامعتبر، API بعدی امتحان می‌شود.
    """
    providers = [
        p for p in API_PROVIDERS
        if p.get("url") and p.get("model")
        and p.get("key") and not str(p["key"]).startswith("YOUR_")
    ]

    if not providers:
        raise ApiError(
            "هیچ API فعالی تنظیم نشده است. در فایل secrets_local.py "
            "برای حداقل یک سرویس، key و model و url را وارد کن."
        )

    # تصویر فقط یک بار خوانده و کدگذاری می‌شود؛ در تلاش‌های بعدی تکرار نمی‌شود.
    payload_base = _build_payload(history, user_text, image_path)
    failures = []

    for index, provider in enumerate(providers):
        name = provider.get("name") or ("API %d" % (index + 1))
        url = provider["url"]
        key = provider["key"]
        model = provider["model"]
        timeout = provider.get("timeout", TIMEOUT)

        payload = dict(payload_base)
        payload["model"] = model

        headers = {
            "Authorization": "Bearer " + key,
            "Content-Type": "application/json",
        }

        try:
            resp = requests.post(
                url,
                headers=headers,
                json=payload,
                timeout=timeout,
            )
        except requests.exceptions.Timeout:
            failures.append("%s: زمان پاسخ‌گویی تمام شد" % name)
            continue
        except requests.exceptions.ConnectionError:
            failures.append("%s: اتصال برقرار نشد" % name)
            continue
        except requests.exceptions.RequestException as exc:
            failures.append("%s: خطای ارتباطی (%s)" % (name, exc))
            continue
        except OSError:
            # خطای خواندن فایل محلی، مثل عکس، با عوض کردن API حل نمی‌شود.
            raise ApiError("خواندن فایل تصویر ممکن نشد.")

        if resp.status_code >= 400:
            detail = _error_text(resp)
            if _should_failover(resp.status_code, detail):
                failures.append(
                    "%s: خطای %d، انتقال به API بعدی" % (name, resp.status_code)
                )
                continue

            # خطای درخواست/پارامتر معمولاً در تمام سرویس‌ها تکرار می‌شود.
            raise ApiError(
                "درخواست به %s ناموفق بود (HTTP %d): %s"
                % (name, resp.status_code, detail[:300])
            )

        try:
            data = resp.json()
        except ValueError:
            failures.append("%s: پاسخ JSON معتبر نبود" % name)
            continue

        try:
            answer = _parse_response(data)
            if answer:
                return answer
            failures.append("%s: پاسخ خالی بود" % name)
        except ApiError as exc:
            failures.append("%s: %s" % (name, str(exc)))

    details = "\\n".join("- " + item for item in failures)
    raise ApiError(
        "تمام API های تنظیم‌شده ناموفق بودند.\n"
        "لطفاً کلیدها، اعتبار و اتصال اینترنت را بررسی کن.\n" + details
    )
