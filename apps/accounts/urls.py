"""Authentication routes. The lecturer screens live in `lecturer_urls`."""

from django.contrib.auth.views import LogoutView
from django.urls import path

from .views import PasswordHelpView, StaffLoginView, StaffSignUpView

urlpatterns = [
    path("login/", StaffLoginView.as_view(), name="login"),
    # Public, by design doc 12.3: the only anonymous write path besides login.
    path("sign-up/", StaffSignUpView.as_view(), name="signup"),
    # LogoutView is POST-only in Django 5.x; the sign-out control is a form.
    path("logout/", LogoutView.as_view(), name="logout"),
    path("password-help/", PasswordHelpView.as_view(), name="password_help"),
]
