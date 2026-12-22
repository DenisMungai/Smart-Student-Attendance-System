"""Authentication routes. The lecturer screens live in `lecturer_urls`."""

from django.contrib.auth.views import LogoutView
from django.urls import path

from .views import PasswordHelpView, StaffLoginView

urlpatterns = [
    path("login/", StaffLoginView.as_view(), name="login"),
    # LogoutView is POST-only in Django 5.x; the sign-out control is a form.
    path("logout/", LogoutView.as_view(), name="logout"),
    path("password-help/", PasswordHelpView.as_view(), name="password_help"),
]
