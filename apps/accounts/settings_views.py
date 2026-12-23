"""The Settings screen: one page, three tabs, three forms.

Build-order step 10, and the last `PlaceholderView` in the project
(UI_Design/settings.png).

Four decisions shape this module:

* **Tabs are URLs, not JavaScript.** `?tab=security`, exactly as the student
  and lecturer profiles already do. The screen works with scripting off,
  every tab has an address a keyboard user can reach, and the back button
  behaves.
* **One `Save changes`, three forms.** The header button submits whichever
  tab is open, through the `action_form` variant of the page header. Each tab
  is its own `<form>` posting to its own URL, so a rejected profile save
  cannot discard an unsaved policy edit, and each POST returns to its own tab
  carrying its own errors.
* **The System tab is guarded by the view, not by the tab strip.** A
  non-admin is not offered the tab *and* is refused the URL and the POST.
  Hiding a tab is presentation, never protection (AGENTS.md section 11).
* **Role and staff ID are not editable by their owner.** Enforced by
  `StaffProfileForm`'s field list, not by an HTML attribute.
"""

from __future__ import annotations

import logging
from typing import Any

from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.shortcuts import redirect
from django.urls import reverse
from django.views.generic import TemplateView

from apps.accounts.forms import OwnPasswordChangeForm, StaffProfileForm
from apps.accounts.models import StaffUser
from apps.policy.forms import SystemPolicyForm
from apps.policy.models import SystemPolicy
from core import permissions
from core.forms import focus_first_error
from core.mixins import RoleRequiredMixin

logger = logging.getLogger(__name__)

#: Tab key -> (label, id of the form the header's `Save changes` submits).
#: Notifications is absent: its only content was delivery-dependent and is
#: already removed by AGENTS.md section 9.8, and a tab whose body explains why
#: it is empty is worse than a tab that is not there.
TABS: tuple[tuple[str, str, str], ...] = (
    ("profile", "Profile", "settings-profile-form"),
    ("security", "Security", "settings-security-form"),
    ("system", "System", "settings-system-form"),
)

DEFAULT_TAB = "profile"

#: The green chip on the navy summary card. `StaffUser.account_state` decides
#: which state it is; this names it in the screenshot's words.
ACCOUNT_CHIP_LABELS: dict[str, str] = {
    "good": "Active account",
    "monitor": "Password change pending",
    "warning": "Inactive account",
}

#: The cream alert, transcribed from the screenshot. Design doc decision 16
#: set the precedent for keeping the screenshot's wording and adding a short
#: development note beside it rather than silently printing something untrue.
SECURITY_NOTICE = (
    "Your account uses university single sign-on. Password and recovery "
    "settings are managed by ICT Services."
)
SECURITY_DEVELOPMENT_NOTE = (
    "In this build there is no single sign-on: the registry sets an initial "
    "password from the lecturer profile, and the Security tab changes your own."
)


class SettingsScreenMixin(RoleRequiredMixin):
    """Shell context and the three forms every Settings response renders."""

    required_area = "settings.profile"
    template_name = "settings/settings.html"
    active_tab = DEFAULT_TAB

    def can_edit_policy(self) -> bool:
        """Presentation only. Every policy view also requires the matrix cell."""
        return permissions.can_access(self.request.user, "settings.policy")

    def visible_tabs(self) -> list[tuple[str, str, str]]:
        return [tab for tab in TABS if tab[0] != "system" or self.can_edit_policy()]

    def get_active_tab(self) -> str:
        requested = self.request.GET.get("tab", DEFAULT_TAB)
        allowed = {key for key, _label, _form_id in self.visible_tabs()}
        return requested if requested in allowed else DEFAULT_TAB

    def get_profile_form(self) -> StaffProfileForm:
        return StaffProfileForm(instance=self.request.user)

    def get_password_form(self) -> OwnPasswordChangeForm:
        return OwnPasswordChangeForm(self.request.user)

    def get_policy_form(self) -> SystemPolicyForm:
        return SystemPolicyForm(instance=SystemPolicy.load())

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        user: StaffUser = self.request.user
        tabs = self.visible_tabs()
        active = context.get("active_tab") or self.active_tab
        policy = SystemPolicy.load()

        context.update(
            {
                "nav_key": "settings",
                "breadcrumb_section": "Settings",
                "page_eyebrow": "ADMINISTRATION",
                "page_title": "Settings",
                "page_supporting": ("Manage your profile, security and notification preferences"),
                "tabs": tabs,
                "active_tab": active,
                "active_form_id": _form_id_for(tabs, active),
                "can_edit_policy": self.can_edit_policy(),
                "account_chip_key": user.account_state.key,
                "account_chip_label": ACCOUNT_CHIP_LABELS[user.account_state.key],
                # D4: the screenshot prints 75, but 75 is exactly the number
                # the policy holds, and a bare 75 in attendance copy is a
                # defect (AGENTS.md section 10.4). Rendered, never typed.
                "at_risk_threshold": policy.at_risk_threshold,
                "security_notice": SECURITY_NOTICE,
                "security_development_note": SECURITY_DEVELOPMENT_NOTE,
                "profile_url": reverse("settings_profile"),
                "security_url": reverse("settings_security"),
                "system_url": reverse("settings_system"),
            }
        )
        context.setdefault("profile_form", self.get_profile_form())
        context.setdefault("password_form", self.get_password_form())
        if self.can_edit_policy():
            context.setdefault("policy_form", self.get_policy_form())
        return context


