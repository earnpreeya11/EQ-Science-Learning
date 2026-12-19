"""
admin.py — ระบบหลังบ้านแอดมิน (Full Control)

ครอบคลุม:
    - Course / Level / Period      : จัดการหลักสูตรและเลเวลใน Course; คาบเรียนในส่วนแยก
    - User (ขยายเพิ่ม StudentProfile): ตั้ง Username/Password + ข้อมูลนักเรียนในหน้าเดียว
    - StudentProfile                : ภาพรวมนักเรียน + Enrollment + CourseLevelAccess แบบ inline
    - Enrollment                    : สถานะ Active / Hold / Drop
    - CourseLevelAccess             : ปลดล็อก/ล็อกเลเวล (มี action ปลดล็อกทีละหลายรายการ)
    - LearningSession                : ตรวจสอบประวัติการเข้าเรียน (ระบบสร้างให้อัตโนมัติ)
"""
from datetime import datetime
from datetime import timedelta
import json
from types import MethodType

from django import forms
from django.contrib import admin
from django.contrib import messages
from django.contrib.auth.admin import GroupAdmin as DjangoGroupAdmin
from django.contrib.auth.admin import UserAdmin
from django.contrib.admin.widgets import FilteredSelectMultiple
from django.contrib.auth.models import Group, Permission, User
from django.contrib.admin.views.main import ChangeList
from django.core.paginator import Paginator
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Case, IntegerField, Q, Value, When
from django.http import HttpResponseNotAllowed, HttpResponseRedirect, JsonResponse
from django.shortcuts import get_object_or_404
from django.urls import path, reverse
from django.utils.html import format_html
from django.utils import timezone
from django.utils.dateparse import parse_date

from .throttle import login_throttle

from .models import (
    Course,
    CourseLevelAccess,
    Enrollment,
    LearningSession,
    Level,
    Period,
    StudentProfile,
    TEACHER_GROUP_NAME,
    TeacherAccount,
)
from .forms import EnabledPasswordAdminChangeForm, StudentStatusAdminAuthenticationForm

admin.site.login_form = StudentStatusAdminAuthenticationForm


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
        action, separator, _ = permission.codename.partition("_")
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


class StaffGroupAdmin(PermissionAssignmentAdminMixin, DjangoGroupAdmin):
    fieldsets = (
        ("ข้อมูลกลุ่มผู้ใช้งาน", {"fields": ("name",)}),
        ("กำหนดสิทธิ์การใช้งาน", {"fields": ("permissions",)}),
    )
    list_display = ["name", "permission_count"]
    search_fields = ["name"]

    @admin.display(description="จำนวนสิทธิ์")
    def permission_count(self, group):
        return group.permissions.count()


admin.site.unregister(Group)
admin.site.register(Group, StaffGroupAdmin)


# =========================================================================
# Course → Level; Periods are managed in their single dedicated section.
# =========================================================================


@admin.register(Level)
class LevelAdmin(admin.ModelAdmin):
    list_display = ["code", "course", "category", "name", "period_count_display"]
    list_filter = ["category", "course"]
    search_fields = ["code", "name", "course__name"]
    ordering = ["course", "code"]
    autocomplete_fields = ["course"]
    fields = ["course", "code", "category", "name"]

    @admin.display(description="จำนวนคาบ")
    def period_count_display(self, obj):
        return obj.period_count


