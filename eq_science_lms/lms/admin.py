"""
admin.py — ระบบหลังบ้านแอดมิน (Full Control)

ครอบคลุม:
    - Course / Level / Period      : จัดการหลักสูตร-เลเวล-คาบเรียน (inline ซ้อนกัน)
    - User (ขยายเพิ่ม StudentProfile): ตั้ง Username/Password + ข้อมูลนักเรียนในหน้าเดียว
    - StudentProfile                : ภาพรวมนักเรียน + Enrollment + CourseLevelAccess แบบ inline
    - Enrollment                    : สถานะ Active / Hold / Drop
    - CourseLevelAccess             : ปลดล็อก/ล็อกเลเวล (มี action ปลดล็อกทีละหลายรายการ)
    - LearningSession                : ตรวจสอบประวัติการเข้าเรียน/สถานะวิดีโอ (ระบบสร้างให้อัตโนมัติ)
"""
from django.contrib import admin
from django import forms
from django.contrib.auth.admin import GroupAdmin
from django.contrib.auth.admin import UserAdmin
from django.contrib.admin.widgets import FilteredSelectMultiple
from django.contrib.auth.models import Group, Permission, User
from django.db.models import Case, IntegerField, Value, When
from django.urls import reverse
from django.utils.html import format_html

from .models import (
    Course,
    CourseLevelAccess,
    Enrollment,
    LearningSession,
    Level,
    Period,
    StudentProfile,
)


class PermissionChoiceField(forms.ModelMultipleChoiceField):
    ACTION_LABELS = {
        "add": "เพิ่ม",
        "change": "แก้ไข",
        "delete": "ลบ",
        "view": "ดู",
    }
    MODEL_LABELS = {
        ("admin", "logentry"): ("1. ระบบและการจัดการสิทธิ์", "บันทึกการทำงาน"),
        ("auth", "group"): ("1. ระบบและการจัดการสิทธิ์", "กลุ่มผู้ใช้"),
        ("auth", "permission"): ("1. ระบบและการจัดการสิทธิ์", "สิทธิ์"),
        ("auth", "user"): ("1. ระบบและการจัดการสิทธิ์", "ผู้ใช้"),
        ("contenttypes", "contenttype"): ("1. ระบบและการจัดการสิทธิ์", "ประเภทเนื้อหา"),
        ("lms", "course"): ("2. ระบบคอร์สเรียนและนักเรียน", "คอร์สเรียน"),
        ("lms", "courselevelaccess"): ("2. ระบบคอร์สเรียนและนักเรียน", "สิทธิ์การเข้าถึงเลเวล"),
        ("lms", "enrollment"): ("2. ระบบคอร์สเรียนและนักเรียน", "สถานะนักเรียน"),
        ("lms", "learningsession"): ("2. ระบบคอร์สเรียนและนักเรียน", "บันทึกการเข้าเรียน"),
        ("lms", "level"): ("2. ระบบคอร์สเรียนและนักเรียน", "เลเวล"),
        ("lms", "period"): ("2. ระบบคอร์สเรียนและนักเรียน", "คาบเรียน"),
        ("lms", "studentprofile"): ("2. ระบบคอร์สเรียนและนักเรียน", "ข้อมูลนักเรียน"),
        ("lms", "teacheraccount"): (
            "2. ระบบคอร์สเรียนและนักเรียน",
            "บัญชีครู (สำหรับครูผู้สอนเท่านั้น)",
        ),
        ("sessions", "session"): ("2. ระบบคอร์สเรียนและนักเรียน", "รอบการใช้งาน"),
    }
    MODEL_ORDER = tuple(MODEL_LABELS)

    def label_from_instance(self, permission):
        content_type = permission.content_type
        group_label, model_label = self.MODEL_LABELS.get(
            (content_type.app_label, content_type.model),
            ("2. ระบบคอร์สเรียนและนักเรียน", "ข้อมูลอื่น"),
        )
        action = permission.codename.partition("_")[0]
        action_label = self.ACTION_LABELS.get(action, "จัดการ")
        return f"{group_label} | {model_label} | {action_label}"


