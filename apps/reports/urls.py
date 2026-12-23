"""Reports routes, mounted at `/reports/`.

Five routes for three screens: the centre, the archive behind `View archive`,
the preview, and the two ways to read a generated report's contents. The
download is a route rather than a media URL on purpose -- a report names
students, and `MEDIA_ROOT` is served without authentication (AGENTS.md
section 17).

A report is addressed by primary key rather than by a slug: its name is not
unique (two monthly reports for October are a normal thing to generate) and
a guessable URL is no weakness here, because the queryset behind every one of
these routes is already scoped to what the signed-in user may read.
"""

from django.urls import path

from . import views

urlpatterns = [
    path("", views.ReportsCentreView.as_view(), name="reports"),
    path("archive/", views.ReportArchiveView.as_view(), name="report_archive"),
    path("<int:pk>/", views.ReportPreviewView.as_view(), name="report_preview"),
    path("<int:pk>/download/", views.ReportDownloadView.as_view(), name="report_download"),
    path(
        "<int:pk>/export/<str:file_format>/",
        views.ReportExportView.as_view(),
        name="report_export",
    ),
]
