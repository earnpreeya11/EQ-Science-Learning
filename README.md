# ระบบคอร์สเรียน EQ.Science Center

ระบบบริหารจัดการการเรียนการสอนออนไลน์ (LMS) สำหรับ EQ.Science Center จ.ระยอง
พัฒนาด้วย Django + SQLite (ตั้งค่าน้อยที่สุด รันได้ทันทีแบบ local-first)

โทนสี: น้ำเงินเข้ม `#0f172a` + ฟ้าอมเขียว `#0ea5e9` · ภาษา: ไทย (`th`) · โซนเวลา: `Asia/Bangkok`

---

## 1. วิธีติดตั้งและรัน

```bash
# 1) สร้าง virtual environment (แนะนำ)
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate

# 2) ติดตั้ง dependency
pip install -r requirements.txt

# 3) สร้างฐานข้อมูล (SQLite — ไม่ต้องตั้งค่าอะไรเพิ่ม)
python manage.py makemigrations lms
python manage.py migrate

# 4) สร้างข้อมูลตั้งต้นจากโปสเตอร์ทั้ง 6 คอร์ส (Course/Level/Period)
python manage.py seed_courses

#    หรือถ้าต้องการบัญชีแอดมิน+นักเรียนตัวอย่างไว้ทดสอบทันที:
python manage.py seed_courses --with-demo-users

# 5) (ถ้าไม่ได้ใช้ --with-demo-users) สร้างบัญชีแอดมินของตัวเอง
python manage.py createsuperuser

# 6) รันเซิร์ฟเวอร์
python manage.py runserver
```

เปิดเบราว์เซอร์ไปที่ `http://127.0.0.1:8000/`
หลังบ้าน Django Admin เต็มรูปแบบอยู่ที่ `http://127.0.0.1:8000/admin/`

## Deploy บน Vercel

Vercel เรียก Django ผ่าน `eq_science_lms/wsgi.py` โดยตรง ส่วน SQLite ใช้สำหรับ local development เท่านั้น
ก่อน deploy ให้เพิ่ม PostgreSQL database (เช่น Neon) แล้วตั้งค่า `DATABASE_URL` ใน Vercel Project Settings
แอปจะหยุดพร้อมข้อความแจ้งเตือนหากรันบน Vercel โดยไม่ได้ตั้งค่านี้ เพื่อป้องกันข้อมูลหายจาก filesystem ชั่วคราว

ตั้งค่า environment variables สำหรับ production ใน Vercel ด้วย:

- `DATABASE_URL` — connection URL ของ PostgreSQL
- `DJANGO_SECRET_KEY` — secret key ที่สุ่มและไม่ซ้ำ
- `DJANGO_DEBUG` — `False`
- `DJANGO_ALLOWED_HOSTS` — hostname ของ Vercel project และ custom domain (คั่นด้วย comma)
- `DJANGO_CSRF_TRUSTED_ORIGINS` — URL แบบ `https://` ของ hostname เหล่านั้น (คั่นด้วย comma)

หลังตั้งค่า `DATABASE_URL` แล้ว ให้รัน `python manage.py migrate` กับฐานข้อมูล production ก่อนเปิดใช้งาน

> **⚠️ หมายเหตุสำคัญ:** โค้ดทั้งหมดเขียนด้วยมือในสภาพแวดล้อมที่ไม่มีอินเทอร์เน็ต/ไม่สามารถติดตั้ง
> Django ได้จริง จึงตรวจสอบได้แค่ความถูกต้องของไวยากรณ์ Python (`py_compile`) และตรวจทาน
> ความสอดคล้องของชื่อฟิลด์/URL/เทมเพลตด้วยมืออย่างละเอียด **แต่ยังไม่เคยรัน `runserver` จริง**
> กรุณารันตามขั้นตอนข้างต้นแล้วทดสอบอีกครั้ง หากเจอ error ส่งข้อความกลับมาได้เลย จะแก้ไขให้ทันที

### บัญชีทดสอบ (ถ้าใช้ `--with-demo-users`)

| บทบาท    | Username     | Password        |
|----------|--------------|-----------------|
| แอดมิน   | `admin`      | `admin12345`    |
| นักเรียน | `student01`  | `student12345`  |

บัญชี `student01` จะถูกลงทะเบียน (Active) ในคอร์สแรก และปลดล็อกเลเวล L1.1 ให้อัตโนมัติ
เพื่อให้ทดสอบระบบดูวิดีโอ/ติดตามเวลาเรียนได้ทันที — **ควรลบหรือเปลี่ยนรหัสผ่านก่อนใช้งานจริง**

---

## 2. โครงสร้างโปรเจกต์

```
eq_science_lms/
├── manage.py
├── requirements.txt
├── eq_science_lms/          ← settings, urls (โปรเจกต์)
├── lms/                     ← แอปหลัก
│   ├── models.py            Course, Level, Period, StudentProfile,
│   │                        Enrollment, CourseLevelAccess, LearningSession
│   ├── admin.py             หลังบ้าน Django Admin (Full Control)
│   ├── views.py / urls.py   หน้าเว็บ + API ติดตามวิดีโอ
│   ├── forms.py             ฟอร์มล็อกอิน + ฟิลเตอร์รายงาน
│   ├── permissions.py       ตรวจสิทธิ์แอดมิน/สิทธิ์เข้าเลเวล
│   ├── templatetags/        ฟิลเตอร์ template (วันที่ไทย, badge สี ฯลฯ)
│   ├── management/commands/seed_courses.py
│   ├── fixtures/posters/    ไฟล์โปสเตอร์จริง 6 คอร์ส (ใช้โดย seed_courses)
│   └── templates/lms/       หน้าบ้าน + หลังบ้าน (staff/)
├── static/lms/               CSS/JS (ธีม Navy/Teal)
└── media/                     ไฟล์อัปโหลด (โปสเตอร์ นักเรียน ไฟล์ประกอบการสอน)
```

