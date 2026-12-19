"""
models.py — โครงสร้างฐานข้อมูลระบบคอร์สเรียน EQ.Science Center

โครงสร้างหลัก:
    Course (คอร์สเรียน)
      └── Level (เลเวล: Basic / Intermediate / Advanced, เช่น L1.1-L1.3)
            └── Period (คาบเรียนย่อย 1-12 คาบ ต่อเลเวล พร้อมไฟล์คาบเรียน)

    StudentProfile (ข้อมูลนักเรียน ต่อยอดจาก django.contrib.auth.User)
      └── Enrollment (สถานะนักเรียนต่อคอร์ส: Active / Hold / Drop)
      └── CourseLevelAccess (สิทธิ์การเข้าถึงเลเวล - ปลดล็อกทีละเลเวล)
      └── LearningSession (บันทึกการเข้าเรียนแต่ละคาบ)
"""
from django.conf import settings
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Max
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify


# จำนวนวันสูงสุดที่อนุญาตให้ "Hold" สถานะนักเรียนได้ (อิงตาม 2 เดือน ~ 62 วัน)
MAX_HOLD_DAYS = 62
TEACHER_GROUP_NAME = "ครูผู้สอน"


def validate_thai_national_id(value):
    if not value:
        return
    if len(value) != 13 or not value.isascii() or not value.isdigit():
        raise ValidationError("กรุณากรอกเลขประจำตัวประชาชนเป็นตัวเลข 13 หลัก", code="invalid_national_id")

    checksum = (11 - sum(int(digit) * (13 - index) for index, digit in enumerate(value[:12])) % 11) % 10
    if checksum != int(value[-1]):
        raise ValidationError("เลขประจำตัวประชาชนไม่ถูกต้อง", code="invalid_national_id")


def next_course_number():
    current_max = Course.objects.aggregate(max_number=Max("course_number"))["max_number"]
    return (current_max or 0) + 1


class Course(models.Model):
    """คอร์สเรียน เช่น 'IoT อัจฉริยะและการเขียนโปรแกรมภาษา C', 'Micro:bit', 'Python Data Science' ฯลฯ"""

    name = models.CharField("ชื่อคอร์ส", max_length=200)
    course_number = models.PositiveIntegerField("เลขหลักสูตร", unique=True, default=next_course_number)
    slug = models.SlugField("Slug (URL)", max_length=220, unique=True, blank=True)
    description = models.TextField("รายละเอียดคอร์ส", blank=True)
    age_range = models.CharField(
        "ช่วงอายุ / กลุ่มเป้าหมาย", max_length=150, blank=True,
        help_text="เช่น มัธยมต้น - มหาวิทยาลัย, ป.5 - มัธยมปลาย, เด็ก 4-6 ปี",
    )
    schedule = models.CharField(
        "รอบเรียน", max_length=200, blank=True,
        help_text="เช่น เสาร์ 10:00-12:00 น. / อาทิตย์ 15:30-17:30 น.",
    )
    poster = models.ImageField("โปสเตอร์คอร์ส", upload_to="course_posters/", blank=True, null=True)
    is_active = models.BooleanField("เปิดใช้งาน", default=True)
    created_at = models.DateTimeField("สร้างเมื่อ", auto_now_add=True)
    updated_at = models.DateTimeField("แก้ไขล่าสุด", auto_now=True)

    class Meta:
        verbose_name = "คอร์สเรียน"
        verbose_name_plural = "1. คอร์สเรียน & เลเวล"
        ordering = ["course_number", "name"]

    def __str__(self):
        return f"{self.course_number}. {self.name}"

    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(self.name) or "course"
            slug_candidate = base_slug
            n = 1
            while Course.objects.filter(slug=slug_candidate).exclude(pk=self.pk).exists():
                n += 1
                slug_candidate = f"{base_slug}-{n}"
            self.slug = slug_candidate
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("lms:course_detail", kwargs={"slug": self.slug})

    @property
    def total_periods(self):
        return Period.objects.filter(level__course=self).count()


