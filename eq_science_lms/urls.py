"""
URL configuration ระดับโปรเจกต์สำหรับ eq_science_lms
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from lms import views

admin.site.site_header = "EQ.Science Center — ระบบผู้ดูแลระบบ"
admin.site.site_title = "EQ.Science Center Admin"
admin.site.index_title = "จัดการระบบคอร์สเรียน EQ.Science Center"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("media/<path:path>", views.serve_media, name="protected_media"),
    path("", include("lms.urls")),
]

# ให้ Django เสิร์ฟไฟล์ media/static ตอนพัฒนา (DEBUG=True)
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
