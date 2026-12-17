"""
views.py — Views ทั้งหมดของระบบ EQ.Science Center LMS

แบ่งเป็น 4 กลุ่ม:
    1) Public          — Dashboard, รายละเอียดคอร์ส
    2) Auth            — ล็อกอิน / redirect หลังล็อกอิน
    3) Student         — หน้าของนักเรียน (เลเวล / คาบเรียน / วิดีโอ) + API ติดตามเวลาเรียน
    4) Staff / Reports — หลังบ้านแอดมิน, ปลดล็อกเลเวล, รายงาน 3.1 และ 3.2 (+ Print PDF)
"""
import io
import mimetypes
import os
from pathlib import Path

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, redirect_to_login
from django.core.paginator import Paginator
from django.core.files.storage import default_storage
from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db.models import F, Q
from django.forms import modelformset_factory
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse_lazy
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import PeriodContentForm, ReportFilterForm, StyledAuthenticationForm
from .models import (
    Course,
    CourseLevelAccess,
    Enrollment,
    LearningSession,
    Level,
    Period,
    StudentProfile,
)
from .permissions import get_student_profile, has_level_access, staff_required

try:
    from xhtml2pdf import pisa

    PISA_AVAILABLE = True
except ImportError:  # pragma: no cover - ต้อง pip install xhtml2pdf ก่อนใช้ฟีเจอร์ Print PDF
    PISA_AVAILABLE = False


def _patch_xhtml2pdf_local_files():
    """
    แก้ปัญหา PDF ภาษาไทยบน Windows ที่ต้นตอจริง (ยืนยันจากซอร์สโค้ด xhtml2pdf 0.2.17):

    ทุกครั้งที่ xhtml2pdf โหลดไฟล์ฟอนต์ผ่าน @font-face มันจะ "คัดลอกไฟล์ลง temp" เสมอ
    (tempfile.NamedTemporaryFile แบบ delete=True) แล้วเก็บ handle ไว้เปิดค้าง จากนั้นสั่งให้
    reportlab เปิดไฟล์ temp นั้นซ้ำด้วยชื่อไฟล์ — บน Windows ทำไม่ได้ จึงเกิด PermissionError
    (บน Mac/Linux เปิดซ้ำได้ปกติเลยไม่มีใครเจอ)

    วิธีแก้: ถ้าทรัพยากรเป็นไฟล์ในเครื่อง (เช่น static/fonts/Sarabun-*.ttf) ให้คืน path จริงของ
    ไฟล์นั้นตรงๆ ไม่ต้องคัดลอกลง temp เลย — ไม่มีไฟล์ถูกล็อก และไม่มีไฟล์ temp ค้างด้วย
    กรณีอื่นยังใช้พฤติกรรมเดิมของ xhtml2pdf ทุกอย่าง
    """
    if not PISA_AVAILABLE:
        return
    try:
        from xhtml2pdf import files as x2p_files
    except ImportError:
        return

    if getattr(x2p_files, "_eq_science_local_files_patched", False):
        return

    original_get_named_file = x2p_files.pisaFileObject.getNamedFile

    def _get_named_file_local_first(self):
        instance = getattr(self, "instance", None)
        if isinstance(instance, x2p_files.LocalFileURI):
            try:
                data = instance.get_data()  # อ่านไฟล์จริง และตั้ง instance.uri เป็น path จริงเมื่อเจอไฟล์
                resolved = instance.get_uri()
                if data and resolved is not None and os.path.isfile(str(resolved)):
                    return str(resolved)
            except Exception:
                pass  # มีปัญหาอะไรก็ถอยกลับไปใช้วิธีเดิมของ xhtml2pdf
        return original_get_named_file(self)

    x2p_files.pisaFileObject.getNamedFile = _get_named_file_local_first
    x2p_files._eq_science_local_files_patched = True


_patch_xhtml2pdf_local_files()


# =========================================================================
# 1) PUBLIC VIEWS
# =========================================================================

def dashboard(request):
    """หน้าแรก: แสดงรายชื่อ+โปสเตอร์คอร์สแบบการ์ด (Public)"""
    courses = Course.objects.all().order_by("course_number", "name")
    if not request.user.is_staff:
        courses = courses.filter(is_active=True)
    return render(request, "lms/dashboard.html", {"courses": courses})


