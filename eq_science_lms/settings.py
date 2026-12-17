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

# --- รองรับการเปิดใช้งานชั่วคราวผ่าน Tunnel / โฮสต์ฟรี (ดู DEPLOY_TEMPORARY.md) ---
# เว็บที่อยู่หลัง Tunnel/Proxy แบบ https ต้องบอก Django ให้ไว้ใจ origin เหล่านี้
# ไม่เช่นนั้นทุกฟอร์ม (ล็อกอิน ฯลฯ) จะขึ้น 403 CSRF — เพิ่มโดเมนอื่นได้ผ่านตัวแปร DJANGO_CSRF_TRUSTED_ORIGINS
CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.environ.get(
        "DJANGO_CSRF_TRUSTED_ORIGINS",
        "https://*.trycloudflare.com,https://*.ngrok-free.app,https://*.ngrok-free.dev,https://*.pythonanywhere.com",
    ).split(",")
    if origin.strip()
]
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
# YouTube ต้องการ Referer เพื่อยอมให้ฝังวิดีโอ (ค่าเริ่มต้นของ Django คือ same-origin ซึ่งไม่ส่ง Referer ออกไป)
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"

# --- ความปลอดภัยเมื่อรันโหมดใช้งานจริง (DJANGO_DEBUG=False) ---
# ถ้าลืมตั้งค่าสำคัญ ระบบจะ "ไม่ยอมเริ่มทำงาน" พร้อมบอกสาเหตุ แทนที่จะเปิดเว็บทั้งที่ไม่ปลอดภัย
if not DEBUG:
    from django.core.exceptions import ImproperlyConfigured

    if SECRET_KEY.startswith("django-insecure"):
        raise ImproperlyConfigured(
            "โหมดใช้งานจริงต้องตั้งค่า DJANGO_SECRET_KEY เป็นข้อความสุ่มยาวๆ ของตัวเอง (ห้ามใช้ค่าเริ่มต้นในไฟล์นี้)"
        )
    if ALLOWED_HOSTS == ["*"]:
        raise ImproperlyConfigured(
            "โหมดใช้งานจริงต้องตั้งค่า DJANGO_ALLOWED_HOSTS เป็นโดเมนของเว็บ เช่น ชื่อคุณ.pythonanywhere.com"
        )
    # Production ใช้ HTTPS เท่านั้น; ระหว่างทดสอบ HTTP ต้องปิดทั้ง redirect และ secure cookies
    SECURE_SSL_REDIRECT = os.environ.get("DJANGO_SECURE_SSL_REDIRECT", "True") == "True"
    SECURE_HSTS_SECONDS = int(os.environ.get("DJANGO_SECURE_HSTS_SECONDS", "3600"))
    SESSION_COOKIE_SECURE = os.environ.get("DJANGO_SECURE_COOKIES", "True") == "True"
    CSRF_COOKIE_SECURE = SESSION_COOKIE_SECURE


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
    "storages",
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
# Database — SQLite by default; optional PostgreSQL via DATABASE_URL
# =========================================================================
DATABASE_URL = os.environ.get("DATABASE_URL")
if DATABASE_URL:
    import dj_database_url

    DATABASES = {
        "default": dj_database_url.parse(
            DATABASE_URL,
            conn_max_age=0,
            ssl_require=True,
        )
    }
elif os.environ.get("VERCEL") == "1":
    from django.core.exceptions import ImproperlyConfigured

    raise ImproperlyConfigured(
        "Vercel requires a persistent PostgreSQL database. "
        "Set DATABASE_URL in the Vercel project environment variables."
    )
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": Path(os.environ.get("DJANGO_SQLITE_PATH", BASE_DIR / "db.sqlite3")),
        }
    }


# =========================================================================
# Password validation
# =========================================================================
AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 6},
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]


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
STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

