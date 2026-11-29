"""
video_utils.py — วิเคราะห์ลิงก์ที่แอดมินแนบไว้ในคาบเรียน (ช่อง Video URL)

หน้าเรียนใช้ผลลัพธ์นี้เลือกวิธีแสดงผลที่เหมาะสมกับลิงก์แต่ละประเภท:
    file    ไฟล์วิดีโอตรงๆ (.mp4 / .webm ...)   → ตัวเล่นของระบบ (ไม่มีตัวเลขเวลา) + ติดตามอัตโนมัติ
    youtube ลิงก์ YouTube                        → ฝังตัวเล่น YouTube (ซ่อนตัวเลขเวลา) + ติดตามอัตโนมัติ
    embed   Google Drive / Google Slides / Vimeo → ฝังในหน้าเรียน
    link    ลิงก์เว็บอื่นๆ ทุกชนิด                 → ปุ่ม "เปิดเนื้อหาคาบนี้" (เปิดแท็บใหม่)

ความปลอดภัย: รับเฉพาะลิงก์ http/https และสร้าง URL สำหรับฝัง (iframe) จาก "รหัสวิดีโอ"
ที่ผ่านการตรวจรูปแบบแล้วเท่านั้น ไม่เอา URL ที่ผู้ใช้กรอกไปใส่ใน iframe ตรงๆ
"""
import re
from urllib.parse import parse_qs, urlparse

KIND_NONE = ""
KIND_FILE = "file"
KIND_YOUTUBE = "youtube"
KIND_EMBED = "embed"
KIND_LINK = "link"

FILE_EXTENSIONS = (".mp4", ".webm", ".ogg", ".ogv", ".mov", ".m4v")

_YOUTUBE_HOSTS = {
    "youtube.com", "www.youtube.com", "m.youtube.com",
    "youtube-nocookie.com", "www.youtube-nocookie.com", "youtu.be",
}
_YOUTUBE_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
_GOOGLE_ID = re.compile(r"^[A-Za-z0-9_-]{10,}$")
_VIMEO_ID = re.compile(r"^\d{5,}$")


def _empty():
    return {"kind": KIND_NONE, "url": "", "embed_url": "", "video_id": "", "provider": "", "icon": ""}


def _result(kind, url, provider, icon, embed_url="", video_id=""):
    return {
        "kind": kind,
        "url": url,
        "embed_url": embed_url,
        "video_id": video_id,
        "provider": provider,
        "icon": icon,
    }


def _segments(parsed):
    return [seg for seg in parsed.path.split("/") if seg]


def _youtube_id(parsed, host):
    segments = _segments(parsed)
    candidate = ""
    if host == "youtu.be":
        candidate = segments[0] if segments else ""
    elif segments and segments[0] == "watch":
        candidate = (parse_qs(parsed.query).get("v") or [""])[0]
    elif len(segments) >= 2 and segments[0] in ("embed", "shorts", "live", "v"):
        candidate = segments[1]
    return candidate if _YOUTUBE_ID.match(candidate) else ""


def _google_embed(parsed):
    """Google Drive (ไฟล์วิดีโอ/เอกสาร) และ Google Slides → คืน (provider, embed_url) หรือ None"""
    segments = _segments(parsed)
    if parsed.hostname == "drive.google.com":
        file_id = ""
        if len(segments) >= 3 and segments[0] == "file" and segments[1] == "d":
            file_id = segments[2]
        elif segments and segments[0] in ("open", "uc"):
            file_id = (parse_qs(parsed.query).get("id") or [""])[0]
        if _GOOGLE_ID.match(file_id):
            return "Google Drive", f"https://drive.google.com/file/d/{file_id}/preview"
    if parsed.hostname == "docs.google.com" and len(segments) >= 3 and segments[0] == "presentation" and segments[1] == "d":
        if _GOOGLE_ID.match(segments[2]):
            return "Google Slides", f"https://docs.google.com/presentation/d/{segments[2]}/embed?start=false&loop=false"
    return None


def _vimeo_id(parsed):
    segments = _segments(parsed)
    if parsed.hostname in ("vimeo.com", "www.vimeo.com") and segments and _VIMEO_ID.match(segments[0]):
        return segments[0]
    if parsed.hostname == "player.vimeo.com" and len(segments) >= 2 and segments[0] == "video" and _VIMEO_ID.match(segments[1]):
        return segments[1]
    return ""


def classify_video_url(raw_url):
    """วิเคราะห์ลิงก์ที่แนบในคาบเรียน คืนค่าเป็น dict (ดูคีย์ใน _result)"""
    url = (raw_url or "").strip()
    if not url:
        return _empty()

    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return _empty()

    host = parsed.hostname

    if host in _YOUTUBE_HOSTS:
        video_id = _youtube_id(parsed, host)
        if video_id:
            return _result(KIND_YOUTUBE, url, "YouTube", "▶️", video_id=video_id)
        return _result(KIND_LINK, url, "YouTube", "▶️")

    google = _google_embed(parsed)
    if google:
        provider, embed_url = google
        return _result(KIND_EMBED, url, provider, "🎞️", embed_url=embed_url)

    vimeo_id = _vimeo_id(parsed)
    if vimeo_id:
        return _result(
            KIND_EMBED, url, "Vimeo", "🎞️", embed_url=f"https://player.vimeo.com/video/{vimeo_id}", video_id=vimeo_id
        )

    if parsed.path.lower().endswith(FILE_EXTENSIONS):
        return _result(KIND_FILE, url, "ไฟล์วิดีโอ", "🎬")

    return _result(KIND_LINK, url, "ลิงก์ภายนอก", "🔗")