def course_detail(request, slug):
    """รายละเอียดคอร์ส + รายชื่อเลเวล (Public — เนื้อหาคาบเรียนจริงต้องล็อกอินและถูกปลดล็อกก่อน)"""
    qs = Course.objects.all()
    if not request.user.is_staff:
        qs = qs.filter(is_active=True)
    course = get_object_or_404(qs, slug=slug)
    levels = course.levels.all().order_by("code")

    unlocked_level_ids = set()
    profile = get_student_profile(request.user)
    if profile:
        unlocked_level_ids = set(
            profile.level_access.filter(level__course=course, unlocked=True).values_list("level_id", flat=True)
        )

    return render(
        request,
        "lms/course_detail.html",
        {
            "course": course,
            "levels": levels,
            "unlocked_level_ids": unlocked_level_ids,
            "is_staff_viewer": request.user.is_staff,
        },
    )


def serve_media(request, path):
    """Serve media from configured storage only after checking access permissions."""
    normalized_path = path.replace("\\", "/")
    if any(part in ("", ".", "..") for part in normalized_path.split("/")):
        raise Http404

    if not default_storage.exists(path):
        raise Http404

    period = Period.objects.filter(material_file=path).select_related("level").first()
    if period:
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path(), settings.LOGIN_URL)
        if not has_level_access(request.user, period.level):
            raise PermissionDenied("คุณยังไม่ได้รับสิทธิ์เข้าถึงไฟล์นี้")
    elif StudentProfile.objects.filter(photo=path).exists():
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path(), settings.LOGIN_URL)
        if not request.user.is_staff:
            raise PermissionDenied("ไฟล์รูปนักเรียนสำหรับผู้ดูแลระบบเท่านั้น")
    elif not Course.objects.filter(poster=path).exists():
        raise Http404
    elif not request.user.is_staff and not Course.objects.filter(poster=path, is_active=True).exists():
        raise Http404

    content_type = mimetypes.guess_type(Path(path).name)[0] or "application/octet-stream"
    response = FileResponse(
        default_storage.open(path, "rb"),
        content_type=content_type,
        as_attachment=bool(period) or not content_type.startswith("image/"),
    )
    response["X-Content-Type-Options"] = "nosniff"
    return response


# =========================================================================
# 2) AUTH VIEWS
# =========================================================================

class StyledLoginView(LoginView):
    """
    หน้าล็อกอินเดียวกันสำหรับทั้งคุณครู/เจ้าหน้าที่ และนักเรียน
    (สิทธิ์จริงตัดสินจาก is_staff ของบัญชี — ?role= ใช้แค่ปรับข้อความ/แท็บที่แสดงผลเท่านั้น
    ไม่ได้ใช้กำหนดสิทธิ์ จึงไม่กระทบความปลอดภัยไม่ว่าจะเข้าผ่านแท็บไหน)
    """

    template_name = "lms/login.html"
    authentication_form = StyledAuthenticationForm
    redirect_authenticated_user = True

    def get_success_url(self):
        # ถ้ามาจากลิงก์ที่ต้องล็อกอินก่อน (เช่น ?next=/period/5/) ให้กลับไปหน้านั้นต่อ
        # ถ้าไม่มี next ค่อย fallback ไปตามสิทธิ์ (แอดมิน/นักเรียน)
        redirect_to = self.get_redirect_url()
        if redirect_to:
            return redirect_to
        return reverse_lazy("lms:post_login_redirect")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        role = self.request.GET.get("role", "student")
        if role not in ("student", "teacher"):
            role = "student"
        context["login_role"] = role
        return context


@login_required
def post_login_redirect(request):
    """เด้งไปหลังบ้านแอดมินหรือหน้านักเรียน ตามสิทธิ์ของบัญชีที่ล็อกอิน"""
    if request.user.is_staff:
        return redirect("lms:staff_dashboard")
    return redirect("lms:student_home")


# =========================================================================
# 3) STUDENT VIEWS
# =========================================================================

