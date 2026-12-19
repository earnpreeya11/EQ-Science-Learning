# ระบบคอร์สเรียน EQ.Science Center

ระบบบริหารจัดการการเรียนการสอนออนไลน์ (LMS) สำหรับ EQ.Science Center จ.ระยอง
พัฒนาด้วย Django + SQLite (ตั้งค่าน้อยที่สุด รันได้ทันทีแบบ local-first) พร้อมตัวเลือกซิงก์ข้อมูลไป Google Sheets และเก็บไฟล์อัปโหลดบน Google Drive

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

## Deploy แบบฟรีบน PythonAnywhere

ใช้แผนฟรีของ PythonAnywhere ร่วมกับ SQLite และพื้นที่ไฟล์ของบัญชีได้ โดยไม่ต้องสมัครฐานข้อมูล
หรือ storage ภายนอก ตั้ง `DJANGO_SQLITE_PATH` และ `DJANGO_MEDIA_ROOT` ให้ชี้ไปยังโฟลเดอร์
ข้อมูลนอกโฟลเดอร์โค้ด เพื่อให้ฐานข้อมูลนักเรียนและไฟล์อัปโหลดไม่หายเมื่ออัปเดตโค้ด
อย่าตั้ง `DATABASE_URL` สำหรับวิธีนี้

ใน Bash console เปิด virtualenv และเข้าโฟลเดอร์ที่มี `manage.py`:

```bash
workon eqlms
cd ~/eq_science_lms
mkdir -p ~/eq_science_data/media
export DJANGO_SQLITE_PATH="$HOME/eq_science_data/db.sqlite3"
export DJANGO_MEDIA_ROOT="$HOME/eq_science_data/media"
python manage.py migrate
python manage.py seed_courses
python manage.py createsuperuser
python manage.py collectstatic --noinput
```

ตั้งค่า environment variables ชุดเดียวกันในไฟล์ WSGI ของ PythonAnywhere ด้วย แล้วไปที่แท็บ
**Web** กด **Reload** ดูขั้นตอนสมัคร อัปโหลดไฟล์ ตั้งค่า WSGI และสำรองข้อมูลใน
[DEPLOY_TEMPORARY.md](./DEPLOY_TEMPORARY.md)

ไม่แนะนำ Vercel สำหรับการ deploy แบบฟรีเท่านั้น เพราะระบบไฟล์ของ Vercel ไม่ถาวรและต้องต่อ
ฐานข้อมูลกับ file storage ภายนอกแยกต่างหาก ให้ใช้ PythonAnywhere ตามคู่มือข้างต้นแทน
แผนฟรีของผู้ให้บริการมีข้อจำกัดและเงื่อนไขซึ่งอาจเปลี่ยนแปลงได้ ควรสำรองฐานข้อมูลและไฟล์
อัปโหลดด้วยตนเองเป็นประจำ

## เชื่อมต่อ Google Sheets และ Google Drive (ตัวเลือก)

ฐานข้อมูล Django ยังคงเป็นแหล่งข้อมูลหลัก เพราะระบบล็อกอิน สิทธิ์ และการบันทึกการเรียนต้องใช้ฐานข้อมูลเชิงสัมพันธ์ เมื่อกำหนดค่า Google Sheets ระบบจะซิงก์ข้อมูล `User` (ไม่รวมรหัสผ่าน), `Course`, `Level`, `Period`, `StudentProfile` (ไม่ส่งเลขประจำตัวประชาชน), `Enrollment`, `CourseLevelAccess` และ `LearningSession` ไปยังแท็บแยกตามชื่อโมเดล โดยการบันทึก/ลบข้อมูลจะซิงก์หลัง transaction สำเร็จ

ไฟล์โปสเตอร์ รูปนักเรียน และเอกสารประกอบจะถูกเก็บเป็นไฟล์ส่วนตัวในโฟลเดอร์ Google Drive เมื่อกำหนดค่า Drive Sheet จะเก็บ URL ผ่านเว็บสำหรับไฟล์เหล่านี้ การดาวน์โหลดจะตรวจสิทธิ์เดิมก่อนส่งไฟล์ ไม่ได้เปิดแชร์ไฟล์เป็นสาธารณะ

