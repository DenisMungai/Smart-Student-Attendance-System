"""Authentication views."""

from __future__ import annotations

from typing import Any

from django.contrib.auth.views import LoginView
from django.views.generic import TemplateView

from core.forms import focus_first_error

from .forms import StaffAuthenticationForm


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


class PasswordHelpView(TemplateView):
    """Explains how a forgotten staff password is reset.

    Design doc decision 16 rules out email delivery, so there is no Django
    password-reset flow to link to: an administrator sets a new password from
    the lecturer profile instead.
    """

    template_name = "accounts/password_help.html"
