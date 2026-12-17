"""Root URL configuration."""

from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

from core import views as core_views

urlpatterns = [
    path("", RedirectView.as_view(pattern_name="overview", permanent=False)),
    path("", include("apps.accounts.urls")),
    path("overview/", core_views.OverviewView.as_view(), name="overview"),
    path("students/", core_views.StudentsView.as_view(), name="students"),
    path("lecturers/", core_views.LecturersView.as_view(), name="lecturers"),
    path("courses/", core_views.CoursesView.as_view(), name="courses"),
    path("attendance/", core_views.AttendanceView.as_view(), name="attendance"),
    path("analysis/", core_views.AnalysisView.as_view(), name="analysis"),
    path("reports/", core_views.ReportsView.as_view(), name="reports"),
    path("face-verification/", core_views.FaceVerificationView.as_view(), name="faces"),
    path("settings/", core_views.SettingsView.as_view(), name="settings"),
    path("admin/", admin.site.urls),
]

handler403 = "core.errors.permission_denied"
handler404 = "core.errors.page_not_found"
handler500 = "core.errors.server_error"
