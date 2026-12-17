"""
lms_extras.py — Custom template filters ที่ใช้ร่วมกันในหลาย Template

โหลดด้วย: {% load lms_extras %}
"""
from django import template

register = template.Library()


# -------------------------------------------------------------------------
# dict_get: ให้ Template ดึงค่าจาก dict ด้วย key ที่เป็นตัวแปร (Django template
# ปกติรองรับแค่ dict.key แบบ literal เท่านั้น)
# ใช้เช่น: {{ session_status_map|dict_get:period.id }}
# -------------------------------------------------------------------------
@register.filter
def dict_get(mapping, key):
    if not mapping:
        return None
    try:
        return mapping.get(key)
    except AttributeError:
        return None


# -------------------------------------------------------------------------
# วันที่แบบไทย (พ.ศ.)
# -------------------------------------------------------------------------
THAI_MONTHS = [
    "", "มกราคม", "กุมภาพันธ์", "มีนาคม", "เมษายน", "พฤษภาคม", "มิถุนายน",
    "กรกฎาคม", "สิงหาคม", "กันยายน", "ตุลาคม", "พฤศจิกายน", "ธันวาคม",
]


@register.filter
def thai_date(value):
    """21 สิงหาคม 2569"""
    if not value:
        return "—"
    try:
        return f"{value.day} {THAI_MONTHS[value.month]} {value.year + 543}"
    except (AttributeError, IndexError, TypeError):
        return str(value)


@register.filter
def thai_datetime(value):
    """21 สิงหาคม 2569 14:32 น."""
    if not value:
        return "—"
    date_part = thai_date(value)
    try:
        return f"{date_part} {value.strftime('%H:%M')} น."
    except AttributeError:
        return date_part


# -------------------------------------------------------------------------
# Badge CSS class mapping (ใช้กับ static/lms/css/style.css)
# -------------------------------------------------------------------------
_STATUS_BADGE_MAP = {
    "active": "badge-active",
    "hold": "badge-hold",
    "drop": "badge-drop",
    "success": "badge-success",
    "not_success": "badge-default",
}

_LEVEL_BADGE_MAP = {
    "basic": "badge-basic",
    "intermediate": "badge-intermediate",
    "advanced": "badge-advanced",
    "double_advanced": "badge-advanced",
}


@register.filter
def status_badge(value):
    return _STATUS_BADGE_MAP.get(value, "badge-default")


@register.filter
def level_badge(value):
    return _LEVEL_BADGE_MAP.get(value, "badge-default")


# -------------------------------------------------------------------------
# เปอร์เซ็นต์ความคืบหน้า (ใช้กับหลอดโปรเกรส)
# -------------------------------------------------------------------------
@register.filter
def percentage(value, total):
    try:
        value = float(value)
        total = float(total)
        if total <= 0:
            return 0
        return round((value / total) * 100)
    except (TypeError, ValueError, ZeroDivisionError):
        return 0


@register.filter
def get_item(sequence, index):
    """ดึงสมาชิกจาก list/tuple ด้วย index ที่เป็นตัวแปร"""
    try:
        return sequence[index]
    except (IndexError, TypeError, KeyError):
        return None
