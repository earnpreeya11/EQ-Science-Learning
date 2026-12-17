"""
forms.py — ฟอร์มสำหรับหน้าล็อกอิน และฟิลเตอร์รายงาน
"""
from django import forms
from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.auth.forms import AdminPasswordChangeForm, AuthenticationForm
from django.core.exceptions import ValidationError

from .models import Course, Enrollment, LearningSession, Level, Period


def _reject_blocked_student(user):
    profile = getattr(user, "student_profile", None)
    if profile and profile.login_blocked:
        raise ValidationError(
            "บัญชีนักเรียนนี้ถูกระงับ เนื่องจากมีสถานะ Drop หรือ Success กรุณาติดต่อผู้ดูแลระบบ",
            code="student_status_blocked",
        )


class StyledAuthenticationForm(AuthenticationForm):
    """ฟอร์มล็อกอิน ใส่ CSS class + ข้อความภาษาไทยให้เข้ากับธีมของระบบ"""

    username = forms.CharField(
        label="ชื่อผู้ใช้ (Username)",
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "กรอกชื่อผู้ใช้",
                "autofocus": True,
                # ปิดการเติมตัวพิมพ์ใหญ่อัตโนมัติ — username แยกตัวพิมพ์เล็ก/ใหญ่ ถ้าตัวแรกกลายเป็น S ล็อกอินจะไม่ผ่าน
                "autocapitalize": "off",
                "autocorrect": "off",
                "autocomplete": "username",
                "spellcheck": "false",
            }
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

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        _reject_blocked_student(user)


class StudentStatusAdminAuthenticationForm(AdminAuthenticationForm):
    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        _reject_blocked_student(user)


class EnabledPasswordAdminChangeForm(AdminPasswordChangeForm):
    def __init__(self, user, *args, **kwargs):
        super().__init__(user, *args, **kwargs)
        self.fields["password1"].label = "รหัสผ่านใหม่"
        self.fields["password2"].label = "ยืนยันรหัสผ่านใหม่"
        self.fields["password1"].help_text = "ตั้งรหัสผ่านอย่างน้อย 6 ตัวอักษร และไม่เป็นตัวเลขล้วน"
        self.fields["password2"].help_text = "กรอกรหัสผ่านใหม่อีกครั้งเพื่อยืนยัน"

        usable_password = self.fields.get("usable_password")
        if usable_password:
            usable_password.label = "การเข้าสู่ระบบด้วยรหัสผ่าน"
            usable_password.help_text = "บัญชีนี้เปิดใช้งานการเข้าสู่ระบบด้วยรหัสผ่าน"
            usable_password.choices = [("true", "Enabled")]
            usable_password.required = True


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
        label="สถานะการเรียน",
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


class PeriodContentForm(forms.ModelForm):
    """ฟอร์มจัดการรายละเอียดและไฟล์ของแต่ละคาบเรียน"""

    class Meta:
        model = Period
        fields = ["title", "description", "learning_format", "material_file"]
        labels = {
            "title": "หัวข้อคาบเรียน",
            "description": "รายละเอียดคาบเรียน",
            "learning_format": "รูปแบบการเรียน",
            "material_file": "ไฟล์ประกอบการสอน",
        }
        widgets = {
            "title": forms.TextInput(attrs={"class": "form-control", "placeholder": "หัวข้อคาบเรียน (ไม่บังคับ)"}),
            "description": forms.Textarea(
                attrs={"class": "form-control", "rows": 2, "placeholder": "รายละเอียดหรือคำแนะนำของคาบนี้"}
            ),
            "learning_format": forms.Select(attrs={"class": "form-select"}),
            "material_file": forms.FileInput(attrs={"class": "form-control"}),
        }