MEDIA_URL = "/media/"
MEDIA_ROOT = Path(os.environ.get("DJANGO_MEDIA_ROOT", BASE_DIR / "media"))

# Google integrations are optional until their IDs are configured. Keep the service
# account file outside the repository and grant it access to the selected resources.
GOOGLE_SERVICE_ACCOUNT_FILE = os.environ.get("GOOGLE_SERVICE_ACCOUNT_FILE")
GOOGLE_SHEETS_SPREADSHEET_ID = os.environ.get("GOOGLE_SHEETS_SPREADSHEET_ID")
GOOGLE_DRIVE_FOLDER_ID = os.environ.get("GOOGLE_DRIVE_FOLDER_ID")
SITE_BASE_URL = os.environ.get("SITE_BASE_URL", "").rstrip("/")

if GOOGLE_SHEETS_SPREADSHEET_ID or GOOGLE_DRIVE_FOLDER_ID:
    from django.core.exceptions import ImproperlyConfigured

    if not GOOGLE_SERVICE_ACCOUNT_FILE:
        raise ImproperlyConfigured(
            "Set GOOGLE_SERVICE_ACCOUNT_FILE to enable Google Sheets or Drive."
        )
    if not Path(GOOGLE_SERVICE_ACCOUNT_FILE).is_file():
        raise ImproperlyConfigured(
            "GOOGLE_SERVICE_ACCOUNT_FILE must point to an existing service-account JSON file."
        )

# Vercel's filesystem is temporary, so uploaded media must use persistent storage.
AWS_STORAGE_BUCKET_NAME = os.environ.get("AWS_STORAGE_BUCKET_NAME")
if AWS_STORAGE_BUCKET_NAME and not GOOGLE_DRIVE_FOLDER_ID:
    from django.core.exceptions import ImproperlyConfigured

    AWS_S3_REGION_NAME = os.environ.get("AWS_S3_REGION_NAME") or None
    AWS_S3_ENDPOINT_URL = os.environ.get("AWS_S3_ENDPOINT_URL") or None
    missing_storage_credentials = [
        variable
        for variable in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY")
        if not os.environ.get(variable)
    ]
    if missing_storage_credentials:
        raise ImproperlyConfigured(
            "S3-compatible media storage requires " + ", ".join(missing_storage_credentials)
        )
    if AWS_S3_ENDPOINT_URL and not AWS_S3_REGION_NAME:
        raise ImproperlyConfigured(
            "AWS_S3_REGION_NAME is required when AWS_S3_ENDPOINT_URL is configured "
            "(use 'auto' for Cloudflare R2)."
        )

    STORAGES = {
        "default": {
            "BACKEND": "storages.backends.s3.S3Storage",
            "OPTIONS": {
                "bucket_name": AWS_STORAGE_BUCKET_NAME,
                "region_name": AWS_S3_REGION_NAME,
                "endpoint_url": AWS_S3_ENDPOINT_URL,
                "access_key": os.environ["AWS_ACCESS_KEY_ID"],
                "secret_key": os.environ["AWS_SECRET_ACCESS_KEY"],
                "querystring_auth": True,
                "file_overwrite": False,
            },
        },
        "staticfiles": {
            "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
        },
    }
elif os.environ.get("VERCEL") == "1" and not GOOGLE_DRIVE_FOLDER_ID:
    from django.core.exceptions import ImproperlyConfigured

    raise ImproperlyConfigured(
        "Vercel requires S3-compatible persistent media storage. "
        "Set AWS_STORAGE_BUCKET_NAME, AWS_ACCESS_KEY_ID, and AWS_SECRET_ACCESS_KEY."
    )

# Explicit Drive configuration takes precedence over S3 for user-uploaded media.
if GOOGLE_DRIVE_FOLDER_ID:
    STORAGES = {
        "default": {
            "BACKEND": "lms.integrations.google_drive.GoogleDriveStorage",
        },
        "staticfiles": {
            "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
        },
    }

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