@login_required
def student_home(request):
    """หน้า 'คอร์สของฉัน' — สรุปคอร์สที่ลงทะเบียน พร้อมความคืบหน้าแต่ละเลเวล"""
    profile = get_student_profile(request.user)
    if not profile:
        if request.user.is_staff:
            return redirect("lms:staff_dashboard")
        messages.error(request, "บัญชีนี้ยังไม่ได้ผูกกับข้อมูลนักเรียน กรุณาติดต่อผู้ดูแลระบบ")
        return redirect("lms:dashboard")

    enrollments = profile.enrollments.select_related("course").order_by("-updated_at")
    course_summaries = []
    for enrollment in enrollments:
        course = enrollment.course
        levels = course.levels.all().order_by("code")
        unlocked_ids = set(
            profile.level_access.filter(level__course=course, unlocked=True).values_list("level_id", flat=True)
        )
        course_summaries.append(
            {
                "enrollment": enrollment,
                "course": course,
                "levels": levels,
                "unlocked_ids": unlocked_ids,
            }
        )
    return render(
        request,
        "lms/student_home.html",
        {"profile": profile, "course_summaries": course_summaries},
    )


@login_required
def level_detail(request, slug, code):
    """รายการคาบเรียน (1-12) ภายในเลเวล — เข้าดูได้เฉพาะเลเวลที่ถูกปลดล็อกเท่านั้น"""
    course = get_object_or_404(Course, slug=slug)
    level = get_object_or_404(Level, course=course, code=code)
    unlocked = has_level_access(request.user, level)

    periods = []
    session_status_map = {}
    if unlocked:
        periods = level.periods.all().order_by("number")
        profile = get_student_profile(request.user)
        if profile:
            sessions_qs = LearningSession.objects.filter(student=profile, period__level=level).order_by(
                "period_id", "-start_datetime"
            )
            sessions_by_period = {}
            for s in sessions_qs:
                sessions_by_period.setdefault(s.period_id, []).append(s)
            for period in periods:
                plist = sessions_by_period.get(period.id, [])
                success = next((s for s in plist if s.status == LearningSession.Status.SUCCESS), None)
                session_status_map[period.id] = success or (plist[0] if plist else None)

    return render(
        request,
        "lms/level_detail.html",
        {
            "course": course,
            "level": level,
            "unlocked": unlocked,
            "periods": periods,
            "session_status_map": session_status_map,
        },
    )


@login_required
def period_player(request, pk):
    """หน้าเรียน/ดูวิดีโอของคาบเรียน — ไม่แสดงตัวเลขนับเวลาถอยหลังบนหน้าจอ"""
    period = get_object_or_404(Period.objects.select_related("level", "level__course"), pk=pk)
    level = period.level
    course = level.course

    if not has_level_access(request.user, level):
        messages.warning(request, "คุณยังไม่ได้รับสิทธิ์เข้าถึงเลเวลนี้ กรุณาติดต่อผู้ดูแลระบบเพื่อขอปลดล็อก")
        return redirect("lms:level_detail", slug=course.slug, code=level.code)

    profile = get_student_profile(request.user)
    last_session = None
    if profile:
        last_session = (
            LearningSession.objects.filter(student=profile, period=period).order_by("-start_datetime").first()
        )

    periods_in_level = level.periods.all().order_by("number")

    return render(
        request,
        "lms/period_player.html",
        {
            "period": period,
            "level": level,
            "course": course,
            "last_session": last_session,
            "periods_in_level": periods_in_level,
            "is_tracked": profile is not None,
        },
    )


# ---- API: ระบบติดตามเวลาเรียน (เรียกผ่าน fetch() และ navigator.sendBeacon) --------

@login_required
@require_POST
def api_session_start(request, period_id):
    """เริ่ม/ต่อเซสชันการเรียน — Stamp เวลา Start ทันที (ผ่าน auto_now_add)"""
    period = get_object_or_404(Period, pk=period_id)
    profile = get_student_profile(request.user)
    if not profile:
        return JsonResponse({"ok": True, "tracked": False})
    if not has_level_access(request.user, period.level):
        return JsonResponse({"ok": False, "error": "no_access"}, status=403)

    session = (
        LearningSession.objects.filter(
            student=profile,
            period=period,
            status=LearningSession.Status.NOT_SUCCESS,
            stop_datetime__isnull=True,
        )
        .order_by("-start_datetime")
        .first()
    )
    if not session:
        session = LearningSession.objects.create(student=profile, period=period)
    return JsonResponse({"ok": True, "tracked": True, "session_id": session.id})