class ThaiPermissionSelectMultiple(FilteredSelectMultiple):
    class Media:
        js = [
            *FilteredSelectMultiple.Media.js,
            "lms/js/admin_permission_labels.js",
        ]


class PermissionAssignmentAdminMixin:
    def formfield_for_manytomany(self, db_field, request=None, **kwargs):
        if db_field.name in ("permissions", "user_permissions"):
            model_order = Case(
                *[
                    When(
                        content_type__app_label=app_label,
                        content_type__model=model,
                        then=Value(index),
                    )
                    for index, (app_label, model) in enumerate(PermissionChoiceField.MODEL_ORDER)
                ],
                default=Value(len(PermissionChoiceField.MODEL_ORDER)),
                output_field=IntegerField(),
            )
            action_order = Case(
                When(codename__startswith="add_", then=Value(0)),
                When(codename__startswith="change_", then=Value(1)),
                When(codename__startswith="delete_", then=Value(2)),
                When(codename__startswith="view_", then=Value(3)),
                default=Value(4),
                output_field=IntegerField(),
            )
            kwargs["queryset"] = (
                Permission.objects.select_related("content_type")
                .exclude(
                    content_type__app_label="auth",
                    content_type__model="permission",
                    codename="change_permission",
                )
                .annotate(_permission_model_order=model_order, _permission_action_order=action_order)
                .order_by("_permission_model_order", "_permission_action_order", "codename")
            )
            kwargs["form_class"] = PermissionChoiceField
            kwargs["widget"] = ThaiPermissionSelectMultiple("สิทธิ์", is_stacked=False)
            if db_field.name == "permissions":
                kwargs["label"] = "สิทธิ์ของกลุ่มผู้ใช้"
                kwargs["help_text"] = "เลือกสิทธิ์ที่สมาชิกกลุ่มนี้ต้องใช้"
            else:
                kwargs["label"] = "สิทธิ์ของผู้ใช้"
                kwargs["help_text"] = "เลือกสิทธิ์ที่ผู้ใช้นี้ได้รับ"
        elif db_field.name == "groups":
            kwargs["widget"] = ThaiPermissionSelectMultiple("กลุ่มผู้ใช้", is_stacked=False)
            kwargs["label"] = "กลุ่มผู้ใช้"
        return super().formfield_for_manytomany(db_field, request=request, **kwargs)


class StaffGroupAdmin(PermissionAssignmentAdminMixin, GroupAdmin):
    fieldsets = (
        ("ข้อมูลกลุ่มผู้ใช้งาน", {"fields": ("name",)}),
        ("กำหนดสิทธิ์การใช้งาน", {"fields": ("permissions",)}),
    )


admin.site.unregister(Group)
admin.site.register(Group, StaffGroupAdmin)


# =========================================================================
# Course → Level → Period
# =========================================================================

class PeriodInline(admin.TabularInline):
    model = Period
    extra = 1
    fields = ["number", "title", "video_url", "material_file"]
    ordering = ["number"]


@admin.register(Level)
class LevelAdmin(admin.ModelAdmin):
    list_display = ["code", "course", "category", "name", "order", "period_count_display"]
    list_filter = ["category", "course"]
    search_fields = ["code", "name", "course__name"]
    ordering = ["course", "order", "code"]
    autocomplete_fields = ["course"]
    inlines = [PeriodInline]

    @admin.display(description="จำนวนคาบ")
    def period_count_display(self, obj):
        return obj.period_count


