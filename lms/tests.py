import tempfile
from datetime import timedelta
from pathlib import Path
from unittest.mock import Mock, patch

from django.contrib.auth.models import Group, Permission, User
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import (
    Course,
    CourseLevelAccess,
    Enrollment,
    LearningSession,
    Level,
    Period,
    StudentProfile,
)
from .integrations.google_sheets import _headers, serialize_instance, sync_instance
from .integrations.google_drive import GoogleDriveStorage
from .forms import EnabledPasswordAdminChangeForm


class MediaServingTests(TestCase):
    def setUp(self):
        self.media_dir = tempfile.TemporaryDirectory()
        self.media_settings = override_settings(MEDIA_ROOT=Path(self.media_dir.name))
        self.media_settings.enable()

        self.course = Course.objects.create(
            name="Test course",
            slug="test-course",
            poster=SimpleUploadedFile("poster.png", b"public poster", content_type="image/png"),
        )
        self.level = Level.objects.create(
            course=self.course,
            category=Level.Category.BASIC,
            code="L1.1",
        )
        self.period = Period.objects.create(
            level=self.level,
            number=1,
            material_file=SimpleUploadedFile("lesson.pdf", b"private lesson"),
        )
        self.student_user = User.objects.create_user(username="student", password="test-password")
        self.profile = StudentProfile.objects.create(user=self.student_user, student_code="TEST01")

    def tearDown(self):
        self.media_settings.disable()
        self.media_dir.cleanup()

    def media_url(self, file_field):
        return reverse("protected_media", kwargs={"path": file_field.name})

    def test_course_poster_is_public(self):
        response = self.client.get(self.media_url(self.course.poster))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(b"".join(response.streaming_content), b"public poster")

    def test_material_requires_login_and_unlocked_level(self):
        url = self.media_url(self.period.material_file)

        self.assertEqual(self.client.get(url).status_code, 302)

        self.client.force_login(self.student_user)
        self.assertEqual(self.client.get(url).status_code, 403)

        CourseLevelAccess.objects.create(student=self.profile, level=self.level, unlocked=True)
        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment", response["Content-Disposition"])
        self.assertEqual(b"".join(response.streaming_content), b"private lesson")

    def test_student_photo_is_staff_only(self):
        self.profile.photo = SimpleUploadedFile("student.png", b"private photo", content_type="image/png")
        self.profile.save()
        url = self.media_url(self.profile.photo)

        self.assertEqual(self.client.get(url).status_code, 302)

        self.client.force_login(self.student_user)
        self.assertEqual(self.client.get(url).status_code, 403)

        staff_user = User.objects.create_user(username="staff", password="test-password", is_staff=True)
        self.client.force_login(staff_user)
        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(b"".join(response.streaming_content), b"private photo")

    def test_media_path_cannot_escape_media_root(self):
        response = self.client.get("/media/../../manage.py")

        self.assertEqual(response.status_code, 404)