@login_required
@require_POST
def api_session_complete(request, period_id):
    """เรียนจบคาบ — Stamp สถานะ Success + เวลา Stop"""
    period = get_object_or_404(Period, pk=period_id)
    profile = get_student_profile(request.user)
    if not profile:
        return JsonResponse({"ok": True, "tracked": False})

    session_id = request.POST.get("session_id")
    session = LearningSession.objects.filter(
        pk=session_id,
        student=profile,
        period=period,
        status=LearningSession.Status.NOT_SUCCESS,
    ).first()
    if not session:
        session = (
            LearningSession.objects.filter(
                student=profile,
                period=period,
                status=LearningSession.Status.NOT_SUCCESS,
                stop_datetime__isnull=True,
            )
            .order_by("-start_datetime")
            .first()
        )
    if not session:
        return JsonResponse({"ok": False, "error": "session_not_found"}, status=404)

    session.mark_success()
    return JsonResponse({"ok": True})


@login_required
@require_POST
def api_session_beacon(request, period_id):
    """
    เรียกผ่าน navigator.sendBeacon เมื่อผู้เรียนปิด/ออกจากหน้าจอกลางคัน (ก่อนเรียนจบ)
    บันทึกเวลา Stop และคงสถานะเป็น NotSuccess
    """
    period = get_object_or_404(Period, pk=period_id)
    profile = get_student_profile(request.user)
    if profile:
        session_id = request.POST.get("session_id")
        session = LearningSession.objects.filter(pk=session_id, student=profile, period=period).first()
        if not session:
            session = (
                LearningSession.objects.filter(
                    student=profile,
                    period=period,
                    status=LearningSession.Status.NOT_SUCCESS,
                    stop_datetime__isnull=True,
                )
                .order_by("-start_datetime")
                .first()
            )
        if session:
            session.mark_interrupted()
    # sendBeacon ไม่สนใจ response body — ตอบ 204 No Content สั้นๆ พอ
    return HttpResponse(status=204)


# =========================================================================
# 4) STAFF / ADMIN BACK-OFFICE VIEWS
# =========================================================================

@staff_required
def staff_dashboard(request):
    """หน้าแรกหลังบ้านแอดมิน — สรุปภาพรวม + เมนูจัดการหลักสูตร/นักเรียน/รายงาน"""
    context = {
        "total_courses": Course.objects.filter(is_active=True).count(),
        "total_students": StudentProfile.objects.count(),
        "active_count": Enrollment.objects.filter(status=Enrollment.Status.ACTIVE).count(),
        "hold_count": Enrollment.objects.filter(status=Enrollment.Status.HOLD).count(),
        "drop_count": Enrollment.objects.filter(status=Enrollment.Status.DROP).count(),
        "success_count": Enrollment.objects.filter(status=Enrollment.Status.SUCCESS).count(),
        "recent_sessions": LearningSession.objects.select_related(
            "student__user", "period__level__course"
        ).order_by("-start_datetime")[:10],
        "courses": Course.objects.all().order_by("course_number", "name"),
    }
    return render(request, "lms/staff/staff_dashboard.html", context)


@staff_required
def staff_student_list(request):
    """รายชื่อนักเรียนทั้งหมด — ค้นหา และลิงก์ไปหน้าจัดการสิทธิ์ปลดล็อกเลเวลของแต่ละคน"""
    q = request.GET.get("q", "").strip()
    students = (
        StudentProfile.objects.select_related("user")
        .prefetch_related("enrollments__course")
        .order_by("student_code")
    )
    if q:
        students = students.filter(
            Q(student_code__icontains=q)
            | Q(user__first_name__icontains=q)
            | Q(user__last_name__icontains=q)
            | Q(user__username__icontains=q)
        )
    return render(request, "lms/staff/student_list.html", {"students": students, "q": q})


