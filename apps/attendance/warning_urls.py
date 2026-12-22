"""Attendance warning routes, mounted under `/analysis/warnings/`.

`UI_Design/warnings.png` shows the **Analysis** sidebar item active and the
sidebar otherwise unchanged, so warnings is a destination of the Insights
group rather than a tenth nav item. The URL says the same thing, which is why
these routes hang off `analysis/` rather than off `attendance/` even though
the views live in this app with the model they write.

A student is addressed by `student_id` here, as on every other student route,
so an issued warning's URL names the person it is about. The queryset, not
the URL shape, is what keeps another lecturer's student out of reach.
"""

from django.urls import path

from . import views

urlpatterns = [
    path("", views.WarningsView.as_view(), name="warnings"),
    path("export/", views.WarningExportView.as_view(), name="warning_export"),
    path("issue/", views.WarningBulkIssueView.as_view(), name="warning_bulk_issue"),
    path(
        "issue/<str:student_id>/",
        views.WarningIssueView.as_view(),
        name="warning_issue",
    ),
]