1. สร้าง Google Cloud service account แล้วเปิดใช้ **Google Sheets API** และ **Google Drive API**
2. ดาวน์โหลด service-account JSON เก็บไว้นอก repository และแชร์ Spreadsheet ให้ email ของ service account เป็น Editor
3. สร้างโฟลเดอร์สำหรับไฟล์อัปโหลดใน **Shared Drive** แล้วให้ service account มีสิทธิ์เพิ่ม/แก้ไขไฟล์ (service account ไม่มีพื้นที่ My Drive ของผู้ใช้ทั่วไป)
4. ติดตั้ง dependencies ที่เพิ่มไว้ใน `requirements.txt` แล้วกำหนด environment variables ต่อไปนี้ก่อนเริ่ม Django:

   | ตัวแปร | ใช้ทำอะไร |
   |---|---|
   | `GOOGLE_SERVICE_ACCOUNT_FILE` | path ไปยังไฟล์ service-account JSON |
   | `GOOGLE_SHEETS_SPREADSHEET_ID` | ID ของ Spreadsheet; เปิดใช้งานการซิงก์ข้อมูล |
   | `GOOGLE_DRIVE_FOLDER_ID` | ID ของโฟลเดอร์ Drive; เปิดใช้งานการเก็บไฟล์บน Drive |
   | `SITE_BASE_URL` | URL หลักของเว็บ เช่น `https://lms.example.com`; ทำให้ลิงก์ไฟล์ใน Sheet เปิดได้โดยตรง |

   ตั้งค่า `GOOGLE_SHEETS_SPREADSHEET_ID` และ `GOOGLE_DRIVE_FOLDER_ID` แยกกันได้ หากเลือกเปิดใช้ Drive ให้เตรียมฐานข้อมูลและข้อมูลสำรองก่อน เพราะไฟล์ใหม่จะถูกบันทึกบน Drive แทนพื้นที่ MEDIA/S3 เดิม
   ตั้ง `SITE_BASE_URL` เป็น URL สาธารณะของเว็บเมื่อใช้ลิงก์ไฟล์จาก Sheet เช่น `https://lms.example.com` (ไม่ต้องมี `/` ปิดท้าย)

5. หากมีไฟล์เดิมอยู่ใน `MEDIA_ROOT` ให้รัน `python manage.py migrate_media_to_google_drive` เพื่อย้ายไฟล์ไป Drive (ระบบยังอ่านไฟล์เดิมจาก MEDIA ได้จนกว่าจะย้ายสำเร็จ)
6. รัน `python manage.py sync_google_sheets` เพื่อสร้าง/อัปเดตแท็บและนำเข้าข้อมูลที่มีอยู่แล้ว การแก้ไข/อัปโหลดครั้งต่อไปจะซิงก์อัตโนมัติหลังบันทึกข้อมูลใน Django สำเร็จ

ห้าม commit หรือส่งไฟล์ service-account JSON ในแชต/ระบบควบคุมเวอร์ชัน จำกัดสิทธิ์ Spreadsheet และ Drive ตามนโยบายข้อมูลนักเรียนขององค์กร หากการซิงก์ล้มเหลว ระบบจะแจ้ง error ใน application log; แก้การตั้งค่า/การอนุญาต แล้วสั่ง `sync_google_sheets` เพื่อซิงก์ข้อมูลใหม่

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

- **Course** → **Level** (Basic / Intermediate / Advanced / Double Advanced) → **Period** (คาบ 1-12; รูปแบบ Online / Onsite / ลา (Video))
- **StudentProfile** ต่อยอดจาก `auth.User` ตั้ง Username/Password และกรอกข้อมูลนักเรียนได้จากหน้า User ใน Django Admin
  โดยช่องกรอกเลขประจำตัวประชาชน 13 หลักไม่บังคับกรอก และข้อมูลดังกล่าวจะไม่ถูกส่งออกไป Google Sheets
- **Enrollment**: สถานะ Active / Hold (บันทึก Start-End และจำกัดไม่เกิน 62 วัน/2 เดือนอัตโนมัติผ่าน `clean()`) / Drop / Success; ถ้ามีคอร์สใดเป็น Drop หรือ Success บัญชีนักเรียนจะล็อกอินไม่ได้
- **CourseLevelAccess**: ปลดล็อกเลเวลรายบุคคล — จัดการได้ทั้งจากหน้า **"จัดการสิทธิ์"** (ในระบบ ใช้ติ๊กเลือกง่ายๆ)
  และจาก Django Admin (inline ในหน้านักเรียน หรือ bulk action "ปลดล็อกเลเวลที่เลือก")
