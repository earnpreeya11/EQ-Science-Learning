"""
permissions.py — ตัวช่วยตรวจสอบสิทธิ์การใช้งาน

- staff_required: จำกัดเฉพาะแอดมิน/สตาฟ (หลังบ้าน)
- has_level_access: แอดมินเข้าถึงได้ทุกเลเวลเสมอ, นักเรียนต้องถูกปลดล็อกก่อน
"""
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied


def get_student_profile(user):
    """คืนค่า StudentProfile ของผู้ใช้ หรือ None (เช่น บัญชีแอดมินที่ไม่มีโปรไฟล์นักเรียน)"""
    if not getattr(user, "is_authenticated", False):
        return None
    return getattr(user, "student_profile", None)


def has_level_access(user, level):
    """แอดมินเข้าถึงได้ทุกเลเวลเสมอเพื่อตรวจสอบ/พรีวิวเนื้อหา
    นักเรียนทั่วไปต้องมี CourseLevelAccess.unlocked=True เท่านั้นจึงจะเข้าดูได้
    """
    if user.is_staff:
        return True
    profile = get_student_profile(user)
    if not profile:
        return False
    if profile.login_blocked:
        return False
    return profile.has_level_access(level)


def staff_required(view_func):
    """ใช้ครอบ View ที่ให้เฉพาะแอดมินเข้าใช้งานได้ (หลังบ้าน/รายงาน)"""

    @wraps(view_func)
    @login_required
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_staff:
            raise PermissionDenied("หน้านี้สำหรับผู้ดูแลระบบ (Admin) เท่านั้น")
        return view_func(request, *args, **kwargs)

    return _wrapped_view