class LevelInline(admin.TabularInline):
    model = Level
    extra = 0
    fields = ["code", "category", "name"]
    ordering = ["code"]


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    change_list_template = "admin/lms/course/change_list.html"
    list_display = [
        "course_number",
        "poster_preview",
        "name",
        "age_range",
        "schedule",
        "level_count_display",
        "is_active",
    ]
    list_filter = ["is_active"]
    search_fields = ["name", "description", "age_range"]
    prepopulated_fields = {"slug": ("name",)}
    inlines = [LevelInline]
    fieldsets = (
        (None, {"fields": ("course_number", "name", "slug", "description", "poster")}),
        ("ข้อมูลสำหรับหน้าคอร์ส", {"fields": ("age_range", "schedule")}),
        ("การแสดงผล", {"fields": ("is_active",)}),
    )

    def get_urls(self):
        custom_urls = [
            path(
                "select/",
                self.admin_site.admin_view(self.select_course_or_level),
                name="lms_course_select",
            ),
        ]
        return custom_urls + super().get_urls()

    def changelist_view(self, request, extra_context=None):
        context = {
            **(extra_context or {}),
            "picker_courses": Course.objects.order_by("course_number", "name"),
            "picker_levels": Level.objects.select_related("course").order_by(
                "course__course_number", "code"
            ),
        }
        return super().changelist_view(request, extra_context=context)

    def select_course_or_level(self, request):
        course_id = request.GET.get("course_id")
        level_id = request.GET.get("level_id")
        if not course_id:
            self.message_user(request, "กรุณาเลือกคอร์สเรียน", level=messages.ERROR)
            return HttpResponseRedirect(reverse("admin:lms_course_changelist"))

        course = get_object_or_404(Course, pk=course_id)
        if not self.has_change_permission(request, course):
            raise PermissionDenied

        if level_id:
            level = get_object_or_404(Level, pk=level_id, course=course)
            level_admin = self.admin_site._registry[Level]
            if not level_admin.has_change_permission(request, level):
                raise PermissionDenied
            return HttpResponseRedirect(reverse("admin:lms_level_change", args=[level.pk]))

        return HttpResponseRedirect(reverse("admin:lms_course_change", args=[course.pk]))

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
    """ทะเบียนคาบเรียนพร้อมตัวกรองคอร์ส คาบ และรูปแบบการเรียน"""

    change_list_template = "admin/lms/period/change_list.html"
    list_display = ["level", "number", "title", "learning_format", "has_material_display"]
    list_filter = []
    search_fields = ["title", "level__code", "level__course__name"]
    ordering = ["level__course__course_number", "level__code", "number"]
    autocomplete_fields = ["level"]
    fields = ["level", "number", "title", "description", "learning_format", "material_file"]
    actions = None

    def get_changelist(self, request, **kwargs):
        return PeriodChangeList

    def get_queryset(self, request):
        queryset = super().get_queryset(request).select_related("level", "level__course")
        filter_params = getattr(request, "_period_admin_filters", None)
        if filter_params is None:
            return queryset

        if filter_params.get("apply") != "1":
            return queryset.none()

        course_id = filter_params.get("course_id", "")
        period_number = filter_params.get("number", "")
        learning_format = filter_params.get("learning_format", "")
        valid_numbers = {str(number) for number in range(1, 13)}
        valid_formats = {choice for choice, _ in Period.LearningFormat.choices}

        if not course_id.isdecimal():
            return queryset.none()
        if period_number and period_number not in valid_numbers:
            return queryset.none()
        if learning_format and learning_format not in valid_formats:
            return queryset.none()

        queryset = queryset.filter(level__course_id=course_id)
        if period_number:
            queryset = queryset.filter(number=period_number)
        if learning_format:
            queryset = queryset.filter(learning_format=learning_format)
        return queryset

    def changelist_view(self, request, extra_context=None):
        filter_params = request.GET.copy()
        request._period_admin_filters = filter_params
        context = {
            **(extra_context or {}),
            "picker_courses": Course.objects.order_by("course_number", "name"),
            "period_numbers": range(1, 13),
            "learning_formats": [
                (Period.LearningFormat.ONSITE, Period.LearningFormat.ONSITE.label),
                (Period.LearningFormat.ONLINE, Period.LearningFormat.ONLINE.label),
                (Period.LearningFormat.VIDEO, Period.LearningFormat.VIDEO.label),
            ],
            "selected_course_id": filter_params.get("course_id", ""),
            "selected_period_number": filter_params.get("number", ""),
            "selected_learning_format": filter_params.get("learning_format", ""),
            "show_period_results": filter_params.get("apply") == "1",
        }
        return super().changelist_view(request, extra_context=context)

    @admin.display(description="มีไฟล์ประกอบ", boolean=True)
    def has_material_display(self, obj):
        return bool(obj.material_file)