@staff_required
def student_access(request, pk):
    """จัดการสิทธิ์ปลดล็อกเลเวลของนักเรียนรายคน (ติ๊กเลือก + ปุ่มบันทึก)"""
    profile = get_object_or_404(StudentProfile, pk=pk)
    enrolled_course_ids = profile.enrollments.values_list("course_id", flat=True)
    courses = Course.objects.filter(id__in=enrolled_course_ids).order_by("course_number", "name")
    if not courses.exists():
        # ยังไม่มีการลงทะเบียนคอร์สใดเลย — แสดงคอร์สทั้งหมดไว้เผื่อแอดมินต้องการเปิดสิทธิ์ล่วงหน้า
        courses = Course.objects.all().order_by("course_number", "name")

    if request.method == "POST":
        unlocked_ids = {int(x) for x in request.POST.getlist("unlocked_levels")}
        all_level_ids = Level.objects.filter(course__in=courses).values_list("id", flat=True)
        for level_id in all_level_ids:
            access, _ = CourseLevelAccess.objects.get_or_create(student=profile, level_id=level_id)
            should_unlock = level_id in unlocked_ids
            if should_unlock and not access.unlocked:
                access.unlock(by_user=request.user)
            elif not should_unlock and access.unlocked:
                access.lock()
        messages.success(request, f"บันทึกสิทธิ์การเข้าถึงเลเวลของ {profile.full_name} เรียบร้อยแล้ว")
        return redirect("lms:student_access", pk=profile.pk)

    access_map = {a.level_id: a for a in CourseLevelAccess.objects.filter(student=profile)}
    courses_with_levels = []
    for course in courses:
        level_rows = []
        for level in course.levels.all().order_by("code"):
            access = access_map.get(level.id)
            level_rows.append({"level": level, "unlocked": access.unlocked if access else False})
        courses_with_levels.append({"course": course, "levels": level_rows})

    return render(
        request,
        "lms/staff/student_access.html",
        {"profile": profile, "courses_with_levels": courses_with_levels},
    )


# ---- จัดการเนื้อหา: แนบไฟล์ให้แต่ละคาบเรียน -----------------------------------

@staff_required
def staff_content(request):
    """ศูนย์รวมไฟล์คาบเรียน — เลือกเลเวลเพื่อแนบ/แก้ไขไฟล์ของแต่ละคาบ"""
    courses = Course.objects.all().order_by("course_number", "name").prefetch_related("levels__periods")
    rows = []
    for course in courses:
        level_rows = []
        for level in course.levels.all():
            periods = list(level.periods.all())
            with_files = sum(1 for p in periods if p.material_file)
            level_rows.append(
                {
                    "level": level,
                    "with_files": with_files,
                    "total": len(periods),
                    "complete": bool(periods) and with_files == len(periods),
                }
            )
        rows.append({"course": course, "levels": level_rows})
    return render(request, "lms/staff/content_overview.html", {"rows": rows})


@staff_required
def staff_level_periods(request, slug, code):
    """จัดการรายละเอียด รูปแบบ และไฟล์ของคาบเรียนทั้งเลเวลในหน้าเดียว"""
    course = get_object_or_404(Course, slug=slug)
    level = get_object_or_404(Level, course=course, code=code)
    queryset = Period.objects.filter(level=level).order_by("number")
    PeriodFormSet = modelformset_factory(Period, form=PeriodContentForm, extra=0)

    if request.method == "POST":
        formset = PeriodFormSet(request.POST, request.FILES, queryset=queryset)
        if formset.is_valid():
            formset.save()
            messages.success(request, f"บันทึกไฟล์และรายละเอียดคาบเรียนของเลเวล {level.code} เรียบร้อยแล้ว")
            return redirect("lms:staff_level_periods", slug=course.slug, code=level.code)
        messages.error(request, "บันทึกไม่สำเร็จ กรุณาตรวจสอบข้อมูลและไฟล์ที่แนบ")
    else:
        formset = PeriodFormSet(queryset=queryset)

    rows = [{"form": form, "period": form.instance} for form in formset.forms]
    return render(
        request,
        "lms/staff/level_periods.html",
        {"course": course, "level": level, "formset": formset, "rows": rows},
    )


# ---- Reports ------------------------------------------------------------

