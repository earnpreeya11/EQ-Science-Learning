# วิธีเปิดใช้งานระบบ EQ.Science Center ให้คนอื่นเข้าใช้แบบชั่วคราว

เลือกใช้ได้ 3 วิธี ตามสถานการณ์ (ทุกวิธีใช้ฐานข้อมูล SQLite เดิม ไม่ต้องติดตั้งอะไรเพิ่มในโปรเจกต์)

| วิธี | เหมาะกับ | ต้องเปิดคอมค้างไว้ | ลิงก์ที่ได้ | เวลาตั้งค่า |
|---|---|---|---|---|
| **A. ใช้ในวงเครือข่ายเดียวกัน (LAN/Wi-Fi ที่ศูนย์)** | นักเรียนใช้ที่ศูนย์ / สาธิตในห้องเรียน | ใช่ | `http://192.168.x.x:8000` | 2 นาที |
| **B. ลิงก์ชั่วคราวทางอินเทอร์เน็ต (Cloudflare Tunnel)** | ให้ครู/เพื่อน/กรรมการเปิดดูจากที่บ้าน | ใช่ | `https://xxxx.trycloudflare.com` (เปลี่ยนทุกครั้งที่รัน) | 5 นาที |
| **C. ฝากบนเว็บฟรี (PythonAnywhere)** | ให้ใช้ได้ต่อเนื่องโดยไม่ต้องเปิดคอม | ไม่ | `https://ชื่อคุณ.pythonanywhere.com` (คงที่) | 30–45 นาที |

> ⚠️ **ก่อนเปิดให้คนอื่นเข้า (ทุกวิธี) ต้องทำ 3 อย่างนี้ก่อน**
> 1. **เปลี่ยนรหัสผ่านบัญชีตัวอย่าง** `admin / admin12345` และ `student01 / student12345` (รหัสเหล่านี้ถูกเขียนไว้ในคู่มือ ใครก็เดาได้)
>    → `python manage.py changepassword admin` (หรือเปลี่ยนใน Django Admin → ผู้ใช้)
> 2. สร้างบัญชีนักเรียนจริงใน Django Admin แล้วลบ/ปิดใช้งาน `student01`
> 3. สำรองไฟล์ `db.sqlite3` และโฟลเดอร์ `media/` ไว้เสมอ (ข้อมูลทั้งหมดของระบบอยู่ในสองที่นี้)

---

## วิธี A — ใช้ในเครือข่ายเดียวกัน (LAN)

1. เปิด Terminal ที่โฟลเดอร์โปรเจกต์ (`D:\eq_science_lms\eq_science_lms>`) แล้ว activate venv ให้มี `(venv)` นำหน้า
2. หา IP ของเครื่อง: พิมพ์ `ipconfig` แล้วดูบรรทัด **IPv4 Address** เช่น `192.168.1.45`
3. รันเซิร์ฟเวอร์แบบเปิดให้เครื่องอื่นเข้าได้:
   ```
   python manage.py runserver 0.0.0.0:8000
   ```
4. ถ้า Windows ขึ้นหน้าต่าง Firewall ถามเกี่ยวกับ Python → กด **Allow access** (ติ๊ก Private networks)
5. เครื่องอื่นที่ต่อ Wi-Fi เดียวกัน เปิดเบราว์เซอร์ไปที่ `http://192.168.1.45:8000` (ใส่ IP ของคุณ)

ข้อจำกัด: เครื่องที่รันต้องเปิดอยู่ตลอด และต้องอยู่เครือข่ายเดียวกัน

---

## วิธี B — ลิงก์ชั่วคราวทางอินเทอร์เน็ต (Cloudflare Quick Tunnel)

ไม่ต้องสมัครสมาชิก ไม่ต้องตั้งค่า Router ได้ลิงก์ `https://` ให้คนทั่วโลกเปิดได้ทันที

