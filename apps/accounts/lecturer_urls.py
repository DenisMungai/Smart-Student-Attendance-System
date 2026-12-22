"""Lecturer routes.

`lecturers` keeps the name the sidebar already links to, so navigation needed
no change when this step replaced the placeholder view.

A lecturer is addressed by `staff_id`, exactly as a student is addressed by
`student_id`: it is the identifier printed on the card and the one staff read
aloud, not a primary key.
"""

from django.urls import path

from . import lecturer_views

urlpatterns = [
    path("", lecturer_views.LecturerDirectoryView.as_view(), name="lecturers"),
    path("export/", lecturer_views.LecturerExportView.as_view(), name="lecturer_export"),
    path("add/", lecturer_views.LecturerCreateView.as_view(), name="lecturer_add"),
    path(
        "<str:staff_id>/",
        lecturer_views.LecturerProfileView.as_view(),
        name="lecturer_profile",
    ),
    path(
        "<str:staff_id>/edit/",
        lecturer_views.LecturerEditView.as_view(),
        name="lecturer_edit",
    ),
    path(
        "<str:staff_id>/password/",
        lecturer_views.LecturerPasswordView.as_view(),
        name="lecturer_password",
    ),
    path(
        "<str:staff_id>/deactivate/",
        lecturer_views.LecturerDeactivateView.as_view(),
        name="lecturer_deactivate",
    ),
]