class Level(models.Model):
    """เลเวลย่อยของแต่ละคอร์ส"""

    class Category(models.TextChoices):
        BASIC = "basic", "Basic"
        INTERMEDIATE = "intermediate", "Intermediate"
        ADVANCED = "advanced", "Advanced"
        DOUBLE_ADVANCED = "double_advanced", "Double Advanced"

    course = models.ForeignKey(Course, verbose_name="คอร์สเรียน", on_delete=models.CASCADE, related_name="levels")
    category = models.CharField("หมวดหมู่", max_length=20, choices=Category.choices)
    code = models.CharField("รหัสเลเวล", max_length=10, help_text="เช่น L1.1, L2.3, L3.2")
    name = models.CharField("ชื่อหัวข้อเลเวล", max_length=200, blank=True)
    class Meta:
        verbose_name = "เลเวล"
        verbose_name_plural = "1. คอร์สเรียน & เลเวล (Levels)"
        ordering = ["course", "code"]
        unique_together = ["course", "code"]

    def __str__(self):
        return f"{self.course} — {self.code}"

    def get_absolute_url(self):
        return reverse("lms:level_detail", kwargs={"slug": self.course.slug, "code": self.code})

    @property
    def period_count(self):
        return self.periods.count()


class Period(models.Model):
    """คาบเรียนย่อยภายในเลเวล (1-12 คาบ) พร้อมรูปแบบและไฟล์ประกอบการสอน"""

    class LearningFormat(models.TextChoices):
        ONLINE = "online", "Online"
        ONSITE = "onsite", "Onsite"
        VIDEO = "video", "ลา (Video)"

    level = models.ForeignKey(Level, verbose_name="เลเวล", on_delete=models.CASCADE, related_name="periods")
    number = models.PositiveIntegerField(
        "คาบที่", validators=[MinValueValidator(1), MaxValueValidator(12)]
    )
    title = models.CharField("หัวข้อคาบเรียน", max_length=200, blank=True)
    description = models.TextField("รายละเอียดคาบเรียน", blank=True)
    learning_format = models.CharField(
        "รูปแบบการเรียน", max_length=10, choices=LearningFormat.choices, default=LearningFormat.ONLINE
    )
    # Kept for legacy records, but lesson links are no longer exposed in the admin or student UI.
    video_url = models.URLField("Video URL", max_length=500, blank=True)
    material_file = models.FileField("ไฟล์ประกอบการสอน (Material)", upload_to="materials/%Y/%m/", blank=True, null=True)

    class Meta:
        verbose_name = "คาบเรียน"
        verbose_name_plural = "2. คาบเรียน"
        ordering = ["level", "number"]
        unique_together = ["level", "number"]

    def __str__(self):
        return f"{self.level} — คาบที่ {self.number}"

    def get_absolute_url(self):
        return reverse("lms:period_player", kwargs={"pk": self.pk})

    @property
    def video_info(self):
        """ผลวิเคราะห์ลิงก์ในช่อง Video URL (ประเภท: file / youtube / embed / link) — ดู video_utils.py"""
        from .video_utils import classify_video_url

        return classify_video_url(self.video_url)


class StudentProfile(models.Model):
    """ข้อมูลนักเรียน ต่อยอดจาก django.contrib.auth.User (Username/Password กำหนดโดยแอดมิน)"""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, verbose_name="บัญชีผู้ใช้", on_delete=models.CASCADE, related_name="student_profile"
    )
    student_code = models.CharField("รหัสนักเรียน", max_length=20, unique=True)
    national_id = models.CharField(
        "เลขประจำตัวประชาชน",
        max_length=13,
        unique=True,
        null=True,
        blank=True,
        validators=[validate_thai_national_id],
        help_text="กรอกตัวเลข 13 หลักโดยไม่ต้องใส่ขีด หากไม่มีให้เว้นว่าง",
    )
    phone = models.CharField("เบอร์โทรนักเรียน", max_length=20, blank=True)
    parent_name = models.CharField("ชื่อผู้ปกครอง", max_length=150, blank=True)
    parent_phone = models.CharField("เบอร์โทรผู้ปกครอง", max_length=20, blank=True)
    birth_date = models.DateField("วันเกิด", null=True, blank=True)
    photo = models.ImageField("รูปนักเรียน", upload_to="student_photos/", blank=True, null=True)
    note = models.TextField("หมายเหตุ", blank=True)
    created_at = models.DateTimeField("สร้างเมื่อ", auto_now_add=True)

    class Meta:
        verbose_name = "ข้อมูลนักเรียน"
        verbose_name_plural = "4. นักเรียนทั้งหมด"
        ordering = ["student_code"]

    def __str__(self):
        return f"{self.student_code} — {self.full_name}"

    @property
    def full_name(self):
        return self.user.get_full_name() or self.user.username

    def has_level_access(self, level):
        """เช็คว่านักเรียนคนนี้ถูกปลดล็อกให้เข้าเลเวลนี้หรือยัง"""
        return any(
            access.is_available
            for access in self.level_access.filter(level=level).only(
                "unlocked",
                "paused",
                "due_date",
            )
        )

    def enrollment_for(self, course):
        return self.enrollments.filter(course=course).first()

    @property
    def login_blocked(self):
        return self.enrollments.filter(status__in=[Enrollment.Status.DROP, Enrollment.Status.SUCCESS]).exists()