class PeriodChangeList(ChangeList):
    FILTER_PARAMS = {"apply", "course_id", "number", "learning_format"}

    def get_filters_params(self, params=None):
        filter_params = super().get_filters_params(params)
        for key in self.FILTER_PARAMS:
            filter_params.pop(key, None)
        return filter_params


# =========================================================================
# User (+StudentProfile inline) — ตั้ง Username/Password ของนักเรียนตรงนี้
# =========================================================================

class TeacherUserChangeList(ChangeList):
    def get_queryset(self, request):
        return super().get_queryset(request).filter(
            Q(username__istartswith="kru") | Q(groups__name=TEACHER_GROUP_NAME)
        ).distinct()


class StudentProfileInline(admin.StackedInline):
    model = StudentProfile
    can_delete = False
    verbose_name_plural = "ข้อมูลนักเรียน"
    fk_name = "user"
    fields = [
        "student_code",
        "national_id",
        "phone",
        "parent_name",
        "parent_phone",
        "birth_date",
        "photo",
        "note",
    ]


class CustomUserAdmin(PermissionAssignmentAdminMixin, UserAdmin):
    change_password_form = EnabledPasswordAdminChangeForm
    change_list_template = "admin/auth/user/change_list.html"
    inlines = [StudentProfileInline]
    list_display = [
        "username",
        "first_name",
        "last_name",
        "email",
        "is_staff",
        "is_active",
    ]
    list_filter = ["is_staff", "is_active", "is_superuser"]

    def get_changelist(self, request, **kwargs):
        return TeacherUserChangeList

    def changelist_view(self, request, extra_context=None):
        student_page_number = request.GET.get("students_p", "1")
        query_params = request.GET.copy()
        query_params.pop("students_p", None)
        request.GET = query_params

        student_profiles = StudentProfile.objects.select_related("user").prefetch_related(
            "enrollments__course"
        )
        search_term = request.GET.get("q", "").strip()
        if search_term:
            student_profiles = student_profiles.filter(
                Q(student_code__icontains=search_term)
                | Q(user__username__icontains=search_term)
                | Q(user__first_name__icontains=search_term)
                | Q(user__last_name__icontains=search_term)
                | Q(user__email__icontains=search_term)
            )
        student_page = Paginator(student_profiles.order_by("student_code"), 25).get_page(student_page_number)
        context = {
            **(extra_context or {}),
            "student_page": student_page,
            "student_query_string": request.GET.urlencode(),
        }
        return super().changelist_view(request, extra_context=context)


admin.site.unregister(User)
admin.site.register(User, CustomUserAdmin)


@admin.register(TeacherAccount)
class TeacherAccountAdmin(admin.ModelAdmin):
    list_display = [
        "username",
        "first_name",
        "last_name",
        "email",
        "staff_access_display",
        "active_status_display",
    ]
    list_filter = ["is_staff", "is_active"]
    search_fields = ["username", "first_name", "last_name", "email"]
    ordering = ["username"]
    fields = ["username", "first_name", "last_name", "email", "is_staff", "is_active", "groups"]
    readonly_fields = ["username"]
    filter_horizontal = ["groups"]

    def get_queryset(self, request):
        return super().get_queryset(request).filter(
            Q(username__istartswith="kru") | Q(groups__name=TEACHER_GROUP_NAME)
        ).distinct()

    def formfield_for_manytomany(self, db_field, request=None, **kwargs):
        if db_field.name == "groups":
            kwargs["queryset"] = Group.objects.filter(name=TEACHER_GROUP_NAME)
            kwargs["label"] = "กลุ่มครู"
            kwargs["help_text"] = "ใช้ระบุบทบาทครู ไม่ได้เปิดสิทธิ์เข้าหลังบ้านให้อัตโนมัติ"
        return super().formfield_for_manytomany(db_field, request=request, **kwargs)

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        if db_field.name == "is_staff":
            kwargs["label"] = "เข้าใช้ระบบจัดการได้"
        elif db_field.name == "is_active":
            kwargs["label"] = "บัญชีเปิดใช้งาน"
        return super().formfield_for_dbfield(db_field, request, **kwargs)

    @admin.display(description="เข้าใช้ระบบจัดการได้", boolean=True)
    def staff_access_display(self, obj):
        return obj.is_staff

    @admin.display(description="บัญชีเปิดใช้งาน", boolean=True)
    def active_status_display(self, obj):
        return obj.is_active

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


