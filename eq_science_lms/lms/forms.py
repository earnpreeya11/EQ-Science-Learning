"""
forms.py — ฟอร์มสำหรับหน้าล็อกอิน และฟิลเตอร์รายงาน
"""
from django import forms
from django.contrib.auth.forms import AuthenticationForm

from .models import Course, Enrollment, LearningSession, Level


class StyledAuthenticationForm(AuthenticationForm):
    """ฟอร์มล็อกอิน ใส่ CSS class + ข้อความภาษาไทยให้เข้ากับธีมของระบบ"""

    username = forms.CharField(
        label="ชื่อผู้ใช้ (Username)",
        widget=forms.TextInput(
            attrs={"class": "form-control", "placeholder": "กรอกชื่อผู้ใช้", "autofocus": True}
        ),
    )
    password = forms.CharField(
        label="รหัสผ่าน (Password)",
        strip=False,
        widget=forms.PasswordInput(attrs={"class": "form-control", "placeholder": "กรอกรหัสผ่าน"}),
    )

    error_messages = {
        "invalid_login": "ชื่อผู้ใช้หรือรหัสผ่านไม่ถูกต้อง กรุณาลองใหม่อีกครั้ง",
        "inactive": "บัญชีนี้ถูกระงับการใช้งานชั่วคราว กรุณาติดต่อผู้ดูแลระบบ",
    }


class ReportFilterForm(forms.Form):
    """ฟอร์มฟิลเตอร์สำหรับ Report 3.2 (แยกตามคลาสและนักเรียน)"""

    course = forms.ModelChoiceField(
        label="หลักสูตร",
        queryset=Course.objects.all(),
        required=False,
        empty_label="ทั้งหมด",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    level_category = forms.ChoiceField(
        label="ระดับ",
        required=False,
        choices=[("", "ทั้งหมด")] + list(Level.Category.choices),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    student_status = forms.ChoiceField(
        label="สถานะนักเรียน",
        required=False,
        choices=[("", "ทั้งหมด")] + list(Enrollment.Status.choices),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    progress_status = forms.ChoiceField(
        label="สถานะความคืบหน้า (VDO)",
        required=False,
        choices=[("", "ทั้งหมด")] + list(LearningSession.Status.choices),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    date_from = forms.DateField(
        label="ตั้งแต่วันที่",
        required=False,
        widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}),
    )
    date_to = forms.DateField(
        label="ถึงวันที่",
        required=False,
        widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}),
    )