class LevelInline(admin.TabularInline):
    model = Level
    extra = 0
    fields = ["code", "category", "name", "order"]
    ordering = ["order", "code"]
    show_change_link = True


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ["poster_preview", "name", "age_range", "schedule", "level_count_display", "is_active", "order"]
    list_filter = ["is_active"]
    search_fields = ["name", "description", "age_range"]
    prepopulated_fields = {"slug": ("name",)}
    inlines = [LevelInline]
    fieldsets = (
        (None, {"fields": ("name", "slug", "description", "poster")}),
        ("ข้อมูลสำหรับหน้าคอร์ส", {"fields": ("age_range", "schedule")}),
        ("การแสดงผล", {"fields": ("is_active", "order")}),
    )

    @admin.display(description="โปสเตอร์")
    def poster_preview(self, obj):
        if obj.poster:
            return format_html(
                '<img src="{}" style="height:64px;width:48px;object-fit:cover;'
                'border-radius:6px;box-shadow:0 1px 4px rgba(0,0,0,.25);" />',
                obj.poster.url,
            )
        return "—"

    @admin.display(description="จำนวนเลเวล")
    def level_count_display(self, obj):
        return obj.levels.count()


@admin.register(Period)
class PeriodAdmin(admin.ModelAdmin):
    """ทะเบียนแยกต่างหากของ Period ใช้ค้นหา/แก้ไขแบบเต็มฟอร์ม (นอกเหนือจาก inline ใน Level)"""

    list_display = ["level", "number", "title", "has_video_display", "has_material_display"]
    list_filter = ["level__course", "level__category"]
    search_fields = ["title", "level__code", "level__course__name"]
    ordering = ["level__course", "level__order", "number"]
    autocomplete_fields = ["level"]
    fields = ["level", "number", "title", "description", "video_url", "material_file"]

    @admin.display(description="มีวิดีโอ", boolean=True)
    def has_video_display(self, obj):
        return bool(obj.video_url)

    @admin.display(description="มีไฟล์ประกอบ", boolean=True)
    def has_material_display(self, obj):
        return bool(obj.material_file)


# =========================================================================
# User (+StudentProfile inline) — ตั้ง Username/Password ของนักเรียนตรงนี้
# =========================================================================

class StudentProfileInline(admin.StackedInline):
    model = StudentProfile
    can_delete = False
    verbose_name_plural = "ข้อมูลนักเรียน (Student Profile)"
    fk_name = "user"
    fields = ["student_code", "phone", "parent_name", "parent_phone", "birth_date", "photo", "note"]


class CustomUserAdmin(PermissionAssignmentAdminMixin, UserAdmin):
    inlines = [StudentProfileInline]
    list_display = [
        "username",
        "student_code_display",
        "first_name",
        "last_name",
        "email",
        "is_staff",
        "is_active",
    ]
    list_select_related = ["student_profile"]
    list_filter = ["is_staff", "is_active", "is_superuser"]

    @admin.display(description="รหัสนักเรียน")
    def student_code_display(self, instance):
        try:
            return instance.student_profile.student_code
        except StudentProfile.DoesNotExist:
            return "—"


admin.site.unregister(User)
admin.site.register(User, CustomUserAdmin)


# =========================================================================
# StudentProfile (มุมมองจากฝั่งนักเรียน) — รวม Enrollment + CourseLevelAccess
# =========================================================================

class EnrollmentInline(admin.TabularInline):
    model = Enrollment
    extra = 0
    fields = ["course", "status", "start_date", "end_date", "hold_start_date", "hold_end_date", "drop_date", "note"]
    autocomplete_fields = ["course"]


class CourseLevelAccessInline(admin.TabularInline):
    model = CourseLevelAccess
    extra = 0
    fields = ["level", "unlocked", "unlocked_at", "unlocked_by"]
    readonly_fields = ["unlocked_at", "unlocked_by"]
    autocomplete_fields = ["level"]