@staff_required
def report_3_1(request):
    """Report 3.1 — ภาพรวมหลักสูตรทั้งหมด พร้อมโปสเตอร์ และจำนวนระดับ/คาบเรียน"""
    courses = Course.objects.all().order_by("course_number", "name").prefetch_related("levels__periods")
    return render(request, "lms/staff/report_3_1.html", {"courses": courses})


def _build_report_3_2_queryset(get_params):
    """สร้าง Form + Queryset ที่ผ่านการกรองแล้ว ใช้ร่วมกันทั้งหน้า Preview และ Print PDF"""
    form = ReportFilterForm(get_params or None)
    qs = LearningSession.objects.select_related(
        "student__user", "period__level", "period__level__course"
    ).order_by(
        "period__level__course__course_number",
        "student__student_code",
        "period__level__code",
        "period__number",
    )

    if form.is_valid():
        cd = form.cleaned_data
        if cd.get("course"):
            qs = qs.filter(period__level__course=cd["course"])
        if cd.get("level_category"):
            qs = qs.filter(period__level__category=cd["level_category"])
        if cd.get("progress_status"):
            qs = qs.filter(status=cd["progress_status"])
        if cd.get("date_from"):
            qs = qs.filter(start_datetime__date__gte=cd["date_from"])
        if cd.get("date_to"):
            qs = qs.filter(start_datetime__date__lte=cd["date_to"])
        if cd.get("student_status"):
            qs = qs.filter(
                student__enrollments__status=cd["student_status"],
                student__enrollments__course=F("period__level__course"),
            )
    return form, qs


def _describe_filters(form):
    if not form.is_valid():
        return "ทั้งหมด (ไม่มีการกรอง)"
    cd = form.cleaned_data
    parts = []
    if cd.get("course"):
        parts.append(f"หลักสูตร: {cd['course'].name}")
    if cd.get("level_category"):
        parts.append(f"ระดับ: {dict(Level.Category.choices).get(cd['level_category'])}")
    if cd.get("student_status"):
        parts.append(f"สถานะนักเรียน: {dict(Enrollment.Status.choices).get(cd['student_status'])}")
    if cd.get("progress_status"):
        parts.append(f"สถานะการเรียน: {dict(LearningSession.Status.choices).get(cd['progress_status'])}")
    if cd.get("date_from"):
        parts.append(f"ตั้งแต่: {cd['date_from'].strftime('%d/%m/%Y')}")
    if cd.get("date_to"):
        parts.append(f"ถึง: {cd['date_to'].strftime('%d/%m/%Y')}")
    return " | ".join(parts) if parts else "ทั้งหมด (ไม่มีการกรอง)"


def _pdf_link_callback(uri, rel):
    """
    แปลง URL /static/... หรือ /media/... ให้เป็น path จริงบนดิสก์ ให้ xhtml2pdf ใช้ฝังรูปภาพ/ฟอนต์ลงใน PDF ได้
    (แพทเทิร์นมาตรฐานสำหรับใช้ xhtml2pdf ร่วมกับ Django — ดู README หัวข้อ 'ฟอนต์ภาษาไทยใน PDF')
    """
    if uri.startswith(settings.MEDIA_URL):
        path = os.path.join(settings.MEDIA_ROOT, uri.replace(settings.MEDIA_URL, "", 1))
        return path if os.path.isfile(path) else uri

    if uri.startswith(settings.STATIC_URL):
        rel_path = uri.replace(settings.STATIC_URL, "", 1)
        candidates = [os.path.join(settings.STATIC_ROOT, rel_path)] if settings.STATIC_ROOT else []
        candidates += [os.path.join(d, rel_path) for d in settings.STATICFILES_DIRS]
        for candidate in candidates:
            if os.path.isfile(candidate):
                return candidate
        return uri

    return uri


@staff_required
def report_3_2(request):
    """Report 3.2 — แยกตามคลาสและนักเรียน พร้อมฟิลเตอร์ครบถ้วน + ปุ่ม Preview / Print PDF"""
    form, qs = _build_report_3_2_queryset(request.GET)

    paginator = Paginator(qs, 50)
    page_obj = paginator.get_page(request.GET.get("page", 1))

    query_no_page = request.GET.copy()
    query_no_page.pop("page", None)

    return render(
        request,
        "lms/staff/report_3_2.html",
        {
            "form": form,
            "page_obj": page_obj,
            "total_count": paginator.count,
            "query_no_page": query_no_page.urlencode(),
        },
    )


