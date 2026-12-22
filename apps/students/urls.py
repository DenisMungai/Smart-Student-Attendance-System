"""Student routes.

`students` keeps the name the sidebar already links to, so no navigation
change was needed when this step replaced the placeholder view.

A student is addressed by `student_id` rather than a primary key: it is the
identifier printed on the card, the one staff read aloud, and the one the
screenshots show in the URL-worthy position.
"""

from django.urls import path

from . import views

urlpatterns = [
    path("", views.StudentDirectoryView.as_view(), name="students"),
    path("export/", views.StudentExportView.as_view(), name="student_export"),
    path("register/", views.StudentRegisterView.as_view(), name="student_register"),
    path("<str:student_id>/", views.StudentProfileView.as_view(), name="student_profile"),
    path("<str:student_id>/edit/", views.StudentEditView.as_view(), name="student_edit"),
    path("<str:student_id>/archive/", views.StudentArchiveView.as_view(), name="student_archive"),
    path("<str:student_id>/restore/", views.StudentRestoreView.as_view(), name="student_restore"),
]
