"""
throttle.py — จำกัดจำนวนครั้งที่ล็อกอินผิด (กันการเดารหัสผ่าน) โดยไม่ต้องติดตั้งไลบรารีเพิ่ม

กติกา (ปรับตัวเลขได้ด้านล่าง):
    - ล็อกอินผิดเกิน 5 ครั้ง ภายใน 15 นาที กับ username เดียวกัน → ปิดการล็อกอิน username นั้น 15 นาที
      (ต่อให้พิมพ์รหัสผ่านถูกก็ยังเข้าไม่ได้จนกว่าจะครบเวลา)
    - ล็อกอินผิดเกิน 30 ครั้ง ภายใน 15 นาที จากที่อยู่ IP เดียวกัน (เดาหลาย username) → ปิดชั่วคราวเช่นกัน
    - ล็อกอินสำเร็จ → ล้างตัวนับของ username นั้น
ใช้กับหน้าล็อกอินของระบบ (/accounts/login/) และหน้าล็อกอินของ Django Admin (/admin/login/)

หมายเหตุ: ตัวนับเก็บในแคชของ Django (ค่าเริ่มต้นคือหน่วยความจำของเซิร์ฟเวอร์) ถ้าเซิร์ฟเวอร์รีสตาร์ต ตัวนับจะถูกล้าง
"""
import hashlib
from functools import wraps

from django.contrib import messages
from django.core.cache import cache
from django.shortcuts import redirect

MAX_FAILS_PER_USER = 5
MAX_FAILS_PER_IP = 30
LOCK_SECONDS = 15 * 60
BLOCKED_MESSAGE = "ลองเข้าสู่ระบบผิดหลายครั้งเกินไป กรุณารอ 15 นาทีแล้วลองใหม่ หรือติดต่อผู้ดูแลระบบ"


def _client_ip(request):
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "")


def _key(kind, value):
    return "loginfail:%s:%s" % (kind, hashlib.sha256(value.encode("utf-8")).hexdigest()[:32])


def _bump(key):
    try:
        cache.incr(key)
    except ValueError:  # ยังไม่มีตัวนับ → เริ่มนับใหม่ พร้อมตั้งเวลาหมดอายุ
        cache.add(key, 1, LOCK_SECONDS)


def login_throttle(view_func):
    """ครอบ view ล็อกอินใดๆ ที่รับ POST (username/password) และตอบ 302 เมื่อสำเร็จ"""

    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if request.method != "POST":
            return view_func(request, *args, **kwargs)

        username = (request.POST.get("username") or "").strip().lower()
        user_key = _key("user", username)
        ip_key = _key("ip", _client_ip(request))

        if cache.get(user_key, 0) >= MAX_FAILS_PER_USER or cache.get(ip_key, 0) >= MAX_FAILS_PER_IP:
            # ไม่ตรวจรหัสผ่านเลย — กลับไปหน้าล็อกอินพร้อมข้อความแจ้ง
            messages.error(request, BLOCKED_MESSAGE)
            return redirect(request.get_full_path())

        response = view_func(request, *args, **kwargs)
        if response.status_code in (301, 302):  # ล็อกอินสำเร็จ (ระบบเด้งไปหน้าถัดไป)
            cache.delete(user_key)
        else:  # ล็อกอินไม่สำเร็จ (แสดงฟอร์มซ้ำ)
            _bump(user_key)
            _bump(ip_key)
        return response

    return wrapper
