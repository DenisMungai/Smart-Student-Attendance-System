"""Error handlers rendering the project's own 403/404/500 templates."""

from __future__ import annotations

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render


def permission_denied(request: HttpRequest, exception=None) -> HttpResponse:
    context = {
        "area_label": "this screen",
        "allowed_roles": "Registry Administrator",
    }
    return render(request, "base/403.html", context, status=403)


def page_not_found(request: HttpRequest, exception=None) -> HttpResponse:
    return render(request, "base/404.html", status=404)


def server_error(request: HttpRequest) -> HttpResponse:
    return render(request, "base/500.html", status=500)
