import lms.models
from django.db import migrations, models


COURSES = [
    (1, "Coding Animation/Game ป.1-ป.6"),
    (2, "Coding Animation อ.3-ป.2"),
    (3, "การเขียนโปรแกรมภาษาไพธอน (Python Data Science)"),
    (4, "การเขียนโปรแกรมภาษาไพธอน (Python+AI)"),
    (5, "การพัฒนาโครงงานอัจฉริยะด้วย Smart IOT"),
    (6, "การพัฒนาโครงงานด้วย Microbit"),
    (7, "การเขียนโปรแกรมพื้นฐานด้วยภาษา C"),
    (8, "การพัฒนางานนวัตกรรมพื้นฐาน Innovation"),
    (9, "การเขียนโปรแกรมด้วย Uno-R4+C Programming"),
    (10, "การติวเข้มสอบเตรียมวิศวะ"),
    (11, "การสร้าง Mobile Appl สำหรับ 'IOS'  & 'Android'"),
    (12, "การสร้าง Web ด้วย html, css"),
    (13, "การสร้างเกม Gen Ai 3D game"),
    (14, "การ์ตูนเรื่องสั้น Comic Strip"),
    (15, "การตัดต่อวิดีโอด้วยโปรแกรม Premiere Pro"),
    (16, "การสร้างเกม 2D&3D ด้วยโปรแกรม Construct 3"),
    (17, "การเขียนโปรแกรม ควบคุมอากาศยานไร้คนขับ (โดรน)"),
    (18, "Roblox For Creator"),
    (19, "ติวสอบวิชาคอมพิวเตอร์"),
    (20, "คอมพิวเตอร์เบื้องต้นสำหรับการทำงาน"),
    (21, "Roblox camp"),
    (22, "Mini Web Bootcamp"),
    (23, "การใช้โปรแกรม Excel ในสำนักงาน(บุคคลทั่วไป)"),
    (24, "การใช้งานคอมพิวเตอร์เบื้องต้น"),
    (25, "การขายสินค้าออนไลน์ผ่านการไลฟ์สด (บุคคลทั่วไป)"),
    (26, "การสร้างคอนเทนต์และการสตรีมเกม (บุคคลทั่วไป)"),
]

LEGACY_SLUGS = {
    1: ("ai-coding-animation-class",),
    2: ("coding-for-kids-scratchjr",),
    3: ("python-data-science",),
    5: ("iot-c",),
    6: ("microbit",),
    18: ("roblox",),
    20: ("course",),
}


def populate_course_catalog(apps, schema_editor):
    Course = apps.get_model("lms", "Course")

    for number, name in COURSES:
        course = None
        for slug in LEGACY_SLUGS.get(number, ()):
            course = Course.objects.filter(slug=slug).first()
            if course:
                break
        if course is None:
            course = Course.objects.filter(name=name).first()

        if course:
            course.course_number = number
            course.name = name
            course.order = number
            course.save(update_fields=["course_number", "name", "order"])
            continue

        slug = f"course-{number}"
        suffix = 1
        while Course.objects.filter(slug=slug).exists():
            slug = f"course-{number}-{suffix}"
            suffix += 1
        Course.objects.create(
            course_number=number,
            name=name,
            slug=slug,
            description="",
            age_range="",
            schedule="",
            is_active=False,
            order=number,
        )

    next_number = 27
    for course in Course.objects.filter(course_number__isnull=True).order_by("order", "name"):
        course.course_number = next_number
        course.order = next_number
        course.save(update_fields=["course_number", "order"])
        next_number += 1


class Migration(migrations.Migration):

    dependencies = [
        ("lms", "0002_alter_course_options_alter_courselevelaccess_options_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="course",
            name="course_number",
            field=models.PositiveIntegerField(blank=True, null=True, unique=True, verbose_name="เลขหลักสูตร"),
        ),
        migrations.RunPython(populate_course_catalog, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="course",
            name="course_number",
            field=models.PositiveIntegerField(
                default=lms.models.next_course_number,
                unique=True,
                verbose_name="เลขหลักสูตร",
            ),
        ),
        migrations.RemoveField(
            model_name="course",
            name="order",
        ),
        migrations.RemoveField(
            model_name="level",
            name="order",
        ),
        migrations.AlterModelOptions(
            name="course",
            options={
                "ordering": ["course_number", "name"],
                "verbose_name": "คอร์สเรียน",
                "verbose_name_plural": "1. คอร์สเรียน & เลเวล",
            },
        ),
        migrations.AlterModelOptions(
            name="level",
            options={
                "ordering": ["course", "code"],
                "verbose_name": "เลเวล",
                "verbose_name_plural": "1. คอร์สเรียน & เลเวล (Levels)",
            },
        ),
    ]