# =========================================================================
# StudentProfile (สำหรับครูผู้สอน) — รวม Enrollment + CourseLevelAccess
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
        "can_login_display",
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
    fieldsets = (
        ("ข้อมูลบัญชีนักเรียน", {"fields": ("user", "student_code", "national_id")}),
        ("ข้อมูลติดต่อ", {"fields": ("phone", "parent_name", "parent_phone")}),
        ("ข้อมูลเพิ่มเติม", {"fields": ("birth_date", "photo", "note")}),
    )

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

    @admin.display(description="เข้าสู่ระบบได้", boolean=True)
    def can_login_display(self, obj):
        return not obj.login_blocked

    @admin.display(description="จัดการสิทธิ์เลเวล")
    def manage_access_link(self, obj):
        url = reverse("lms:student_access", kwargs={"pk": obj.pk})
        return format_html(
            '<a class="button" href="{}" target="_blank" rel="noopener">🔓 ปลดล็อกเลเวล</a>', url
        )


# หมายเหตุ: autocomplete_fields=["user"] ด้านบนใช้ได้เพราะ UserAdmin ของ Django
# มี search_fields = ("username", "first_name", "last_name", "email") อยู่แล้วโดยค่าเริ่มต้น


# =========================================================================
# CourseLevelAccess — ปลดล็อก/ล็อกเลเวล พร้อม Bulk Action
# =========================================================================