class LearningFlowTests(TestCase):
    def setUp(self):
        self.course = Course.objects.create(name="Test course", slug="test-course")
        self.level = Level.objects.create(
            course=self.course,
            category=Level.Category.BASIC,
            code="L1.1",
        )
        self.period = Period.objects.create(level=self.level, number=1, title="Lesson 1")
        self.student_user = User.objects.create_user(username="student", password="test-password")
        self.profile = StudentProfile.objects.create(user=self.student_user, student_code="TEST01")
        self.access = CourseLevelAccess.objects.create(
            student=self.profile,
            level=self.level,
            unlocked=True,
        )
        self.client.force_login(self.student_user)

    def test_student_home_shows_password_support_notice(self):
        response = self.client.get(reverse("lms:student_home"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "หากลืมรหัสผ่านหรือต้องการเปลี่ยนรหัสผ่าน")
        self.assertContains(response, "ติดต่อแอดมินโดยตรงที่ EQ.Science")

    def test_start_reuses_open_session_and_complete_marks_success(self):
        start_url = reverse("lms:api_session_start", kwargs={"period_id": self.period.pk})

        first_response = self.client.post(start_url)
        second_response = self.client.post(start_url)

        self.assertEqual(first_response.status_code, 200)
        self.assertEqual(second_response.status_code, 200)
        self.assertEqual(first_response.json()["session_id"], second_response.json()["session_id"])
        self.assertEqual(LearningSession.objects.count(), 1)

        session = LearningSession.objects.get()
        complete_url = reverse("lms:api_session_complete", kwargs={"period_id": self.period.pk})
        response = self.client.post(complete_url, {"session_id": session.pk})

        self.assertEqual(response.status_code, 200)
        session.refresh_from_db()
        self.assertEqual(session.status, LearningSession.Status.SUCCESS)
        self.assertIsNotNone(session.stop_datetime)

    def test_beacon_keeps_incomplete_status_and_session_can_later_complete(self):
        session = LearningSession.objects.create(student=self.profile, period=self.period)
        beacon_url = reverse("lms:api_session_beacon", kwargs={"period_id": self.period.pk})

        response = self.client.post(beacon_url, {"session_id": session.pk})

        self.assertEqual(response.status_code, 204)
        session.refresh_from_db()
        self.assertEqual(session.status, LearningSession.Status.NOT_SUCCESS)
        self.assertIsNotNone(session.stop_datetime)

        complete_url = reverse("lms:api_session_complete", kwargs={"period_id": self.period.pk})
        complete_response = self.client.post(complete_url, {"session_id": session.pk})
        self.assertEqual(complete_response.status_code, 200)
        session.refresh_from_db()
        self.assertEqual(session.status, LearningSession.Status.SUCCESS)

        start_url = reverse("lms:api_session_start", kwargs={"period_id": self.period.pk})
        new_session_response = self.client.post(start_url)
        self.assertEqual(new_session_response.status_code, 200)
        self.assertNotEqual(new_session_response.json()["session_id"], session.pk)

    def test_start_denied_when_level_is_locked(self):
        self.access.lock()
        start_url = reverse("lms:api_session_start", kwargs={"period_id": self.period.pk})

        response = self.client.post(start_url)

        self.assertEqual(response.status_code, 403)
        self.assertFalse(LearningSession.objects.exists())

    def test_student_lesson_page_shows_attached_file_without_legacy_link(self):
        self.period.video_url = "https://example.test/legacy-lesson"
        self.period.material_file = "materials/lesson.pdf"
        self.period.save()

        response = self.client.get(reverse("lms:period_player", kwargs={"pk": self.period.pk}))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Online")
        self.assertContains(response, "เปิด/ดาวน์โหลดไฟล์คาบเรียน")
        self.assertNotContains(response, "legacy-lesson")


class ReportPdfTests(TestCase):
    def test_staff_can_generate_report_pdf_with_thai_font(self):
        staff_user = User.objects.create_user(username="staff", password="test-password", is_staff=True)
        self.client.force_login(staff_user)

        response = self.client.get(reverse("lms:report_3_2_print"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertTrue(response.content.startswith(b"%PDF-"))

    def test_staff_can_print_all_learning_history_for_one_student(self):
        course = Course.objects.create(name="History course", slug="history-course")
        level = Level.objects.create(course=course, category=Level.Category.DOUBLE_ADVANCED, code="DA1")
        period = Period.objects.create(
            level=level,
            number=1,
            learning_format=Period.LearningFormat.ONSITE,
        )
        student_user = User.objects.create_user(username="history-student", password="test-password")
        profile = StudentProfile.objects.create(user=student_user, student_code="HISTORY01")
        LearningSession.objects.create(student=profile, period=period)
        staff_user = User.objects.create_user(username="staff", password="test-password", is_staff=True)
        self.client.force_login(staff_user)

        response = self.client.get(
            reverse("lms:student_learning_history_pdf", kwargs={"pk": profile.pk})
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertTrue(response.content.startswith(b"%PDF-"))


class StudentLoginStatusTests(TestCase):
    def setUp(self):
        self.course = Course.objects.create(name="Login course", slug="login-course")
        self.user = User.objects.create_user(username="student-login", password="test-password")
        self.profile = StudentProfile.objects.create(user=self.user, student_code="LOGIN01")
        self.enrollment = Enrollment.objects.create(student=self.profile, course=self.course)
        self.login_url = reverse("lms:login")

    def test_drop_or_success_in_any_course_blocks_login(self):
        another_course = Course.objects.create(name="Another course", slug="another-course")
        Enrollment.objects.create(
            student=self.profile,
            course=another_course,
            status=Enrollment.Status.ACTIVE,
        )

        for status in (Enrollment.Status.DROP, Enrollment.Status.SUCCESS):
            with self.subTest(status=status):
                self.client.logout()
                self.enrollment.status = status
                self.enrollment.save()

                response = self.client.post(
                    self.login_url,
                    {"username": "student-login", "password": "test-password"},
                )

                self.assertEqual(response.status_code, 200)
                self.assertNotIn("_auth_user_id", self.client.session)

    def test_active_student_can_log_in(self):
        response = self.client.post(
            self.login_url,
            {"username": "student-login", "password": "test-password"},
        )

        self.assertEqual(response.status_code, 302)
        self.assertIn("_auth_user_id", self.client.session)

    def test_student_list_shows_status_and_permission_actions(self):
        self.enrollment.status = Enrollment.Status.SUCCESS
        self.enrollment.save()
        staff_user = User.objects.create_user(username="staff", password="test-password", is_staff=True)
        self.client.force_login(staff_user)

        response = self.client.get(reverse("lms:staff_student_list"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "นักเรียนทั้งหมด")
        self.assertContains(response, "Success")
        self.assertContains(response, "ประวัติ PDF")
        self.assertContains(
            response,
            reverse("lms:student_learning_history_pdf", kwargs={"pk": self.profile.pk}),
        )


class AdminStudentManagementTests(TestCase):
    def setUp(self):
        self.admin_user = User.objects.create_superuser(
            username="student-admin",
            password="test-password",
            email="admin@example.test",
        )
        self.client.force_login(self.admin_user)

    def test_password_change_offers_enabled_only(self):
        user = User.objects.create_user(username="student-password", password="old-password")

        response = self.client.get(reverse("admin:auth_user_password_change", args=[user.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Enabled")
        self.assertNotContains(response, "Disabled")
        self.assertContains(response, "รหัสผ่านใหม่")

        disabled_form = EnabledPasswordAdminChangeForm(
            user,
            data={
                "password1": "a-new-password-123",
                "password2": "a-new-password-123",
                "usable_password": "false",
            },
        )
        self.assertFalse(disabled_form.is_valid())
        self.assertIn("usable_password", disabled_form.errors)

    def test_student_password_can_match_username(self):
        user = User.objects.create_user(username="student-password", password="old-password")
        form = EnabledPasswordAdminChangeForm(
            user,
            data={
                "password1": user.username,
                "password2": user.username,
                "usable_password": "true",
            },
        )

        self.assertTrue(form.is_valid(), form.errors)

    def test_password_support_notice_is_shown_on_student_login_only(self):
        self.client.logout()
        student_response = self.client.get(reverse("lms:login"), {"role": "student"})
        teacher_response = self.client.get(reverse("lms:login"), {"role": "teacher"})

        self.assertContains(student_response, "หากลืมรหัสผ่านหรือต้องการเปลี่ยนรหัสผ่าน")
        self.assertContains(student_response, "ติดต่อแอดมินโดยตรงที่ EQ.Science")
        self.assertNotContains(teacher_response, "หากลืมรหัสผ่านหรือต้องการเปลี่ยนรหัสผ่าน")

    def test_user_change_list_separates_teachers_and_students(self):
        teacher = User.objects.create_user(username="Kru_List", password="test-password")
        student = User.objects.create_user(username="student-list", password="test-password")
        profile = StudentProfile.objects.create(user=student, student_code="STU001")
        course = Course.objects.create(name="List course", slug="list-course")
        Enrollment.objects.create(student=profile, course=course, status=Enrollment.Status.HOLD)

        response = self.client.get(reverse("admin:auth_user_changelist"))

        self.assertEqual(response.status_code, 200)
        teacher_ids = {user.pk for user in response.context["cl"].result_list}
        self.assertEqual(teacher_ids, {teacher.pk})
        self.assertContains(response, "บัญชีครู")
        self.assertContains(response, "บัญชีนักเรียน")
        self.assertContains(response, "STU001")
        self.assertContains(response, "สถานะนักเรียน")
        self.assertContains(response, "List course: Hold")
        self.assertContains(response, reverse("admin:auth_user_change", args=[student.pk]))

    def test_user_change_page_translates_user_permissions(self):
        user = User.objects.create_user(username="permission-target", password="test-password")

        response = self.client.get(reverse("admin:auth_user_change", args=[user.pk]))

        self.assertEqual(response.status_code, 200)
        permission_labels = [
            "1. ระบบและการจัดการสิทธิ์ | บันทึกการทำงาน | เพิ่ม",
            "1. ระบบและการจัดการสิทธิ์ | ผู้ใช้ | แก้ไข",
            "1. ระบบและการจัดการสิทธิ์ | ประเภทเนื้อหา | ดู",
            "2. ระบบคอร์สเรียนและนักเรียน | คอร์สเรียน | เพิ่ม",
            "2. ระบบคอร์สเรียนและนักเรียน | ข้อมูลนักเรียน | ดู",
        ]
        for label in permission_labels:
            self.assertContains(response, label)
        for english_label in ("Can add log entry", "Can change user", "Content Types"):
            self.assertNotContains(response, english_label)
        self.assertContains(response, "lms/js/admin_permission_labels.js")

        permission_field = response.context["adminform"].form.fields["user_permissions"]
        self.assertEqual(permission_field.label, "สิทธิ์ของผู้ใช้")
        self.assertFalse(
            permission_field.queryset.filter(
                content_type__app_label="auth",
                content_type__model="permission",
                codename="change_permission",
            ).exists()
        )
        self.assertEqual(
            response.context["adminform"].form.fields["groups"].label,
            "กลุ่มผู้ใช้",
        )

    def test_student_creation_form_includes_national_id(self):
        response = self.client.get(reverse("admin:auth_user_add"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "เลขประจำตัวประชาชน")

    def test_teacher_accounts_are_pulled_from_existing_users(self):
        teacher_group, _ = Group.objects.get_or_create(name="ครูผู้สอน")
        for username in ("Kru_Baimon", "Kru_Tonpalm", "Krulan"):
            User.objects.create_user(username=username, password="test-password")
        grouped_teacher = User.objects.create_user(username="teacher-new", password="test-password")
        grouped_teacher.groups.add(teacher_group)
        User.objects.create_user(username="student-only", password="test-password")

        teacher_list_url = reverse("admin:lms_teacheraccount_changelist")
        response = self.client.get(teacher_list_url)

        self.assertEqual(response.status_code, 200)
        for username in ("Kru_Baimon", "Kru_Tonpalm", "Krulan", "teacher-new"):
            self.assertContains(response, username)
        self.assertNotContains(response, "student-only")

        search_response = self.client.get(teacher_list_url, {"q": "Krulan"})
        self.assertContains(search_response, "Krulan")
        self.assertNotContains(search_response, "Kru_Baimon")

        teacher_change = self.client.get(
            reverse("admin:lms_teacheraccount_change", args=[grouped_teacher.pk])
        )
        self.assertEqual(teacher_change.status_code, 200)
        self.assertContains(teacher_change, "กลุ่มครู")
        self.assertFalse(grouped_teacher.is_staff)

    def test_admin_categories_are_numbered_and_teacher_page_has_its_own_label(self):
        student_user = User.objects.create_user(username="teacher-managed-student", password="test-password")
        StudentProfile.objects.create(user=student_user, student_code="TEACHER01")

        index_response = self.client.get(reverse("admin:index"))
        self.assertContains(index_response, "2. คาบเรียน")
        self.assertContains(index_response, "3. กำหนดสิทธิ์ครู")
        self.assertContains(index_response, "4. นักเรียนทั้งหมด")
        self.assertContains(index_response, "5. บันทึกการเข้าเรียน")
        self.assertContains(index_response, "6. สิทธิ์การเรียนของนักเรียน")

        model_links = [
            reverse("admin:lms_course_changelist"),
            reverse("admin:lms_period_changelist"),
            reverse("admin:lms_teacheraccount_changelist"),
            reverse("admin:lms_studentprofile_changelist"),
            reverse("admin:lms_learningsession_changelist"),
            reverse("admin:lms_courselevelaccess_changelist"),
        ]
        link_positions = [index_response.content.index(link.encode()) for link in model_links]
        self.assertEqual(link_positions, sorted(link_positions))

        student_page = self.client.get(reverse("admin:lms_studentprofile_changelist"))
        self.assertEqual(student_page.status_code, 200)
        self.assertContains(student_page, "ข้อมูลนักเรียน")

        group_response = self.client.get(reverse("admin:auth_group_add"))
        self.assertEqual(group_response.status_code, 200)
        self.assertContains(group_response, "กำหนดสิทธิ์การใช้งาน")
        permission_labels = [
            "1. ระบบและการจัดการสิทธิ์ | บันทึกการทำงาน | เพิ่ม",
            "1. ระบบและการจัดการสิทธิ์ | กลุ่มผู้ใช้ | แก้ไข",
            "1. ระบบและการจัดการสิทธิ์ | สิทธิ์ | ลบ",
            "1. ระบบและการจัดการสิทธิ์ | ผู้ใช้ | ดู",
            "1. ระบบและการจัดการสิทธิ์ | ประเภทเนื้อหา | เพิ่ม",
            "2. ระบบคอร์สเรียนและนักเรียน | คอร์สเรียน | เพิ่ม",
            "2. ระบบคอร์สเรียนและนักเรียน | สิทธิ์การเข้าถึงเลเวล | แก้ไข",
            "2. ระบบคอร์สเรียนและนักเรียน | สถานะนักเรียน | ลบ",
            "2. ระบบคอร์สเรียนและนักเรียน | บันทึกการเข้าเรียน | ดู",
            "2. ระบบคอร์สเรียนและนักเรียน | เลเวล | แก้ไข",
            "2. ระบบคอร์สเรียนและนักเรียน | คาบเรียน | เพิ่ม",
            "2. ระบบคอร์สเรียนและนักเรียน | ข้อมูลนักเรียน | ดู",
            "2. ระบบคอร์สเรียนและนักเรียน | บัญชีครู (สำหรับครูผู้สอนเท่านั้น) | เพิ่ม",
            "2. ระบบคอร์สเรียนและนักเรียน | รอบการใช้งาน | ดู",
        ]
        label_positions = [group_response.content.index(label.encode()) for label in permission_labels]
        self.assertEqual(label_positions, sorted(label_positions))
        self.assertNotContains(group_response, "สิทธิ์ | แก้ไข")
        permission_field = group_response.context["adminform"].form.fields["permissions"]
        self.assertFalse(
            permission_field.queryset.filter(
                content_type__app_label="auth",
                content_type__model="permission",
                codename="change_permission",
            ).exists()
        )
        for english_action in ("Can add ", "Can change ", "Can delete ", "Can view "):
            self.assertNotContains(group_response, english_action)
        self.assertContains(group_response, "lms/js/admin_permission_labels.js")

        group = Group.objects.create(name="กลุ่มทดสอบคำแปล")
        group.permissions.set(Permission.objects.all())
        change_response = self.client.get(reverse("admin:auth_group_change", args=[group.pk]))
        self.assertEqual(change_response.status_code, 200)
        self.assertContains(change_response, permission_labels[0])
        self.assertContains(change_response, permission_labels[5])
        self.assertContains(change_response, permission_labels[3])
        for english_action in ("Can add ", "Can change ", "Can delete ", "Can view "):
            self.assertNotContains(change_response, english_action)
        self.assertContains(change_response, "lms/js/admin_permission_labels.js")

    def test_permission_selector_controls_have_thai_translations(self):
        labels_script = Path(__file__).resolve().parents[1] / "static" / "lms" / "js" / "admin_permission_labels.js"
        script = labels_script.read_text(encoding="utf-8")

        for english_label in ("Remove all %s", "Choose all %s", "Available %s", "Filter"):
            self.assertIn(f'"{english_label}"', script)
        for thai_label in ("นำออกทั้งหมด", "เลือกทั้งหมด", "รายการทั้งหมด", "ค้นหา"):
            self.assertIn(thai_label, script)

    def test_national_id_is_optional_and_validated_when_provided(self):
        prefix = "123456789012"
        checksum = (11 - sum(int(digit) * (13 - index) for index, digit in enumerate(prefix)) % 11) % 10
        valid_national_id = prefix + str(checksum)
        user = User.objects.create_user(username="student-id", password="test-password")
        profile = StudentProfile(user=user, student_code="NATIONAL01", national_id=valid_national_id)
        profile.full_clean()

        profile.national_id = valid_national_id[:-1] + str((checksum + 1) % 10)
        with self.assertRaises(ValidationError):
            profile.full_clean()

        profile.national_id = None
        profile.full_clean()


class CourseAdminOrganizationTests(TestCase):
    def test_course_list_is_a_course_and_level_picker(self):
        course = Course.objects.create(name="Picker course", slug="picker-course")
        level = Level.objects.create(course=course, category=Level.Category.BASIC, code="L1.1")
        admin_user = User.objects.create_superuser(
            username="picker-admin",
            password="test-password",
            email="admin@example.test",
        )
        self.client.force_login(admin_user)

        response = self.client.get(reverse("admin:lms_course_changelist"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "เลือกคอร์สเรียนและเลเวลเพื่อเปลี่ยนแปลง")
        self.assertContains(response, 'id="course-picker-form"')
        self.assertNotContains(response, 'id="course-picker-search"')
        self.assertNotContains(response, 'id="course-picker-search-form"')
        self.assertNotContains(response, "พิมพ์ชื่อคอร์สหรือเลเวล")
        self.assertContains(response, "ยืนยัน")
        self.assertContains(response, 'name="course_id"')
        self.assertContains(response, 'name="level_id"')
        self.assertContains(response, "Picker course")
        self.assertContains(response, "L1.1")
        self.assertContains(response, "admin_course_picker.js")
        self.assertNotContains(response, "โปสเตอร์คอร์ส")
        self.assertNotContains(response, "จำนวนเลเวล")

        select_url = reverse("admin:lms_course_select")
        response_html = response.content.decode()
        picker_form_id = response_html.index('id="course-picker-form"')
        picker_form_start = response_html.rfind("<form", 0, picker_form_id)
        picker_form_end = response_html.index("</form>", picker_form_id)
        picker_form_html = response_html[picker_form_start:picker_form_end]
        self.assertIn(select_url, picker_form_html)
        self.assertIn(">ยืนยัน</button>", picker_form_html)

        course_response = self.client.get(select_url, {"course_id": course.pk})
        self.assertRedirects(
            course_response,
            reverse("admin:lms_course_change", args=[course.pk]),
        )
        level_response = self.client.get(
            select_url,
            {"course_id": course.pk, "level_id": level.pk},
        )
        self.assertRedirects(
            level_response,
            reverse("admin:lms_level_change", args=[level.pk]),
        )

    def test_course_picker_rejects_level_from_another_course(self):
        first_course = Course.objects.create(name="First picker course", slug="first-picker-course")
        second_course = Course.objects.create(name="Second picker course", slug="second-picker-course")
        level = Level.objects.create(
            course=second_course,
            category=Level.Category.BASIC,
            code="L1.1",
        )
        admin_user = User.objects.create_superuser(
            username="picker-security-admin",
            password="test-password",
            email="admin@example.test",
        )
        self.client.force_login(admin_user)

        response = self.client.get(
            reverse("admin:lms_course_select"),
            {"course_id": first_course.pk, "level_id": level.pk},
        )

        self.assertEqual(response.status_code, 404)

    def test_course_and_period_sections_are_not_duplicated(self):
        next_course_number = (
            Course.objects.order_by("-course_number").values_list("course_number", flat=True).first() or 0
        ) + 1
        earlier_course = Course.objects.create(
            name="Earlier course",
            slug="earlier-course",
            course_number=next_course_number,
        )
        course = Course.objects.create(
            name="Admin course",
            slug="admin-course",
            course_number=next_course_number + 1,
        )
        level = Level.objects.create(course=course, category=Level.Category.BASIC, code="L1.1")
        earlier_level = Level.objects.create(
            course=earlier_course,
            category=Level.Category.BASIC,
            code="L1.1",
        )
        Period.objects.create(
            level=level,
            number=1,
            title="Matching lesson",
            learning_format=Period.LearningFormat.ONLINE,
        )
        Period.objects.create(
            level=level,
            number=2,
            title="Different number",
            learning_format=Period.LearningFormat.ONSITE,
        )
        Period.objects.create(
            level=earlier_level,
            number=1,
            title="Different course",
            learning_format=Period.LearningFormat.ONLINE,
        )
        admin_user = User.objects.create_superuser(
            username="catalog-admin",
            password="test-password",
            email="admin@example.test",
        )
        self.client.force_login(admin_user)

        index_response = self.client.get(reverse("admin:index"))
        self.assertEqual(index_response.status_code, 200)
        self.assertContains(index_response, reverse("admin:lms_course_changelist"))
        self.assertContains(index_response, reverse("admin:lms_period_changelist"))
        self.assertNotContains(index_response, reverse("admin:lms_level_changelist"))

        course_response = self.client.get(reverse("admin:lms_course_change", kwargs={"object_id": course.pk}))
        self.assertEqual(course_response.status_code, 200)
        self.assertNotContains(course_response, 'name="levels-0-order"')
        self.assertNotContains(course_response, "ลำดับการแสดงผล")

        level_response = self.client.get(reverse("admin:lms_level_change", kwargs={"object_id": level.pk}))
        self.assertEqual(level_response.status_code, 200)
        self.assertNotContains(level_response, 'name="periods-0-number"')
        self.assertNotContains(level_response, "ลำดับ")

        period_list = self.client.get(reverse("admin:lms_period_changelist"))
        self.assertEqual(period_list.status_code, 200)
        self.assertContains(period_list, "เลือกคาบเรียน")
        self.assertContains(period_list, "lms/css/admin_period_filter.css")
        self.assertNotContains(period_list, "Matching lesson")
        self.assertNotContains(period_list, 'class="action-checkbox"')
        html = period_list.content.decode()
        self.assertLess(
            html.index(f"{earlier_course.course_number}. Earlier course"),
            html.index(f"{course.course_number}. Admin course"),
        )

        filtered_periods = self.client.get(
            reverse("admin:lms_period_changelist"),
            {
                "apply": "1",
                "course_id": str(course.pk),
                "number": "1",
                "learning_format": Period.LearningFormat.ONLINE,
            },
        )
        self.assertEqual(filtered_periods.status_code, 200)
        self.assertContains(filtered_periods, "Matching lesson")
        self.assertNotContains(filtered_periods, "Different number")
        self.assertNotContains(filtered_periods, "Different course")


class AttendanceAdminTests(TestCase):
    def setUp(self):
        course = Course.objects.create(name="Attendance course", slug="attendance-course")
        level = Level.objects.create(course=course, category=Level.Category.BASIC, code="L1.1")
        self.period = Period.objects.create(level=level, number=5)
        student_user = User.objects.create_user(
            username="attendance-student",
            password="test-password",
            first_name="Nattaporn",
            last_name="Jaidee",
        )
        self.student = StudentProfile.objects.create(user=student_user, student_code="ATTEND01")
        admin_user = User.objects.create_superuser(
            username="attendance-admin",
            password="test-password",
            email="admin@example.test",
        )
        self.client.force_login(admin_user)

    def create_session(self, status, stop_datetime=None):
        session = LearningSession.objects.create(student=self.student, period=self.period)
        session.status = status
        if stop_datetime is not None:
            session.stop_datetime = stop_datetime
        session.save(update_fields=["status", "stop_datetime"])
        return session

    def test_attendance_admin_displays_real_sessions_and_auto_refresh_controls(self):
        active = self.create_session(LearningSession.Status.NOT_SUCCESS)
        completed = self.create_session(LearningSession.Status.SUCCESS, timezone.now())
        interrupted = self.create_session(
            LearningSession.Status.NOT_SUCCESS,
            timezone.now(),
        )
        older = self.create_session(
            LearningSession.Status.SUCCESS,
            timezone.now() - timedelta(days=2),
        )
        LearningSession.objects.filter(pk=older.pk).update(
            start_datetime=timezone.now() - timedelta(days=2)
        )

        response = self.client.get(reverse("admin:lms_learningsession_changelist"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "โหมดอัตโนมัติ:")
        self.assertContains(response, "เปิดใช้งาน")
        self.assertContains(response, "ค้นหาชื่อนักเรียน")
        self.assertContains(response, "สถานะ: ทั้งหมด")
        self.assertContains(response, "data-feed-url=")
        self.assertContains(response, "Nattaporn Jaidee")
        self.assertContains(response, "กำลังเรียน")
        self.assertContains(response, "เรียนจบแล้ว")
        self.assertContains(response, "หยุดก่อนจบ")
        self.assertNotContains(response, f'data-session-id="{older.pk}"')
        self.assertContains(response, f'data-session-id="{active.pk}"')
        self.assertContains(response, f'data-session-id="{completed.pk}"')
        self.assertContains(response, f'data-session-id="{interrupted.pk}"')

    def test_attendance_feed_applies_search_status_and_date_filters(self):
        completed = self.create_session(LearningSession.Status.SUCCESS, timezone.now())
        active = self.create_session(LearningSession.Status.NOT_SUCCESS)
        feed_url = reverse("admin:lms_learningsession_feed")
        today = timezone.localdate().isoformat()

        response = self.client.get(
            feed_url,
            {
                "q": "Nattaporn Jaidee",
                "status": "completed",
                "date_from": today,
                "date_to": today,
            },
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["total"], 1)
        self.assertEqual([row["id"] for row in payload["rows"]], [completed.pk])
        self.assertEqual(payload["rows"][0]["status_label"], "เรียนจบแล้ว")
        self.assertNotIn(active.pk, [row["id"] for row in payload["rows"]])

    def test_video_learning_format_uses_requested_label(self):
        self.assertEqual(dict(Period.LearningFormat.choices)["video"], "ลา (Video)")


class CourseCatalogTests(TestCase):
    def test_catalog_has_all_requested_numbers_and_names(self):
        catalog = Course.objects.filter(course_number__range=(1, 26))

        self.assertEqual(catalog.count(), 26)
        self.assertEqual(
            catalog.get(course_number=11).name,
            "การสร้าง Mobile Appl สำหรับ 'IOS'  & 'Android'",
        )
        self.assertEqual(
            str(catalog.get(course_number=5)),
            "5. การพัฒนาโครงงานอัจฉริยะด้วย Smart IOT",
        )


class GoogleSheetsSerializationTests(TestCase):
    def test_user_sync_excludes_password_hash(self):
        user = User.objects.create_user(username="sheet-user", password="do-not-export")

        self.assertNotIn("password", _headers(User))
        self.assertNotIn(user.password, serialize_instance(user))
        self.assertIn("username", _headers(User))

    def test_student_sync_excludes_national_id(self):
        user = User.objects.create_user(username="private-student", password="test-password")
        prefix = "123456789012"
        checksum = (11 - sum(int(digit) * (13 - index) for index, digit in enumerate(prefix)) % 11) % 10
        profile = StudentProfile.objects.create(
            user=user,
            student_code="PRIVATE01",
            national_id=prefix + str(checksum),
        )

        self.assertNotIn("national_id", _headers(StudentProfile))
        self.assertNotIn(profile.national_id, serialize_instance(profile))

    @override_settings(GOOGLE_DRIVE_FOLDER_ID="drive-folder")
    def test_uploaded_file_sync_uses_protected_drive_url(self):
        course = Course.objects.create(
            name="Drive course",
            slug="drive-course",
            poster="drive/file-id/poster.png",
        )

        row = serialize_instance(course)
        poster_index = _headers(Course).index("poster")
        self.assertTrue(row[poster_index].endswith("/media/drive/file-id/poster.png"))

    @override_settings(GOOGLE_SHEETS_SPREADSHEET_ID="sheet-id")
    @patch("lms.integrations.google_sheets.build_google_service")
    def test_existing_record_updates_its_sheet_row(self, build_service):
        service = Mock()
        build_service.return_value = service
        sheet_api = service.spreadsheets.return_value
        sheet_api.get.return_value.execute.return_value = {
            "sheets": [{"properties": {"title": "Course"}}]
        }
        values_api = sheet_api.values.return_value
        values_api.get.return_value.execute.return_value = {
            "values": [["id"], ["8"]]
        }
        course = Course(id=8, name="Updated course", slug="updated-course")

        sync_instance(Course, course)

        self.assertEqual(values_api.update.call_args.kwargs["range"], "'Course'!A2")
        self.assertEqual(
            values_api.update.call_args.kwargs["body"]["values"][0][0],
            "8",
        )


class GoogleDriveStorageTests(TestCase):
    def test_existing_local_media_remains_readable_after_drive_is_enabled(self):
        with tempfile.TemporaryDirectory() as media_dir:
            legacy_file = Path(media_dir, "materials", "lesson.pdf")
            legacy_file.parent.mkdir()
            legacy_file.write_bytes(b"existing lesson")
            with override_settings(
                GOOGLE_DRIVE_FOLDER_ID="drive-folder",
                MEDIA_ROOT=Path(media_dir),
                SITE_BASE_URL="https://lms.example.test",
            ):
                storage = GoogleDriveStorage()
                self.assertTrue(storage.exists("materials/lesson.pdf"))
                with storage.open("materials/lesson.pdf") as file:
                    self.assertEqual(file.read(), b"existing lesson")
                self.assertEqual(
                    storage.url("drive/file-id/lesson.pdf"),
                    "https://lms.example.test/media/drive/file-id/lesson.pdf",
                )


class StaffContentEditorTests(TestCase):
    def test_staff_can_save_lesson_details_format_and_material(self):
        course = Course.objects.create(name="Test course", slug="test-course")
        level = Level.objects.create(course=course, category=Level.Category.BASIC, code="L1.1")
        period = Period.objects.create(level=level, number=1, title="Old title")
        staff_user = User.objects.create_user(username="staff", password="test-password", is_staff=True)
        self.client.force_login(staff_user)
        url = reverse("lms:staff_level_periods", kwargs={"slug": course.slug, "code": level.code})
        uploaded_file = SimpleUploadedFile("lesson.pdf", b"lesson material", content_type="application/pdf")
        period.video_url = "https://example.test/legacy-lesson"
        period.save()

        form_response = self.client.get(url)
        self.assertEqual(form_response.status_code, 200)
        self.assertContains(form_response, "รูปแบบการเรียน")
        self.assertNotContains(form_response, "legacy-lesson")
        self.assertNotContains(form_response, "video_url")

        with tempfile.TemporaryDirectory() as media_dir, override_settings(MEDIA_ROOT=Path(media_dir)):
            response = self.client.post(
                url,
                {
                    "form-TOTAL_FORMS": "1",
                    "form-INITIAL_FORMS": "1",
                    "form-MIN_NUM_FORMS": "0",
                    "form-MAX_NUM_FORMS": "1000",
                    "form-0-id": str(period.pk),
                    "form-0-title": "Updated title",
                    "form-0-description": "Lesson overview",
                    "form-0-learning_format": Period.LearningFormat.ONSITE,
                    "form-0-material_file": uploaded_file,
                },
            )

            self.assertEqual(response.status_code, 302)
            period.refresh_from_db()
            self.assertEqual(period.title, "Updated title")
            self.assertEqual(period.description, "Lesson overview")
            self.assertEqual(period.learning_format, Period.LearningFormat.ONSITE)
            self.assertTrue(period.material_file)
            self.assertTrue(Path(media_dir, period.material_file.name).is_file())