@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    list_display = [
        "student_code",
        "full_name_display",
        "phone",
        "parent_name",
        "active_courses_display",
        "manage_access_link",
    ]
    search_fields = [
        "student_code",
        "user__username",
        "user__first_name",
        "user__last_name",
        "phone",
        "parent_name",
    ]
    inlines = [EnrollmentInline, CourseLevelAccessInline]
    autocomplete_fields = ["user"]

    @admin.display(description="ชื่อ-นามสกุล")
    def full_name_display(self, obj):
        return obj.full_name

    @admin.display(description="คอร์สที่กำลังเรียน (Active)")
    def active_courses_display(self, obj):
        names = [
            e.course.name
            for e in obj.enrollments.filter(status=Enrollment.Status.ACTIVE).select_related("course")
        ]
        return ", ".join(names) if names else "—"

    @admin.display(description="จัดการสิทธิ์เลเวล")
    def manage_access_link(self, obj):
        url = reverse("lms:student_access", kwargs={"pk": obj.pk})
        return format_html(
            '<a class="button" href="{}" target="_blank" rel="noopener">🔓 ปลดล็อกเลเวล</a>', url
        )


# หมายเหตุ: autocomplete_fields=["user"] ด้านบนใช้ได้เพราะ UserAdmin ของ Django
# มี search_fields = ("username", "first_name", "last_name", "email") อยู่แล้วโดยค่าเริ่มต้น


# =========================================================================
# Enrollment (มุมมองรายการรวมทุกคน — ใช้แก้ไข/ค้นหาสถานะแบบรวดเร็ว)
# =========================================================================

@admin.register(Enrollment)
class EnrollmentAdmin(admin.ModelAdmin):
    list_display = [
        "student",
        "course",
        "status",
        "start_date",
        "end_date",
        "hold_start_date",
        "hold_end_date",
        "drop_date",
    ]
    list_filter = ["status", "course"]
    search_fields = [
        "student__student_code",
        "student__user__username",
        "student__user__first_name",
        "student__user__last_name",
        "course__name",
    ]
    autocomplete_fields = ["student", "course"]
    date_hierarchy = "created_at"
    list_per_page = 50


# =========================================================================
# CourseLevelAccess — ปลดล็อก/ล็อกเลเวล พร้อม Bulk Action
# =========================================================================

@admin.register(CourseLevelAccess)
class CourseLevelAccessAdmin(admin.ModelAdmin):
    list_display = ["student", "level", "unlocked", "unlocked_at", "unlocked_by"]
    list_filter = ["unlocked", "level__course", "level__category"]
    search_fields = ["student__student_code", "student__user__username", "level__code"]
    autocomplete_fields = ["student", "level"]
    actions = ["unlock_selected", "lock_selected"]
    list_per_page = 50

    @admin.action(description="✅ ปลดล็อกเลเวลที่เลือก")
    def unlock_selected(self, request, queryset):
        count = 0
        for access in queryset:
            access.unlock(by_user=request.user)
            count += 1
        self.message_user(request, f"ปลดล็อกแล้ว {count} รายการ")

    @admin.action(description="🔒 ล็อกเลเวลที่เลือก (ยกเลิกสิทธิ์)")
    def lock_selected(self, request, queryset):
        count = 0
        for access in queryset:
            access.lock()
            count += 1
        self.message_user(request, f"ล็อกแล้ว {count} รายการ")


# =========================================================================
# LearningSession — ระบบสร้างให้อัตโนมัติ; แอดมินดู/แก้ไข/ลบได้ แต่เพิ่มเองไม่ได้
# =========================================================================

@admin.register(LearningSession)
class LearningSessionAdmin(admin.ModelAdmin):
    list_display = [
        "student",
        "period",
        "status",
        "start_datetime",
        "stop_datetime",
        "hold_datetime",
        "is_interrupted_display",
    ]
    list_filter = ["status", "period__level__course", "period__level__category"]
    search_fields = ["student__student_code", "student__user__username", "period__level__code"]
    date_hierarchy = "start_datetime"
    autocomplete_fields = ["student", "period"]
    list_per_page = 50

    @admin.display(description="ถูกขัดจังหวะ", boolean=True)
    def is_interrupted_display(self, obj):
        return obj.is_interrupted

    def has_add_permission(self, request):
        # เซสชันถูกสร้างโดยระบบติดตามวิดีโออัตโนมัติเท่านั้น ไม่ควรเพิ่มเองด้วยมือ
        return False
