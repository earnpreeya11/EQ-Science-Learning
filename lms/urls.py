"""
urls.py (แอป lms) — รวมเส้นทางทั้งหมดของระบบ

หมวดหมู่:
    Public          → dashboard, course_detail
    Auth            → login, logout, post_login_redirect
    Student         → student_home, level_detail, period_player
    Tracking API    → api_session_start / complete / beacon
    Staff/Reports   → staff_dashboard, staff_student_list, student_access, report_3_1, report_3_2(+print)
"""
from django.contrib.auth.views import LogoutView
from django.urls import path

from . import views

from .throttle import login_throttle
app_name = "lms"

urlpatterns = [
    # ---------- Public ----------
    path("", views.dashboard, name="dashboard"),
    path("course/<slug:slug>/", views.course_detail, name="course_detail"),

    # ---------- Auth ----------
    path("accounts/login/", login_throttle(views.StyledLoginView.as_view()), name="login"),
    path("accounts/logout/", LogoutView.as_view(), name="logout"),
    path("accounts/redirect/", views.post_login_redirect, name="post_login_redirect"),

    # ---------- Student ----------
    path("my/", views.student_home, name="student_home"),
    path("course/<slug:slug>/level/<str:code>/", views.level_detail, name="level_detail"),
    path("period/<int:pk>/", views.period_player, name="period_player"),

    # ---------- Tracking API (เรียกผ่าน fetch()/navigator.sendBeacon) ----------
    path("api/period/<int:period_id>/start/", views.api_session_start, name="api_session_start"),
    path("api/period/<int:period_id>/complete/", views.api_session_complete, name="api_session_complete"),
    path("api/period/<int:period_id>/beacon/", views.api_session_beacon, name="api_session_beacon"),

    # ---------- Staff / Back-office ----------
    path("staff/", views.staff_dashboard, name="staff_dashboard"),
    path("staff/students/", views.staff_student_list, name="staff_student_list"),
    path("staff/students/<int:pk>/access/", views.student_access, name="student_access"),
    path(
        "staff/students/<int:pk>/learning-history.pdf",
        views.student_learning_history_pdf,
        name="student_learning_history_pdf",
    ),
    path("staff/content/", views.staff_content, name="staff_content"),
    path("staff/content/<slug:slug>/<str:code>/", views.staff_level_periods, name="staff_level_periods"),
    path("staff/reports/3-1/", views.report_3_1, name="report_3_1"),
    path("staff/reports/3-2/", views.report_3_2, name="report_3_2"),
    path("staff/reports/3-2/print/", views.report_3_2_print, name="report_3_2_print"),
]
