"""
Management command: seed_courses

สร้างข้อมูลตั้งต้น (Seed Data) จากโปสเตอร์คอร์สเรียนจริงทั้ง 6 คอร์สของ EQ.Science Center
- สร้าง Course (พร้อมแนบรูปโปสเตอร์จริง) + Level (L1.1-L3.3) + Period (1-12 คาบ/เลเวล) ให้ครบทุกคอร์ส
- ใช้ get_or_create ทุกจุด ⇒ รันซ้ำได้อย่างปลอดภัย ไม่สร้างข้อมูลซ้ำซ้อน

วิธีใช้:
    python manage.py seed_courses
    python manage.py seed_courses --with-demo-users     (เพิ่มบัญชีแอดมิน+นักเรียนตัวอย่างไว้ทดสอบทันที)
"""
import os

from django.conf import settings
from django.contrib.auth.models import User
from django.core.files import File
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from lms.models import (
    Course,
    CourseLevelAccess,
    Enrollment,
    Level,
    Period,
    StudentProfile,
)

# ---------------------------------------------------------------------------
# ข้อมูลคอร์สจริง สรุปมาจากโปสเตอร์ทั้ง 6 ภาพใน Project Knowledge
# ---------------------------------------------------------------------------
COURSES_DATA = [
    {
        "name": "IoT อัจฉริยะ และการเขียนโปรแกรมภาษา C",
        "description": (
            "การพัฒนาโครงงานอัจฉริยะ IoT และการเขียนโปรแกรมภาษา C เรียนรู้จากการลงมือทำจริง "
            "เชื่อมต่ออุปกรณ์ผ่าน Internet & Wi-Fi เขียนโปรแกรมด้วยภาษา C พื้นฐานแน่น ใช้งานได้จริง "
            "ประยุกต์ใช้ AI & Data วิเคราะห์ข้อมูลและสร้างนวัตกรรม เหมาะสำหรับผู้ต้องการสร้าง Portfolio"
        ),
        "age_range": "มัธยมต้น - มหาวิทยาลัย",
        "schedule": "เสาร์ 10:00-12:00 น. / อาทิตย์ 15:30-17:30 น.",
        "poster_file": "course_iot_c.jpg",
        "order": 1,
    },
    {
        "name": "Micro:bit สำหรับเยาวชน",
        "description": (
            "เรียนรู้ Micro:bit อย่างเข้าใจ สนุก และใช้งานได้จริง พัฒนาความคิดสร้างสรรค์และทักษะการแก้ปัญหา "
            "ลงมือสร้างผลงานจริง เช่น ถังขยะอัจฉริยะ เครื่องวัดอุณหภูมิ ระบบรดน้ำต้นไม้อัตโนมัติ และหุ่นยนต์อัจฉริยะ "
            "ต่อยอดสู่สาย AI, IoT และนวัตกรรมยุคใหม่"
        ),
        "age_range": "ประถม - มัธยม และผู้ใหญ่ทั่วไป",
        "schedule": "สอบถามรอบเรียนได้ที่ผู้ดูแลระบบ",
        "poster_file": "course_microbit.jpg",
        "order": 2,
    },
    {
        "name": "Python Data Science",
        "description": (
            "OPEN NOW PYTHON DATA SCIENCE — Code the Future เรียนรู้ Python Programming, "
            "Internet of Things (IoT), AI & Automation, Data Analysis, Dashboard & Cloud "
            "ผ่าน Project-Based Learning ไม่มีพื้นฐานก็เรียนได้ ต่อยอดสาย AI และวิศวกรรมในอนาคต"
        ),
        "age_range": "ป.5 - มัธยมปลาย",
        "schedule": "อาทิตย์ 13:00-15:00 น.",
        "poster_file": "course_python_ds.png",
        "order": 3,
    },
    {
        "name": "เขียนโปรแกรมทำเกม Roblox",
        "description": (
            "เปิดคอร์สเรียนเขียนโปรแกรมทำ ROBLOX สร้างเกมสุดเจ๋งได้ด้วยตัวเอง! "
            "เรียนรู้พื้นฐานการเขียนโปรแกรมภาษา Lua ใช้งาน Roblox Studio สร้างโลกของตัวเอง "
            "เพิ่ม NPC ระบบแต้ม (Leaderstats) และร้านค้าในเกม เหมาะสำหรับทุกวัยทุกระดับ ไม่จำเป็นต้องมีพื้นฐาน"
        ),
        "age_range": "ทุกวัยทุกระดับ (ไม่ต้องมีพื้นฐาน)",
        "schedule": "สอบถามรอบเรียนได้ที่ผู้ดูแลระบบ",
        "poster_file": "course_roblox.jpg",
        "order": 4,
    },
    {
        "name": "AI Coding & Animation Class",
        "description": (
            "เรียนสนุก ได้ทักษะที่ใช้ได้จริง! พื้นฐานโค้ดดิ้งและ AI แบบง่าย ออกแบบตัวละครและฉากพร้อมใส่เอฟเฟกต์ "
            "ใช้ AI ช่วยเล่าเรื่อง (Storytelling) สร้างสรรค์ผลงาน Animation ของตัวเอง "
            "พร้อมนำเสนอผลงานและรับใบประกาศนียบัตร"
        ),
        "age_range": "ป.3 - ป.6",
        "schedule": "ทุกวันอาทิตย์ 10:00-12:00 น.",
        "poster_file": "course_ai_animation.jpg",
        "order": 5,
    },
    {
        "name": "Coding for Kids ด้วย ScratchJr",
        "description": (
            "มาเรียนรู้ไปด้วยกัน! เรียน Coding ผ่านเกมและการ์ตูนแสนสนุกด้วยโปรแกรม ScratchJr "
            "ฝึกความคิดสร้างสรรค์ พัฒนาทักษะการคิดอย่างเป็นระบบ เรียนรู้ผ่าน Visual Programming "
            "ปลอดภัย เข้าใจง่าย เหมาะสำหรับการเริ่มต้นสร้างอนาคตด้านโค้ดดิ้งของลูกน้อย"
        ),
        "age_range": "เด็ก 4-6 ปี",
        "schedule": "วันอาทิตย์ 13:00-15:00 น.",
        "poster_file": "course_scratchjr.png",
        "order": 6,
    },
]