1. ติดตั้งตัวสร้างอุโมงค์ (ทำครั้งเดียว) — เปิด Terminal ใหม่ (หน้าต่างที่ 2) แล้วพิมพ์:
   ```
   winget install --id Cloudflare.cloudflared
   ```
   (หรือดาวน์โหลด `cloudflared-windows-amd64.exe` จากหน้า Releases ของ cloudflare/cloudflared บน GitHub)
2. **หน้าต่างที่ 1** — รันเว็บตามปกติ:
   ```
   python manage.py runserver
   ```
3. **หน้าต่างที่ 2** — เปิดอุโมงค์ชี้ไปที่เว็บของเรา:
   ```
   cloudflared tunnel --url http://localhost:8000
   ```
4. รอสักครู่ จะมีข้อความกรอบๆ แสดงลิงก์ เช่น `https://random-words-1234.trycloudflare.com` — **คัดลอกลิงก์นี้ส่งให้คนที่ต้องการให้เข้า**
5. เลิกใช้งาน: กด `Ctrl+C` ทั้ง 2 หน้าต่าง (ลิงก์จะใช้ไม่ได้ทันที)

หมายเหตุ:
- ต้องใช้ไฟล์ `eq_science_lms/settings.py` ตัวใหม่ในชุดอัปเดต (มีการตั้งค่า `CSRF_TRUSTED_ORIGINS` ให้รองรับโดเมน `trycloudflare.com`) ไม่เช่นนั้นกดล็อกอินแล้วจะขึ้น **403 CSRF**
- ลิงก์เปลี่ยนใหม่ทุกครั้งที่รัน และ Cloudflare ระบุว่า Quick Tunnel ใช้เพื่อทดสอบ/ชั่วคราวเท่านั้น
- ระบบยังเป็นโหมด `DEBUG=True` (เหมาะกับชั่วคราว) — อย่าใช้วิธีนี้เป็นเว็บจริงระยะยาว

---

## วิธี C — ฝากบน PythonAnywhere (ฟรี ไม่ต้องเปิดคอม)

### 1) เตรียมไฟล์โปรเจกต์
1. คัดลอกโฟลเดอร์โปรเจกต์ (`D:\eq_science_lms\eq_science_lms`) ไปไว้ที่ใหม่ เช่น `D:\deploy\eq_science_lms`
2. ในโฟลเดอร์ที่คัดลอก **ลบ** `venv` (ถ้ามี), `db.sqlite3`, และโฟลเดอร์ `__pycache__` ทิ้ง
   **อย่าลบ** `static\fonts\` (ไฟล์ Sarabun) และ `lms\fixtures\posters\`
3. บีบอัดเป็น `eq_science_lms.zip` (คลิกขวา → Compress to ZIP file) — ให้ไฟล์ `manage.py` อยู่ระดับบนสุดของ zip

### 2) สมัครและอัปโหลด
1. สมัครบัญชีฟรี (Beginner) ที่ <https://www.pythonanywhere.com> จะได้ที่อยู่ `ชื่อคุณ.pythonanywhere.com`
2. แท็บ **Files** → อัปโหลด `eq_science_lms.zip`
3. แท็บ **Consoles** → เปิด **Bash** แล้วรัน (แทน `ชื่อคุณ` ด้วย username จริง):
   ```bash
   mkdir -p ~/eq_science_lms && cd ~/eq_science_lms
   unzip -o ~/eq_science_lms.zip
   ls          # ต้องเห็น manage.py, lms, eq_science_lms, requirements.txt
   ```

### 3) ติดตั้งไลบรารี
```bash
mkvirtualenv eqlms --python=python3.12     # ถ้าไม่มี 3.12 ให้เลือกเวอร์ชัน 3.11–3.13 ที่ระบบมี
pip install -r requirements.txt
```
(ถ้าขึ้นว่าพื้นที่ดิสก์ไม่พอ ให้ติดตั้งเฉพาะ `pip install "Django>=5.0,<6.0" Pillow` ไปก่อน — ระบบทำงานได้ปกติ ยกเว้นปุ่ม Print PDF)

### 4) สร้างฐานข้อมูลและข้อมูลตั้งต้น
```bash
python manage.py migrate
python manage.py seed_courses            # สร้าง 6 คอร์ส + เลเวล + คาบเรียน
python manage.py createsuperuser         # สร้างบัญชีแอดมินจริง (ตั้งรหัสผ่านเอง)
python manage.py collectstatic --noinput
```

### 5) สร้างเว็บแอป
1. แท็บ **Web** → **Add a new web app** → **Manual configuration** → เลือก Python เวอร์ชันเดียวกับข้อ 3
2. ช่อง **Virtualenv** ใส่ `/home/ชื่อคุณ/.virtualenvs/eqlms`
3. ช่อง **Source code** ใส่ `/home/ชื่อคุณ/eq_science_lms`
4. คลิกลิงก์ **WSGI configuration file** แล้ว**ลบเนื้อหาเดิมทั้งหมด** วางโค้ดนี้แทน:
   ```python
   import os, sys

   path = "/home/ชื่อคุณ/eq_science_lms"
   if path not in sys.path:
       sys.path.insert(0, path)

   os.environ["DJANGO_SETTINGS_MODULE"] = "eq_science_lms.settings"
   os.environ["DJANGO_DEBUG"] = "False"
   os.environ["DJANGO_SECRET_KEY"] = "พิมพ์ข้อความมั่วๆ ยาวๆ 50 ตัวอักษรขึ้นไปตรงนี้"
   os.environ["DJANGO_ALLOWED_HOSTS"] = "ชื่อคุณ.pythonanywhere.com"

   from django.core.wsgi import get_wsgi_application
   application = get_wsgi_application()
   ```
5. กลับหน้า **Web** เลื่อนไปหัวข้อ **Static files** เพิ่ม 2 แถว:

   | URL | Directory |
   |---|---|
   | `/static/` | `/home/ชื่อคุณ/eq_science_lms/staticfiles` |
   | `/media/` | `/home/ชื่อคุณ/eq_science_lms/media` |

6. กดปุ่มสีเขียว **Reload** ด้านบน แล้วเปิด `https://ชื่อคุณ.pythonanywhere.com`