class SettingsView(SettingsScreenMixin, TemplateView):
    """`/settings/` -- renders the tab named by `?tab=` (UI_Design/settings.png)."""

    def get(self, request, *args: Any, **kwargs: Any):
        if request.GET.get("tab") == "system" and not self.can_edit_policy():
            return self.render_forbidden(request, "settings.policy")
        self.active_tab = self.get_active_tab()
        return super().get(request, *args, **kwargs)


class ProfileSaveView(SettingsScreenMixin, TemplateView):
    """POST the Profile tab. GET is the screen itself."""

    active_tab = "profile"

    def get(self, request, *args: Any, **kwargs: Any):
        return redirect(_tab_url("profile"))

    def post(self, request, *args: Any, **kwargs: Any):
        form = StaffProfileForm(request.POST, instance=request.user)
        if not form.is_valid():
            focus_first_error(form)
            return self.render_to_response(
                self.get_context_data(profile_form=form, active_tab="profile")
            )

        staff = form.save()
        messages.success(
            request,
            f"Your profile was saved for {staff.full_name} ({staff.staff_id}).",
        )
        logger.info("Settings: profile updated by user=%s", request.user.pk)
        return redirect(_tab_url("profile"))


class SecuritySaveView(SettingsScreenMixin, TemplateView):
    """POST the Security tab: change your own password."""

    active_tab = "security"

    def get(self, request, *args: Any, **kwargs: Any):
        return redirect(_tab_url("security"))

    def post(self, request, *args: Any, **kwargs: Any):
        form = OwnPasswordChangeForm(request.user, request.POST)
        if not form.is_valid():
            focus_first_error(form)
            return self.render_to_response(
                self.get_context_data(password_form=form, active_tab="security")
            )

        staff = form.save()
        # Without this the session's auth hash no longer matches the stored
        # password and the user is signed out by their own save.
        update_session_auth_hash(request, staff)
        messages.success(
            request,
            f"Your password was changed for {staff.full_name} ({staff.staff_id}). "
            "You are still signed in.",
        )
        return redirect(_tab_url("security"))


class SystemSaveView(SettingsScreenMixin, TemplateView):
    """POST the System tab: the attendance policy itself. ADMIN only."""

    required_area = "settings.policy"
    active_tab = "system"

    def get(self, request, *args: Any, **kwargs: Any):
        return redirect(_tab_url("system"))

    def post(self, request, *args: Any, **kwargs: Any):
        form = SystemPolicyForm(request.POST, instance=SystemPolicy.load())
        if not form.is_valid():
            focus_first_error(form)
            return self.render_to_response(
                self.get_context_data(policy_form=form, active_tab="system")
            )

        changed = form.changed_labels()
        form.save()
        messages.success(request, _policy_confirmation(changed))
        logger.info(
            "Settings: system policy updated by user=%s fields=%s",
            request.user.pk,
            ", ".join(changed) or "none",
        )
        return redirect(_tab_url("system"))


def _tab_url(tab: str) -> str:
    return f"{reverse('settings')}?tab={tab}"


def _form_id_for(tabs: list[tuple[str, str, str]], active: str) -> str:
    return next((form_id for key, _label, form_id in tabs if key == active), "")


def _policy_confirmation(changed: list[str]) -> str:
    """Name the record and what moved, not just that something saved."""
    if not changed:
        return "System policy saved. No value changed."
    if len(changed) == 1:
        return f"System policy saved: {changed[0]} was changed."
    listed = f"{', '.join(changed[:-1])} and {changed[-1]}"
    return f"System policy saved: {listed} were changed."