@admin.register(CourseLevelAccess)
class CourseLevelAccessAdmin(admin.ModelAdmin):
    change_list_template = "admin/lms/lms/courselevelaccess/change_list.html"
    list_display = [
        "student",
        "level",
        "start_date",
        "due_date",
        "access_status_display",
        "access_actions_display",
    ]
    list_filter = []
    search_fields = [
        "student__student_code",
        "student__user__username",
        "student__user__first_name",
        "student__user__last_name",
        "level__code",
        "level__course__name",
    ]
    autocomplete_fields = ["student", "level"]
    list_per_page = 50
    fieldsets = (
        ("นักเรียนและเลเวล", {"fields": ("student", "level", "start_date", "due_date")}),
        ("สถานะสิทธิ์การเรียน", {"fields": ("unlocked", "paused", "paused_reason", "unlocked_at", "unlocked_by")}),
    )
    readonly_fields = ["unlocked_at", "unlocked_by"]
    actions = None

    def get_urls(self):
        custom_urls = [
            path(
                "<int:object_id>/access/<str:action>/",
                self.admin_site.admin_view(self.access_action),
                name="lms_courselevelaccess_action",
            ),
            path(
                "summary/",
                self.admin_site.admin_view(self.access_summary),
                name="lms_courselevelaccess_summary",
            ),
        ]
        return custom_urls + super().get_urls()

    def get_changelist(self, request, **kwargs):
        return CourseLevelAccessChangeList

    def get_queryset(self, request):
        queryset = super().get_queryset(request).select_related(
            "student__user",
            "level__course",
        )
        course_id = request.GET.get("course_id", "")
        status = request.GET.get("status", "")
        if course_id.isdecimal():
            queryset = queryset.filter(level__course_id=course_id)
        if status in {choice for choice, _ in CourseLevelAccess.Status.choices}:
            today = timezone.localdate()
            soon = today + timedelta(days=7)
            if status == CourseLevelAccess.Status.PAUSED:
                queryset = queryset.filter(Q(paused=True) | Q(unlocked=False))
            elif status == CourseLevelAccess.Status.COMPLETED:
                queryset = queryset.filter(
                    unlocked=True,
                    paused=False,
                    due_date__lt=today,
                )
            elif status == CourseLevelAccess.Status.DUE_SOON:
                queryset = queryset.filter(
                    unlocked=True,
                    paused=False,
                    due_date__gte=today,
                    due_date__lte=soon,
                )
            else:
                queryset = queryset.filter(
                    unlocked=True,
                    paused=False,
                ).filter(Q(due_date__isnull=True) | Q(due_date__gt=soon))
        return queryset

    def changelist_view(self, request, extra_context=None):
        response = super().changelist_view(request, extra_context=extra_context)
        if hasattr(response, "context_data") and response.context_data.get("cl"):
            changelist = response.context_data["cl"]
            response.context_data["access_rows"] = [
                self._serialize_access(access) for access in changelist.result_list
            ]
            response.context_data["access_summary"] = self._get_access_summary()
            response.context_data["access_courses"] = Course.objects.order_by("course_number", "name")
            response.context_data["access_filters"] = {
                "query": request.GET.get("q", ""),
                "course_id": request.GET.get("course_id", ""),
                "status": request.GET.get("status", ""),
            }
            response.context_data["access_summary_url"] = reverse(
                "admin:lms_courselevelaccess_summary"
            )
        return response

    def _get_access_summary(self):
        today = timezone.localdate()
        soon = today + timedelta(days=7)
        queryset = CourseLevelAccess.objects.all()
        return {
            "active": queryset.filter(unlocked=True, paused=False).filter(
                Q(due_date__isnull=True) | Q(due_date__gt=soon)
            ).count(),
            "due_soon": queryset.filter(
                unlocked=True,
                paused=False,
                due_date__gte=today,
                due_date__lte=soon,
            ).count(),
            "completed_or_paused": queryset.filter(
                Q(paused=True) | Q(unlocked=False) | Q(
                    unlocked=True,
                    paused=False,
                    due_date__lt=today,
                )
            ).count(),
        }

    def _serialize_access(self, access):
        today = timezone.localdate()
        days_remaining = (access.due_date - today).days if access.due_date else None
        status = access.status
        return {
            "id": access.pk,
            "student_id": access.student_id,
            "student_name": access.student.full_name,
            "student_code": access.student.student_code,
            "initials": "".join(
                part[0] for part in access.student.full_name.split()[:2] if part
            ),
            "course_id": access.level.course_id,
            "course_name": access.level.course.name,
            "level": access.level.code,
            "start_date": access.start_date.isoformat() if access.start_date else "",
            "start_date_display": access.start_date.strftime("%d %b %Y") if access.start_date else "—",
            "due_date": access.due_date.isoformat() if access.due_date else "",
            "due_date_display": access.due_date.strftime("%d %b %Y") if access.due_date else "ไม่กำหนด",
            "days_remaining": days_remaining,
            "status": status,
            "status_label": CourseLevelAccess.Status(status).label,
            "paused_reason": access.paused_reason,
            "change_url": reverse("admin:lms_courselevelaccess_change", args=[access.pk]),
            "action_url": reverse(
                "admin:lms_courselevelaccess_action",
                args=[access.pk, "action"],
            ).replace("/action/", "/"),
        }

    def access_summary(self, request):
        if request.method != "GET":
            return HttpResponseNotAllowed(["GET"])
        if not self.has_view_or_change_permission(request):
            raise PermissionDenied
        return JsonResponse(self._get_access_summary())

    def access_action(self, request, object_id, action):
        if request.method != "PATCH":
            return HttpResponseNotAllowed(["PATCH"])
        if not self.has_change_permission(request):
            raise PermissionDenied
        try:
            payload = json.loads(request.body or b"{}")
        except json.JSONDecodeError:
            return JsonResponse({"error": "ข้อมูลที่ส่งมาไม่ถูกต้อง"}, status=400)

        with transaction.atomic():
            access = get_object_or_404(
                CourseLevelAccess.objects.select_for_update().select_related(
                    "student__user",
                    "level__course",
                ),
                pk=object_id,
            )
            if action == "extend":
                due_date = parse_date(str(payload.get("due_date", "")))
                if not due_date or due_date <= timezone.localdate():
                    return JsonResponse(
                        {"error": "วันครบกำหนดใหม่ต้องอยู่หลังวันนี้"},
                        status=400,
                    )
                if access.start_date and due_date < access.start_date:
                    return JsonResponse(
                        {"error": "วันครบกำหนดต้องไม่ก่อนวันที่เริ่มสิทธิ์"},
                        status=400,
                    )
                access.due_date = due_date
                access.paused = False
                access.paused_reason = ""
                access.unlocked = True
                access.unlocked_at = timezone.now()
                access.unlocked_by = request.user
                access.save(
                    update_fields=[
                        "due_date",
                        "paused",
                        "paused_reason",
                        "unlocked",
                        "unlocked_at",
                        "unlocked_by",
                    ]
                )
                message = "ต่อเวลาเรียนเรียบร้อยแล้ว"
            elif action == "pause":
                reason = str(payload.get("reason", "")).strip()
                if not reason:
                    return JsonResponse({"error": "กรุณาระบุเหตุผลที่พักการเรียน"}, status=400)
                access.pause(reason)
                message = "พักการเรียนเรียบร้อยแล้ว"
            elif action == "resume":
                if not access.paused and access.unlocked:
                    return JsonResponse({"error": "สิทธิ์นี้ไม่ได้พักการเรียนอยู่"}, status=400)
                access.unlock(by_user=request.user)
                message = "เปิดเรียนต่อเรียบร้อยแล้ว"
            else:
                return JsonResponse({"error": "ไม่พบรายการที่ต้องการ"}, status=404)

        return JsonResponse(
            {
                "message": message,
                "access": self._serialize_access(access),
                "summary": self._get_access_summary(),
            }
        )

    @admin.display(description="สถานะสิทธิ์การเรียน")
    def access_status_display(self, obj):
        return obj.get_status_display()

    @admin.display(description="จัดการ")
    def access_actions_display(self, obj):
        return obj.get_status_display()

    def save_model(self, request, obj, form, change):
        if not change:
            obj.unlocked = True
            obj.paused = False
            obj.unlocked_at = timezone.now()
            obj.unlocked_by = request.user
        super().save_model(request, obj, form, change)


