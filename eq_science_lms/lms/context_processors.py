from django.conf import settings


def site_branding(request):
    """ทำให้ทุก Template เรียกใช้ชื่อระบบ (Navbar/Header) ได้ทันทีโดยไม่ต้องส่งจาก View."""
    return {
        "SITE_NAME": getattr(settings, "SITE_NAME", "EQ.Science Center Learning Management System"),
        "SITE_SHORT_NAME": getattr(settings, "SITE_SHORT_NAME", "EQ.Science Center"),
    }