---

## 3. โครงสร้างฐานข้อมูลโดยสรุป

- **Course** → **Level** (Basic L1.1-L1.3 / Intermediate L2.1-L2.3 / Advanced L3.1-L3.3) → **Period** (คาบ 1-12)
- **StudentProfile** ต่อยอดจาก `auth.User` (ตั้ง Username/Password ได้จากหน้า User ใน Django Admin โดยตรง — มีฟอร์ม
  ข้อมูลนักเรียนฝังอยู่ในหน้าเดียวกัน)
- **Enrollment**: สถานะ Active / Hold (บันทึก Start-End และจำกัดไม่เกิน 62 วัน/2 เดือนอัตโนมัติผ่าน `clean()`) / Drop
- **CourseLevelAccess**: ปลดล็อกเลเวลรายบุคคล — จัดการได้ทั้งจากหน้า **"จัดการสิทธิ์"** (ในระบบ ใช้ติ๊กเลือกง่ายๆ)
  และจาก Django Admin (inline ในหน้านักเรียน หรือ bulk action "ปลดล็อกเลเวลที่เลือก")
- **LearningSession**: บันทึกทุกครั้งที่เข้าดูวิดีโอ
  - `start_datetime` ประทับอัตโนมัติทันทีที่เริ่ม
  - `stop_datetime` ประทับเมื่อเรียนจบ **หรือ** เมื่อปิดหน้าจอกลางคัน
  - `hold_datetime` ค่าเริ่มต้น `None` — จะถูกประทับคู่กับ `stop_datetime` **เฉพาะกรณีปิดหน้าจอก่อนเรียนจบ**
  - `status`: `Success` (เรียนจบคาบ) / `OnProcess` (กำลังเรียน หรือถูกขัดจังหวะ)

หน้าเล่นวิดีโอ (`period_player.html`) **ไม่แสดงตัวเลขนับเวลา/นับถอยหลังใดๆ** — มีเพียงแถบความคืบหน้า (progress bar)
และใช้ `navigator.sendBeacon()` ดักจับการปิด/สลับแท็บ เพื่อให้ Stamp เวลาได้แน่นอนแม้หน้าเว็บกำลังถูกปิด

---

## 4. ฟอนต์ภาษาไทยใน PDF (สำคัญ — อ่านก่อนใช้ปุ่ม "Print PDF")

ปุ่ม **Print PDF** ในรายงาน 3.2 ใช้ไลบรารี `xhtml2pdf` ซึ่ง**ฟอนต์มาตรฐานของ PDF (Helvetica) ไม่รองรับ
ภาษาไทย** หากไม่เพิ่มฟอนต์เอง ตัวหนังสือไทยในไฟล์ PDF อาจไม่แสดงผล (ช่องว่าง/กล่องเปล่า) แม้ตัวเลข/วันที่
จะยังแสดงได้ปกติ

**วิธีแก้ (ทำครั้งเดียว ใช้เวลา 2 นาที):**

1. ดาวน์โหลดฟอนต์ Sarabun ฟรีจาก Google Fonts: https://fonts.google.com/specimen/Sarabun
2. แตกไฟล์ แล้วคัดลอกไฟล์ 2 ไฟล์นี้ไปไว้ที่โฟลเดอร์ `static/fonts/` ของโปรเจกต์:
   - `Sarabun-Regular.ttf`
   - `Sarabun-Bold.ttf`
3. รัน `python manage.py collectstatic` (ถ้า `DEBUG=True` ไม่จำเป็นต้องรันก็ใช้ได้เลย)
4. กดปุ่ม Print PDF อีกครั้ง — ระบบจะฝังฟอนต์นี้ลงใน PDF ให้อัตโนมัติ (โค้ดเชื่อมไว้ให้แล้วใน
   `lms/templates/lms/staff/report_3_2_pdf.html` และฟังก์ชัน `_pdf_link_callback` ใน `views.py`)

ถ้ายังไม่ได้เพิ่มไฟล์ฟอนต์ ระบบจะไม่ error แต่จะ fallback ไปที่ Helvetica (ภาษาไทยอาจไม่ขึ้น)

---

## 5. Dependencies

- `Django` — เว็บเฟรมเวิร์กหลัก
- `Pillow` — จัดการรูปภาพ (จำเป็นสำหรับ `ImageField`)
- `xhtml2pdf` — สร้างไฟล์ PDF จาก HTML (ใช้กับปุ่ม Print PDF ในรายงาน 3.2)

## 6. หมายเหตุอื่นๆ

- `DEBUG = True` เป็นค่าเริ่มต้น (เหมาะกับการรันในเครื่อง/เดโม) — ก่อนใช้งานจริงให้ตั้ง
  `DJANGO_DEBUG=False`, เปลี่ยน `DJANGO_SECRET_KEY`, และกำหนด `DJANGO_ALLOWED_HOSTS` ผ่าน environment variable
- คาบเรียน (Period) ที่สร้างจาก `seed_courses` ยังไม่มี Video URL จริง (โปสเตอร์ต้นฉบับไม่มีลิงก์วิดีโอ) —
  เข้าไปเพิ่มได้ที่ Django Admin > Period หรือ inline ในหน้า Level
- ชื่อคาบเรียน 1-12 ที่ seed มาให้เป็นชื่อ placeholder ("คาบเรียนที่ 1" ฯลฯ) เนื่องจากโปสเตอร์ต้นฉบับไม่มี
  รายละเอียดหลักสูตรรายคาบ — แก้ไขชื่อ/เนื้อหาแต่ละคาบได้จากหลังบ้าน
"# EQ-Science-Learning" 