### หมายเหตุ PythonAnywhere (บัญชีฟรี)
- ต้องเข้าหน้า Web แล้วกดปุ่มต่ออายุ ("Run until ...") เป็นระยะ ไม่เช่นนั้นเว็บจะถูกปิด
- ถ้าแก้โค้ด/ไฟล์ ต้องกด **Reload** ทุกครั้ง
- วิดีโอ YouTube/Google Drive เล่นได้ปกติ เพราะเบราว์เซอร์ของผู้ใช้เป็นฝ่ายโหลดเอง

---

## ปัญหาที่พบบ่อย

| อาการ | สาเหตุ / วิธีแก้ |
|---|---|
| กดล็อกอินแล้วขึ้น **403 Forbidden (CSRF)** | ยังไม่ได้ใช้ `settings.py` ตัวใหม่ หรือโดเมนที่ใช้ไม่อยู่ในรายการ → ตั้งตัวแปร `DJANGO_CSRF_TRUSTED_ORIGINS=https://โดเมนของคุณ` |
| เปิดแล้วขึ้น `DisallowedHost` | ใส่โดเมนใน `DJANGO_ALLOWED_HOSTS` (ค่าเริ่มต้นคือ `*` จึงไม่ควรเกิดในวิธี A/B) |
| วิดีโอ YouTube ขึ้น "Video unavailable" | เจ้าของวิดีโอปิดการฝัง → ใช้ปุ่ม "เปิดในแท็บใหม่" หรือเปลี่ยนไปใช้วิดีโออื่น/ตั้งเป็น Unlisted ที่อนุญาตให้ฝัง |
| ไฟล์ Google Drive ขึ้น "ขอสิทธิ์เข้าถึง" | ตั้งการแชร์เป็น "ทุกคนที่มีลิงก์ (Anyone with the link)" |
| รูปโปสเตอร์/CSS ไม่ขึ้นบน PythonAnywhere | ยังไม่ได้ตั้งแถว Static files หรือยังไม่ได้รัน `collectstatic` แล้วกด Reload |