- **LearningSession**: บันทึกทุกครั้งที่เข้าเรียน
  - `start_datetime` ประทับอัตโนมัติทันทีที่เริ่ม
  - `stop_datetime` ประทับเมื่อเรียนจบ **หรือ** เมื่อปิดหน้าจอกลางคัน
  - `status`: `NotSuccess` (ยังเรียนไม่จบ) / `Success` (เรียนจบคาบ)
- หน้า **บันทึกการเข้าเรียน** ใน Django Admin แสดงรายการของวันนี้ ค้นหานักเรียน/คอร์ส กรองสถานะและวันที่
  พร้อมอัปเดตข้อมูลจาก `LearningSession` ทุก 10 วินาที และแจ้งเตือนเมื่อพบรายการเข้าเรียนใหม่
  สถานะจะแสดงเฉพาะ session ที่ระบบบันทึกจริง; ยังไม่สร้างรายการ "รอเข้าเรียน" เพราะระบบไม่มีตารางนัดหมายรายคาบ

นักเรียนดูไฟล์คาบเรียนที่แอดมินแนบไว้ และกดเริ่ม/จบคาบเพื่อบันทึกสถานะ ไม่มีลิงก์คาบเรียนบนหน้าบ้าน
เมื่อออกจากหน้าคาบก่อนจบ ระบบบันทึกเวลา Stop และคงสถานะ `NotSuccess`

---

## 4. ฟอนต์ภาษาไทยใน PDF (สำคัญ — อ่านก่อนใช้ปุ่ม "Print PDF")

ปุ่ม **Print PDF** ในรายงาน 3.2 และประวัติการเรียนรายบุคคลใช้ไลบรารี `xhtml2pdf` ซึ่งฟอนต์มาตรฐาน Helvetica ไม่รองรับภาษาไทย
โปรเจกต์จึงเตรียมฟอนต์ Sarabun และตั้งค่าให้ฝังฟอนต์ใน PDF แล้ว

ไฟล์ `Sarabun-Regular.ttf` และ `Sarabun-Bold.ttf` มีอยู่แล้วใน `static/fonts/` ของโปรเจกต์
เมื่อ deploy ให้รัน `python manage.py collectstatic --noinput` และตั้งค่า Static files ของโฮสต์
ให้ชี้ไปยัง `staticfiles/` จากนั้นทดสอบปุ่ม Print PDF บนระบบจริง โค้ดฝังฟอนต์ไว้ใน
`lms/templates/lms/staff/report_3_2_pdf.html` และ `_pdf_link_callback` ใน `lms/views.py`

ถ้าฟอนต์ไม่ถูกพบ ระบบจะ fallback ไปที่ Helvetica ซึ่งอาจแสดงภาษาไทยไม่ถูกต้อง

---

## 5. Dependencies

- `Django` — เว็บเฟรมเวิร์กหลัก
- `Pillow` — จัดการรูปภาพ (จำเป็นสำหรับ `ImageField`)
- `xhtml2pdf` — สร้างไฟล์ PDF จาก HTML (ใช้กับปุ่ม Print PDF ในรายงาน 3.2)

## 6. หมายเหตุอื่นๆ

- `DEBUG = True` เป็นค่าเริ่มต้น (เหมาะกับการรันในเครื่อง/เดโม) — ก่อนใช้งานจริงให้ตั้ง
  `DJANGO_DEBUG=False`, เปลี่ยน `DJANGO_SECRET_KEY`, และกำหนด `DJANGO_ALLOWED_HOSTS` ผ่าน environment variable
- คาบเรียน (Period) ที่สร้างจาก `seed_courses` ยังไม่มีไฟล์คาบเรียน —
  สามารถแนบไฟล์และเลือกรูปแบบการเรียนได้จากเมนูจัดการไฟล์คาบเรียน
- ชื่อคาบเรียน 1-12 ที่ seed มาให้เป็นชื่อ placeholder ("คาบเรียนที่ 1" ฯลฯ) เนื่องจากโปสเตอร์ต้นฉบับไม่มี
  รายละเอียดหลักสูตรรายคาบ — แก้ไขชื่อ/เนื้อหาแต่ละคาบได้จากหลังบ้าน
- เจ้าหน้าที่แก้ไขหัวข้อ รายละเอียด รูปแบบการเรียน และอัปโหลดไฟล์รายคาบได้ที่เมนู
  **จัดการไฟล์คาบเรียน** โดยเลือกคอร์สและเลเวลที่ต้องการ
"# EQ-Science-Learning" 
