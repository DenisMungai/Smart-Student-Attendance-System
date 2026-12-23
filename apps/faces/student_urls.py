"""Consent, capture and revocation, mounted under `/students/<student_id>/`.

These three screens are addressed by the student they are about, because
that is what they are about: consent belongs to a person, not to the desk.
They live in this app rather than in `apps.students` so that every view
touching biometric data sits beside the models and the service that guard
it, and `apps.students` keeps no face logic at all.

Mounted before `apps.students.urls` in `config/urls.py`. Django tries each
include in order and falls through when one does not match, and nothing
here collides: the student app's patterns are one and two segments, these
are three and four.
"""

from django.urls import path

from . import views

urlpatterns = [
    path(
        "<str:student_id>/consent/",
        views.FaceConsentView.as_view(),
        name="face_consent",
    ),
    path(
        "<str:student_id>/consent/capture/",
        views.FaceCaptureView.as_view(),
        name="face_capture",
    ),
    path(
        "<str:student_id>/consent/capture/frame/",
        views.FaceCaptureFrameView.as_view(),
        name="face_capture_frame",
    ),
    path(
        "<str:student_id>/consent/revoke/",
        views.FaceRevokeView.as_view(),
        name="face_revoke",
    ),
]