class CourseLevelAccessChangeList(ChangeList):
    FILTER_PARAMS = {"course_id", "status"}

    def get_filters_params(self, params=None):
        filter_params = super().get_filters_params(params)
        for key in self.FILTER_PARAMS:
            filter_params.pop(key, None)
        return filter_params


# =========================================================================
# LearningSession — ระบบสร้างให้อัตโนมัติ; แอดมินดู/แก้ไข/ลบได้ แต่เพิ่มเองไม่ได้
# =========================================================================

@admin.register(LearningSession)
class LearningSessionAdmin(admin.ModelAdmin):
    change_list_template = "admin/lms/learningsession/change_list.html"
    list_display = [
        "student_code_display",
        "student_name_display",
        "course_level_display",
        "period_number_display",
        "start_time_display",
        "stop_time_display",
        "duration_display",
        "attendance_status_display",
    ]
    list_filter = []
    search_fields = [
        "student__student_code",
        "student__user__username",
        "student__user__first_name",
        "student__user__last_name",
        "period__level__code",
        "period__level__course__name",
    ]
    autocomplete_fields = ["student", "period"]
    list_per_page = 50
    actions = None

    def get_changelist(self, request, **kwargs):
        return AttendanceChangeList

    def get_urls(self):
        custom_urls = [
            path(
                "attendance-feed/",
                self.admin_site.admin_view(self.attendance_feed),
                name="lms_learningsession_feed",
            ),
        ]
        return custom_urls + super().get_urls()

    def changelist_view(self, request, extra_context=None):
        self._set_attendance_filters(request)
        response = super().changelist_view(request, extra_context=extra_context)
        if hasattr(response, "context_data") and response.context_data.get("cl"):
            changelist = response.context_data["cl"]
            response.context_data["attendance_rows"] = [
                self._serialize_attendance(session) for session in changelist.result_list
            ]
            response.context_data["attendance_total"] = changelist.result_count
            response.context_data["attendance_feed_url"] = reverse(
                "admin:lms_learningsession_feed"
            )
            response.context_data["attendance_filters"] = self._attendance_filter_context(request)
        return response

    def get_queryset(self, request):
        queryset = super().get_queryset(request).select_related(
            "student__user",
            "period__level__course",
        )
        return self._filter_attendance_queryset(queryset, request, include_search=False)

    def _set_attendance_filters(self, request):
        filters = request.GET.copy()
        if "date_from" not in filters and "date_to" not in filters:
            today = timezone.localdate().isoformat()
            filters["date_from"] = today
            filters["date_to"] = today
        request._attendance_filters = filters

    def _attendance_filter_context(self, request):
        filters = request._attendance_filters
        return {
            "query": filters.get("q", ""),
            "status": filters.get("status", "all"),
            "date_from": filters.get("date_from", ""),
            "date_to": filters.get("date_to", ""),
            "error": getattr(request, "_attendance_filter_error", ""),
        }

    def _filter_attendance_queryset(self, queryset, request, include_search):
        filters = getattr(request, "_attendance_filters", request.GET)
        status = filters.get("status", "all")
        if status == "in_progress":
            queryset = queryset.filter(
                status=LearningSession.Status.NOT_SUCCESS,
                stop_datetime__isnull=True,
            )
        elif status == "completed":
            queryset = queryset.filter(status=LearningSession.Status.SUCCESS)
        elif status == "interrupted":
            queryset = queryset.filter(
                status=LearningSession.Status.NOT_SUCCESS,
                stop_datetime__isnull=False,
            )
        elif status != "all":
            request._attendance_filter_error = "ตัวกรองสถานะไม่ถูกต้อง"
            return queryset.none()

        for field, lookup in (("date_from", "start_datetime__date__gte"), ("date_to", "start_datetime__date__lte")):
            value = filters.get(field, "")
            if not value:
                continue
            try:
                parsed_date = datetime.strptime(value, "%Y-%m-%d").date()
            except ValueError:
                request._attendance_filter_error = "กรุณาระบุวันที่ในรูปแบบที่ถูกต้อง"
                return queryset.none()
            queryset = queryset.filter(**{lookup: parsed_date})

        date_from = filters.get("date_from", "")
        date_to = filters.get("date_to", "")
        if date_from and date_to and date_from > date_to:
            request._attendance_filter_error = "วันที่เริ่มต้นต้องไม่อยู่หลังวันที่สิ้นสุด"
            return queryset.none()

        if include_search:
            query = filters.get("q", "").strip()
            for term in query.split():
                queryset = queryset.filter(
                    Q(student__student_code__icontains=term)
                    | Q(student__user__username__icontains=term)
                    | Q(student__user__first_name__icontains=term)
                    | Q(student__user__last_name__icontains=term)
                    | Q(period__level__code__icontains=term)
                    | Q(period__level__course__name__icontains=term)
                )
        return queryset

    def attendance_feed(self, request):
        if request.method != "GET":
            return HttpResponseNotAllowed(["GET"])
        if not self.has_view_or_change_permission(request):
            raise PermissionDenied
        self._set_attendance_filters(request)
        queryset = self._filter_attendance_queryset(
            LearningSession.objects.select_related("student__user", "period__level__course"),
            request,
            include_search=True,
        ).order_by("-start_datetime", "-pk")
        page = Paginator(queryset, self.list_per_page).get_page(request.GET.get("p", "1"))
        rows = [self._serialize_attendance(session) for session in page.object_list]
        return JsonResponse(
            {
                "rows": rows,
                "total": queryset.count(),
                "error": getattr(request, "_attendance_filter_error", ""),
            }
        )

    def _serialize_attendance(self, session):
        start = timezone.localtime(session.start_datetime)
        stop = timezone.localtime(session.stop_datetime) if session.stop_datetime else None
        if session.status == LearningSession.Status.SUCCESS:
            status = "completed"
            status_label = "เรียนจบแล้ว"
        elif stop is None:
            status = "in_progress"
            status_label = "กำลังเรียน"
        else:
            status = "interrupted"
            status_label = "หยุดก่อนจบ"

        elapsed_until = stop or timezone.localtime(timezone.now())
        elapsed_minutes = max(0, int((elapsed_until - start).total_seconds() // 60))
        hours, minutes = divmod(elapsed_minutes, 60)
        duration = f"{hours} ชม. {minutes:02d} น." if hours else f"{minutes} น."
        return {
            "id": session.pk,
            "student_code": session.student.student_code,
            "student_name": session.student.full_name,
            "course_name": session.period.level.course.name,
            "level_name": session.period.level.code,
            "period_number": session.period.number,
            "start_time": start.strftime("%H:%M"),
            "stop_time": stop.strftime("%H:%M") if stop else "",
            "start_iso": start.isoformat(),
            "duration": duration,
            "status": status,
            "status_label": status_label,
        }

    @admin.display(description="เลขประจำตัว")
    def student_code_display(self, obj):
        return obj.student.student_code

    @admin.display(description="ชื่อนักเรียน")
    def student_name_display(self, obj):
        return obj.student.full_name

    @admin.display(description="คอร์สเรียน / เลเวล")
    def course_level_display(self, obj):
        return format_html(
            "{}<br><span>{}</span>",
            obj.period.level.course.name,
            obj.period.level.code,
        )

    @admin.display(description="คาบที่")
    def period_number_display(self, obj):
        return f"คาบ {obj.period.number}"

    @admin.display(description="เวลาเริ่ม")
    def start_time_display(self, obj):
        return timezone.localtime(obj.start_datetime).strftime("%H:%M")

    @admin.display(description="เวลาเสร็จสิ้น")
    def stop_time_display(self, obj):
        if obj.stop_datetime is None:
            return "—"
        return timezone.localtime(obj.stop_datetime).strftime("%H:%M")

    @admin.display(description="ระยะเวลา")
    def duration_display(self, obj):
        return self._serialize_attendance(obj)["duration"]

    @admin.display(description="สถานะ")
    def attendance_status_display(self, obj):
        status = self._serialize_attendance(obj)
        return format_html(
            '<span class="attendance-badge attendance-badge--{}">{}</span>',
            status["status"],
            status["status_label"],
        )

    def has_add_permission(self, request):
        # ระบบบันทึกเซสชันจากการเข้าเรียนบนเว็บไซต์ จึงไม่ควรสร้างรายการด้วยมือ
        return False


class AttendanceChangeList(ChangeList):
    FILTER_PARAMS = {"status", "date_from", "date_to"}

    def get_filters_params(self, params=None):
        filter_params = super().get_filters_params(params)
        for key in self.FILTER_PARAMS:
            filter_params.pop(key, None)
        return filter_params


def _course_catalog_app_list(self, request, app_label=None):
    app_list = admin.AdminSite.get_app_list(self, request, app_label)
    for app in app_list:
        if app["app_label"] == "lms":
            app["models"] = [
                model for model in app["models"] if model["object_name"] != "Level"
            ]
    return [app for app in app_list if app["models"]]


admin.site.get_app_list = MethodType(_course_catalog_app_list, admin.site)


# จำกัดจำนวนครั้งที่ล็อกอินผิดของหน้า /admin/login/ ด้วย (เป็นเป้าหมายยอดนิยมของการเดารหัสผ่าน)
admin.site.login = login_throttle(admin.site.login)
