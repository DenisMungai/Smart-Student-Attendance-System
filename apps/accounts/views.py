"""Authentication views."""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.views import LoginView
from django.shortcuts import redirect
from django.views.generic import CreateView, TemplateView

from core.forms import focus_first_error

from .forms import StaffAuthenticationForm, StaffSignUpForm


class StaffLoginView(LoginView):
    """The login screen (UI_Design/login.png)."""

    template_name = "accounts/login.html"
    authentication_form = StaffAuthenticationForm
    redirect_authenticated_user = True
    redirect_field_name = "next"

    def form_valid(self, form):
        response = super().form_valid(form)
        # Unchecked "Remember me" ends the session when the browser closes.
        if not self.request.POST.get("remember_me"):
            self.request.session.set_expiry(0)
        return response

    def form_invalid(self, form):
        """Move autofocus to the first invalid field (UI spec 8).

        With only non-field errors -- a wrong password pair -- the helper
        falls back to the first field, which is the email.
        """
        focus_first_error(form)
        return super().form_invalid(form)

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        context["remember_me"] = bool(self.request.POST.get("remember_me"))
        return context


class StaffSignUpView(CreateView):
    """Public self-registration with immediate access (design doc 12.3).

    The one anonymous write path besides login. Everything that makes it safe
    to leave open -- the forced role, the absent course control, the password
    validators -- lives in `StaffSignUpForm`, because a view cannot enforce
    anything a form has already accepted.
    """

    form_class = StaffSignUpForm
    template_name = "accounts/signup.html"

    def dispatch(self, request, *args, **kwargs):
        """A signed-in user has no business here, as on the login screen."""
        if request.user.is_authenticated:
            return redirect(settings.LOGIN_REDIRECT_URL)
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        user = form.save()
        # The backend is named because the account was never run through
        # `authenticate()`; with one backend configured Django would guess
        # right, but a second one would make this ambiguous.
        login(self.request, user, backend="django.contrib.auth.backends.ModelBackend")
        messages.success(
            self.request,
            f"Account created for {user.full_name}. You are signed in.",
        )
        return redirect(settings.LOGIN_REDIRECT_URL)

    def form_invalid(self, form):
        focus_first_error(form)
        return super().form_invalid(form)


class PasswordHelpView(TemplateView):
    """Explains how a forgotten staff password is reset.

    Design doc decision 16 rules out email delivery, so there is no Django
    password-reset flow to link to: an administrator sets a new password from
    the lecturer profile instead.
    """

    template_name = "accounts/password_help.html"
