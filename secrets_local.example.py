# -*- coding: utf-8 -*-
"""
نمونه‌ی تنظیم کلیدهای API.

این فایل را کپی کن و اسم کپی را secrets_local.py بگذار،
بعد کلیدهای واقعی خودت را داخلش بنویس.
فایل secrets_local.py در .gitignore است و روی گیت‌هاب آپلود نمی‌شود.
"""

# سرویس‌ها به ترتیب اولویت امتحان می‌شوند.
# name    : نام دلخواه برای تشخیص سرویس در گزارش خطا
# url     : آدرس کامل chat/completions
# key     : کلید API
# model   : نام مدل همان سرویس
# timeout : حداکثر زمان انتظار بر حسب ثانیه (اختیاری)
API_PROVIDERS = [
    {
        "name": "Groq 1",
        "url": "https://api.groq.com/openai/v1/chat/completions",
        "key": "YOUR_GROQ_KEY_HERE",
        "model": "openai/gpt-oss-120b",
        "timeout": 90,
    },
    {
        "name": "Groq 2",
        "url": "https://api.groq.com/openai/v1/chat/completions",
        "key": "YOUR_GROQ_KEY_HERE",
        "model": "qwen/qwen3.8-27b",
        "timeout": 90,
    },
]
