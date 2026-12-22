"""Attendance routes.

`attendance` keeps the name the sidebar already links to, so navigation
needed no change when this step replaced the placeholder view.

A session is addressed by its primary key rather than by a readable
identifier: unlike a student or a course, a class session has no printed id
that staff read aloud, and `CSC 214` plus a date would be two segments for
one record. The queryset, not the URL shape, is what keeps another
lecturer's session out of reach.
"""

from django.urls import path

from . import views

urlpatterns = [
    path("", views.AttendanceRegisterView.as_view(), name="attendance"),
    path(
        "<int:session_id>/save/",
        views.RegisterSaveView.as_view(),
        name="register_save",
    ),
    path(
        "audit/<str:staff_id>/",
        views.RegisterAuditView.as_view(),
        name="register_audit",
    ),
]
