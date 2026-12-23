"""Root URL configuration.

Uploaded media is served by Django only while DEBUG is on (AGENTS.md
section 17). In production a web server serves MEDIA_ROOT; Django never does.
"""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

from core import views as core_views

urlpatterns = [
    path("", RedirectView.as_view(pattern_name="overview", permanent=False)),
    path("", include("apps.accounts.urls")),
    path("overview/", core_views.OverviewView.as_view(), name="overview"),
    path("overview/export/", core_views.OverviewExportView.as_view(), name="overview_export"),
    # Face consent, capture and revocation are addressed by the student
    # they are about, but belong to the faces app. Listed first: Django
    # falls through to the students include when nothing here matches.
    path("students/", include("apps.faces.student_urls")),
    path("students/", include("apps.students.urls")),
    path("lecturers/", include("apps.accounts.lecturer_urls")),
    path("courses/", include("apps.academics.urls")),
    path("attendance/", include("apps.attendance.urls")),
    path("analysis/", core_views.AnalysisView.as_view(), name="analysis"),
    path("analysis/export/", core_views.AnalysisExportView.as_view(), name="analysis_export"),
    # Warnings hangs off analysis because warnings.png shows Analysis active
    # in the sidebar; the views live in apps.attendance with the model.
    path("analysis/warnings/", include("apps.attendance.warning_urls")),
    path("reports/", include("apps.reports.urls")),
    path("face-verification/", include("apps.faces.urls")),
    path("settings/", core_views.SettingsView.as_view(), name="settings"),
    path("admin/", admin.site.urls),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

handler403 = "core.errors.permission_denied"
handler404 = "core.errors.page_not_found"
handler500 = "core.errors.server_error"
