"""
Django settings for the EQ.Science Center LMS project.

ระบบคอร์สเรียน EQ.Science Center
ระบบบริหารจัดการการเรียนการสอนออนไลน์ (Learning Management System)

รันเซิร์ฟเวอร์: python manage.py runserver
"""

import os
from pathlib import Path

# BASE_DIR = โฟลเดอร์รากของโปรเจกต์ (ที่มีไฟล์ manage.py)
BASE_DIR = Path(__file__).resolve().parent.parent


# =========================================================================
# SECURITY WARNING: เปลี่ยนค่าเหล่านี้ก่อนนำระบบขึ้นใช้งานจริง (production)!
# =========================================================================
SECRET_KEY = os.environ.get(
    "DJANGO_SECRET_KEY",
    "django-insecure-eq-science-center-CHANGE-THIS-KEY-BEFORE-PRODUCTION-9f8x2",
)

# ตั้งเป็น False เมื่อใช้งานจริง แล้วกำหนด ALLOWED_HOSTS ให้ถูกต้อง
DEBUG = os.environ.get("DJANGO_DEBUG", "True") == "True"

ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "*").split(",")


# =========================================================================
# Application definition
# =========================================================================
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    # แอปหลักของระบบ LMS
    "lms.apps.LmsConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "eq_science_lms.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "lms.context_processors.site_branding",
            ],
        },
    },
]

WSGI_APPLICATION = "eq_science_lms.wsgi.application"
ASGI_APPLICATION = "eq_science_lms.asgi.application"


# =========================================================================
# Database — ใช้ SQLite เพื่อให้รันได้ทันทีโดยไม่ต้องตั้งค่าเพิ่มเติม
# (สามารถเปลี่ยนเป็น PostgreSQL/MySQL ภายหลังได้ตามต้องการ)
# =========================================================================
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}


# =========================================================================
# Password validation
# =========================================================================
AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 6},
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]
# หมายเหตุ: ปรับ min_length หรือปิดบางตัวได้หากต้องการตั้งรหัสผ่านง่ายๆ ให้เด็กเล็ก


# =========================================================================
# Internationalization — ตั้งค่าเป็นภาษาไทย โซนเวลาไทย
# =========================================================================
LANGUAGE_CODE = "th"
TIME_ZONE = "Asia/Bangkok"
USE_I18N = True
USE_TZ = True


# =========================================================================
# Static & media files
# =========================================================================
STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

# ขนาดไฟล์อัปโหลดสูงสุดที่ยอมให้ใช้หน่วยความจำก่อนเขียนลงดิสก์ชั่วคราว (10 MB)
FILE_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# =========================================================================
# Auth / Login redirects
# =========================================================================
LOGIN_URL = "lms:login"
LOGIN_REDIRECT_URL = "lms:post_login_redirect"
LOGOUT_REDIRECT_URL = "lms:dashboard"


# =========================================================================
# ชื่อระบบที่แสดงบน Navbar / Header (ใช้ผ่าน context processor)
# =========================================================================
SITE_NAME = "EQ.Science Center Learning Management System"
SITE_SHORT_NAME = "EQ.Science Center"