LEVEL_STRUCTURE = [
    (Level.Category.BASIC, "L1.1"),
    (Level.Category.BASIC, "L1.2"),
    (Level.Category.BASIC, "L1.3"),
    (Level.Category.INTERMEDIATE, "L2.1"),
    (Level.Category.INTERMEDIATE, "L2.2"),
    (Level.Category.INTERMEDIATE, "L2.3"),
    (Level.Category.ADVANCED, "L3.1"),
    (Level.Category.ADVANCED, "L3.2"),
    (Level.Category.ADVANCED, "L3.3"),
]

PERIODS_PER_LEVEL = 12


class Command(BaseCommand):
    help = "สร้างข้อมูลตั้งต้น (คอร์ส/เลเวล/คาบเรียน) จากโปสเตอร์จริง 6 คอร์สของ EQ.Science Center"

    def add_arguments(self, parser):
        parser.add_argument(
            "--with-demo-users",
            action="store_true",
            help="สร้างบัญชีแอดมิน + นักเรียนตัวอย่างไว้ทดสอบระบบได้ทันที",
        )

    def handle(self, *args, **options):
        self.stdout.write("กำลังสร้างข้อมูลคอร์ส/เลเวล/คาบเรียน...")
        self._seed_courses()
        if options["with_demo_users"]:
            self._seed_demo_users()
        self.stdout.write(self.style.SUCCESS("\nSeed ข้อมูลเรียบร้อยแล้ว ✅"))

    @transaction.atomic
    def _seed_courses(self):
        fixtures_dir = os.path.join(settings.BASE_DIR, "lms", "fixtures", "posters")

        for data in COURSES_DATA:
            course, created = Course.objects.get_or_create(
                name=data["name"],
                defaults={
                    "description": data["description"],
                    "age_range": data["age_range"],
                    "schedule": data["schedule"],
                    "order": data["order"],
                    "is_active": True,
                },
            )

            if not course.poster:
                poster_path = os.path.join(fixtures_dir, data["poster_file"])
                if os.path.isfile(poster_path):
                    with open(poster_path, "rb") as f:
                        course.poster.save(data["poster_file"], File(f), save=True)

            status = "สร้างใหม่" if created else "มีอยู่แล้ว (ข้าม/เติมโปสเตอร์ถ้ายังไม่มี)"
            self.stdout.write(f"  • {course.name} — {status}")

            for order, (category, code) in enumerate(LEVEL_STRUCTURE, start=1):
                level, _ = Level.objects.get_or_create(
                    course=course,
                    code=code,
                    defaults={"category": category, "order": order},
                )
                for number in range(1, PERIODS_PER_LEVEL + 1):
                    Period.objects.get_or_create(
                        level=level,
                        number=number,
                        defaults={"title": f"คาบเรียนที่ {number}"},
                    )

    @transaction.atomic
    def _seed_demo_users(self):
        self.stdout.write("\nกำลังสร้างบัญชีตัวอย่างสำหรับทดสอบระบบ...")

        admin_user, created = User.objects.get_or_create(
            username="admin",
            defaults={"is_staff": True, "is_superuser": True, "first_name": "ผู้ดูแลระบบ"},
        )
        if created:
            admin_user.set_password("admin12345")
            admin_user.save()
            self.stdout.write(self.style.WARNING("  • สร้างบัญชีแอดมิน  → username: admin / password: admin12345"))
        else:
            self.stdout.write("  • บัญชีแอดมิน 'admin' มีอยู่แล้ว (ข้าม)")

        student_user, created = User.objects.get_or_create(
            username="student01",
            defaults={"first_name": "น้อง", "last_name": "ทดสอบ"},
        )
        if created:
            student_user.set_password("student12345")
            student_user.save()
            self.stdout.write(
                self.style.WARNING("  • สร้างบัญชีนักเรียน → username: student01 / password: student12345")
            )
        else:
            self.stdout.write("  • บัญชีนักเรียน 'student01' มีอยู่แล้ว (ข้าม)")

        profile, _ = StudentProfile.objects.get_or_create(
            user=student_user,
            defaults={"student_code": "EQ0001", "phone": "0800000000", "parent_name": "ผู้ปกครองทดสอบ"},
        )

        first_course = Course.objects.order_by("order", "name").first()
        if first_course:
            Enrollment.objects.get_or_create(
                student=profile,
                course=first_course,
                defaults={"status": Enrollment.Status.ACTIVE, "start_date": timezone.localdate()},
            )
            first_level = first_course.levels.order_by("order", "code").first()
            if first_level:
                access, _ = CourseLevelAccess.objects.get_or_create(student=profile, level=first_level)
                if not access.unlocked:
                    access.unlock(by_user=admin_user)
                self.stdout.write(
                    f"  • ปลดล็อกเลเวล {first_level.code} ของคอร์ส '{first_course.name}' ให้ student01 แล้ว"
                )
