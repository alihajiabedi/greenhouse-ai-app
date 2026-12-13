[app]

# مشخصات برنامه
title = پزشک گیاه
package.name = plantdoctor
package.domain = org.ghasregol
source.dir = .
source.include_exts = py,kv,png,jpg,jpeg,webp,bmp,ttf,txt,json
source.exclude_dirs = .git,.venv,venv,bin,__pycache__,tests
version = 1.0.0

# وابستگی‌های پایتون مورد استفاده در پروژه
requirements = python3,kivy,requests,pillow,arabic-reshaper,python-bidi,pyjnius

# رابط کاربری
orientation = portrait
fullscreen = 0

# آیکون اصلی و آیکون تطبیقی اندروید، از لوگوی موجود پروژه
icon.filename = %(source.dir)s/assets/icon.png
icon.adaptive_foreground.filename = %(source.dir)s/assets/icon_fg.png
icon.adaptive_background.filename = %(source.dir)s/assets/icon_bg.png

# دسترسی‌ها: انتخاب عکس با Photo Picker سیستم انجام می‌شود و مجوز گالری لازم ندارد.
# INTERNET برای ارتباط با API هوش مصنوعی ضروری است.
android.permissions = INTERNET

# تنظیمات اندروید مطابق محیط WSL قبلی
android.api = 36
android.minapi = 24
android.ndk = 29
android.archs = arm64-v8a,armeabi-v7a
android.accept_sdk_license = True

# نسخه python-for-android قبلی که در محیط WSL استفاده شده
p4a.branch = develop

[buildozer]
log_level = 2
warn_on_root = 1
