"""Verification desk routes, mounted at `/face-verification/`.

`faces` keeps the name the sidebar already links to, so navigation needed no
change when this step replaced `core.views.FaceVerificationView`.

The scan is a separate route rather than a POST to the desk itself: it
returns the result panel alone, and a route that renders a fragment should
not share a URL with the page that embeds it.
"""

from django.urls import path

from . import views

urlpatterns = [
    path("", views.FaceDeskView.as_view(), name="faces"),
    path("scan/", views.FaceScanView.as_view(), name="face_scan"),
]