@staff_required
def report_3_2_print(request):
    """Print PDF ของ Report 3.2 (รวมทุกแถวที่ผ่านการกรอง ไม่ตัดหน้า)"""
    if not PISA_AVAILABLE:
        return HttpResponse(
            "ฟีเจอร์ Print PDF ต้องติดตั้งไลบรารีเพิ่มเติมก่อน กรุณารันคำสั่ง: pip install xhtml2pdf",
            status=501,
            content_type="text/plain; charset=utf-8",
        )

    form, qs = _build_report_3_2_queryset(request.GET)
    html = render_to_string(
        "lms/staff/report_3_2_pdf.html",
        {
            "rows": qs,
            "generated_at": timezone.localtime(),
            "filters_summary": _describe_filters(form),
            "total_count": qs.count(),
        },
    )
    result = io.BytesIO()
    try:
        pdf = pisa.CreatePDF(src=html, dest=result, link_callback=_pdf_link_callback)
    except Exception:
        import traceback

        # พิมพ์ error จริงออกทาง Terminal (console) เพื่อช่วยวินิจฉัยปัญหา
        # (หน้าเว็บยังคงแสดงข้อความสุภาพตามเดิม ไม่กระทบผู้ใช้งาน)
        print("=" * 70)
        print("PDF GENERATION ERROR — รายละเอียดสำหรับดีบัก:")
        traceback.print_exc()
        print("=" * 70)
        return HttpResponse(
            "เกิดข้อผิดพลาดขณะสร้างไฟล์ PDF กรุณาตรวจสอบว่าได้ติดตั้งฟอนต์ภาษาไทยตามคำแนะนำใน README แล้ว",
            status=500,
            content_type="text/plain; charset=utf-8",
        )
    if pdf.err:
        return HttpResponse("เกิดข้อผิดพลาดในการสร้างไฟล์ PDF", status=500)

    response = HttpResponse(result.getvalue(), content_type="application/pdf")
    filename = f"report_3_2_{timezone.localdate().isoformat()}.pdf"
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


@staff_required
def student_learning_history_pdf(request, pk):
    """พิมพ์ประวัติการเข้าเรียนทั้งหมดของนักเรียนรายคนเป็น PDF"""
    if not PISA_AVAILABLE:
        return HttpResponse(
            "ฟีเจอร์ Print PDF ต้องติดตั้งไลบรารีเพิ่มเติมก่อน กรุณารันคำสั่ง: pip install xhtml2pdf",
            status=501,
            content_type="text/plain; charset=utf-8",
        )

    profile = get_object_or_404(StudentProfile.objects.select_related("user"), pk=pk)
    rows = (
        LearningSession.objects.filter(student=profile)
        .select_related("period__level__course")
        .order_by(
            "period__level__course__course_number",
            "period__level__code",
            "period__number",
            "start_datetime",
        )
    )
    html = render_to_string(
        "lms/staff/student_learning_history_pdf.html",
        {
            "profile": profile,
            "rows": rows,
            "generated_at": timezone.localtime(),
            "total_count": rows.count(),
        },
    )
    result = io.BytesIO()
    try:
        pdf = pisa.CreatePDF(src=html, dest=result, link_callback=_pdf_link_callback)
    except Exception:
        import traceback

        print("=" * 70)
        print("STUDENT LEARNING HISTORY PDF ERROR:")
        traceback.print_exc()
        print("=" * 70)
        return HttpResponse(
            "เกิดข้อผิดพลาดขณะสร้างไฟล์ PDF กรุณาตรวจสอบการติดตั้งฟอนต์และไลบรารี",
            status=500,
            content_type="text/plain; charset=utf-8",
        )
    if pdf.err:
        return HttpResponse("เกิดข้อผิดพลาดในการสร้างไฟล์ PDF", status=500)

    response = HttpResponse(result.getvalue(), content_type="application/pdf")
    response["Content-Disposition"] = (
        f'attachment; filename="student_learning_history_{profile.student_code}.pdf"'
    )
    return response