class TeacherAccount(User):
    class Meta:
        proxy = True
        verbose_name = "บัญชีครู (สำหรับครูผู้สอนเท่านั้น)"
        verbose_name_plural = "3. กำหนดสิทธิ์ครู"


class Enrollment(models.Model):
    """สถานะการลงทะเบียนของนักเรียนต่อคอร์ส: Active / Hold / Drop"""

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        HOLD = "hold", "Hold"
        DROP = "drop", "Drop"
        SUCCESS = "success", "Success"

    student = models.ForeignKey(
        StudentProfile, verbose_name="นักเรียน", on_delete=models.CASCADE, related_name="enrollments"
    )
    course = models.ForeignKey(Course, verbose_name="คอร์สเรียน", on_delete=models.CASCADE, related_name="enrollments")
    status = models.CharField("สถานะนักเรียน", max_length=10, choices=Status.choices, default=Status.ACTIVE)

    start_date = models.DateField("วันที่เริ่มเรียน (Active)", null=True, blank=True)
    end_date = models.DateField("วันที่สิ้นสุด (Active)", null=True, blank=True)

    hold_start_date = models.DateField("วันที่เริ่ม Hold", null=True, blank=True)
    hold_end_date = models.DateField("วันที่สิ้นสุด Hold (สูงสุดไม่เกิน 2 เดือน)", null=True, blank=True)

    drop_date = models.DateField("วันที่ Drop ออก", null=True, blank=True)

    note = models.TextField("หมายเหตุ", blank=True)
    created_at = models.DateTimeField("สร้างเมื่อ", auto_now_add=True)
    updated_at = models.DateTimeField("แก้ไขล่าสุด", auto_now=True)

    class Meta:
        verbose_name = "สถานะนักเรียน (Enrollment)"
        verbose_name_plural = "5. สถานะนักเรียน (Enrollments)"
        ordering = ["-updated_at"]
        unique_together = ["student", "course"]

    def __str__(self):
        return f"{self.student.student_code} — {self.course.name} ({self.get_status_display()})"

    def clean(self):
        errors = {}
        if self.status == self.Status.HOLD and self.hold_start_date and self.hold_end_date:
            if self.hold_end_date < self.hold_start_date:
                errors["hold_end_date"] = "วันที่สิ้นสุด Hold ต้องไม่ก่อนวันที่เริ่ม Hold"
            elif (self.hold_end_date - self.hold_start_date).days > MAX_HOLD_DAYS:
                errors["hold_end_date"] = f"ระยะเวลา Hold ต้องไม่เกิน 2 เดือน (สูงสุด {MAX_HOLD_DAYS} วัน)"
        if self.start_date and self.end_date and self.end_date < self.start_date:
            errors["end_date"] = "วันที่สิ้นสุดต้องไม่ก่อนวันที่เริ่มเรียน"
        if errors:
            raise ValidationError(errors)

    @property
    def hold_days_remaining(self):
        if self.status == self.Status.HOLD and self.hold_start_date:
            used = (timezone.localdate() - self.hold_start_date).days
            return max(MAX_HOLD_DAYS - used, 0)
        return None


class CourseLevelAccess(models.Model):
    """สิทธิ์การเข้าถึงเลเวลของนักเรียน — ควบคุมไม่ให้นักเรียนข้ามไปดูเลเวลที่ยังไม่ได้รับสิทธิ์"""

    class Status(models.TextChoices):
        ACTIVE = "active", "ใช้งานได้"
        DUE_SOON = "due_soon", "ใกล้ครบกำหนด"
        COMPLETED = "completed", "ครบกำหนดแล้ว"
        PAUSED = "paused", "พักการเรียน"

    student = models.ForeignKey(
        StudentProfile, verbose_name="นักเรียน", on_delete=models.CASCADE, related_name="level_access"
    )
    level = models.ForeignKey(Level, verbose_name="เลเวล", on_delete=models.CASCADE, related_name="student_access")
    start_date = models.DateField("วันที่เริ่มสิทธิ์", default=timezone.localdate)
    due_date = models.DateField("วันครบกำหนด", null=True, blank=True)
    unlocked = models.BooleanField(
        "ปลดล็อก",
        default=False,
        help_text="เมื่อติ๊กเลือก นักเรียนคนนี้จะเข้าเรียนในเลเวลนี้ได้",
    )
    paused = models.BooleanField("พักการเรียน", default=False)
    paused_reason = models.TextField("เหตุผลที่พักการเรียน", blank=True)
    unlocked_at = models.DateTimeField("ปลดล็อกเมื่อ", null=True, blank=True)
    unlocked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="ปลดล็อกโดย",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="unlocked_level_accesses",
    )

    class Meta:
        verbose_name = "สิทธิ์การเรียนของนักเรียน"
        verbose_name_plural = "6. สิทธิ์การเรียนของนักเรียน"
        unique_together = ["student", "level"]
        ordering = ["student", "level"]

    def __str__(self):
        return f"{self.student.student_code} — {self.level} ({self.get_status_display()})"

    @property
    def status(self):
        if self.paused or not self.unlocked:
            return self.Status.PAUSED
        if self.due_date is None:
            return self.Status.ACTIVE
        days_remaining = (self.due_date - timezone.localdate()).days
        if days_remaining < 0:
            return self.Status.COMPLETED
        if days_remaining <= 7:
            return self.Status.DUE_SOON
        return self.Status.ACTIVE

    def get_status_display(self):
        return self.Status(self.status).label

    @property
    def is_available(self):
        return self.unlocked and not self.paused and self.status in {
            self.Status.ACTIVE,
            self.Status.DUE_SOON,
        }

    def unlock(self, by_user=None):
        self.unlocked = True
        self.paused = False
        self.paused_reason = ""
        self.unlocked_at = timezone.now()
        self.unlocked_by = by_user
        self.save(update_fields=["unlocked", "paused", "paused_reason", "unlocked_at", "unlocked_by"])

    def lock(self):
        self.unlocked = False
        self.paused = True
        self.unlocked_at = None
        self.unlocked_by = None
        self.save(update_fields=["unlocked", "paused", "unlocked_at", "unlocked_by"])

    def pause(self, reason):
        self.unlocked = False
        self.paused = True
        self.paused_reason = reason.strip()
        self.unlocked_at = None
        self.unlocked_by = None
        self.save(
            update_fields=[
                "unlocked",
                "paused",
                "paused_reason",
                "unlocked_at",
                "unlocked_by",
            ]
        )


class LearningSession(models.Model):
    """
    บันทึกการเข้าเรียนแต่ละครั้งของนักเรียนต่อคาบเรียน

    - start_datetime: ประทับเวลาอัตโนมัติทันทีที่เริ่มเซสชัน (Start)
    - stop_datetime : ประทับเวลาเมื่อเรียนจบ หรือเมื่อปิดหน้าจอกลางคัน (End)
    - status        : NotSuccess (ยังเรียนไม่จบ) / Success (เรียนจบคาบ)
    """

    class Status(models.TextChoices):
        NOT_SUCCESS = "not_success", "NotSuccess"
        SUCCESS = "success", "Success"

    student = models.ForeignKey(
        StudentProfile, verbose_name="นักเรียน", on_delete=models.CASCADE, related_name="learning_sessions"
    )
    period = models.ForeignKey(
        Period, verbose_name="คาบเรียน", on_delete=models.CASCADE, related_name="learning_sessions"
    )
    start_datetime = models.DateTimeField("เวลาเริ่มเรียน (Start)", auto_now_add=True)
    stop_datetime = models.DateTimeField("เวลาสิ้นสุด (Stop/End)", null=True, blank=True, default=None)
    status = models.CharField("สถานะการเรียน", max_length=15, choices=Status.choices, default=Status.NOT_SUCCESS)

    class Meta:
        verbose_name = "บันทึกการเข้าเรียน"
        verbose_name_plural = "5. บันทึกการเข้าเรียน"
        ordering = ["-start_datetime"]
        indexes = [
            models.Index(fields=["student", "period", "status"]),
            models.Index(fields=["status"]),
        ]

    def __str__(self):
        return f"{self.student.student_code} — {self.period} [{self.get_status_display()}]"

    def mark_success(self):
        self.status = self.Status.SUCCESS
        self.stop_datetime = timezone.now()
        self.save(update_fields=["status", "stop_datetime"])

    def mark_interrupted(self):
        """Stamp เวลาออกจากคาบเรียนก่อนเรียนจบ"""
        if self.status != self.Status.SUCCESS and self.stop_datetime is None:
            self.stop_datetime = timezone.now()
            self.save(update_fields=["status", "stop_datetime"])
