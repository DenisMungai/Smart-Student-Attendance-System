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
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views.generic import TemplateView

from apps.accounts.forms import (
    LecturerPasswordResetForm,
    OwnPasswordChangeForm,
    StaffAccountForm,
    StaffProfileForm,
)
from apps.accounts.models import StaffUser
from apps.policy.forms import SystemPolicyForm
from apps.policy.models import SystemPolicy
from core import permissions
from core.forms import focus_first_error
from core.mixins import RoleRequiredMixin
from core.services import lecturer_directory

logger = logging.getLogger(__name__)

#: Tab key -> (label, id of the form the header's `Save changes` submits).
#: Notifications is absent: its only content was delivery-dependent and is
#: already removed by AGENTS.md section 9.8, and a tab whose body explains why
#: it is empty is worse than a tab that is not there.
TABS: tuple[tuple[str, str, str], ...] = (
    ("profile", "Profile", "settings-profile-form"),
    ("security", "Security", "settings-security-form"),
    ("system", "System", "settings-system-form"),
    ("staff", "Staff", "settings-staff-form"),
)

#: Tabs an administrator alone is offered, and the matrix cell behind each.
#: Hiding one is presentation; the cell on the view is the protection.
ADMIN_ONLY_TABS: dict[str, str] = {
    "system": "settings.policy",
    # Creating and deactivating staff is the same authority as creating and
    # deactivating lecturers, so it reuses that cell rather than inventing
    # one. Decision 6 is unchanged.
    "staff": "lecturers.manage",
}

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

    def can_manage_staff(self) -> bool:
        """Presentation only. Every staff view also requires the matrix cell."""
        return permissions.can_access(self.request.user, ADMIN_ONLY_TABS["staff"])

    def may_open(self, tab: str) -> bool:
        area = ADMIN_ONLY_TABS.get(tab)
        return area is None or permissions.can_access(self.request.user, area)

    def visible_tabs(self) -> list[tuple[str, str, str]]:
        return [tab for tab in TABS if self.may_open(tab[0])]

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
                "can_manage_staff": self.can_manage_staff(),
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
                "staff_url": reverse("settings_staff"),
            }
        )
        context.setdefault("profile_form", self.get_profile_form())
        context.setdefault("password_form", self.get_password_form())
        if self.can_edit_policy():
            context.setdefault("policy_form", self.get_policy_form())
        if self.can_manage_staff():
            context.setdefault("staff_form", self.get_staff_form())
            context.update(self.get_staff_context())
        return context

    def get_staff_form(self) -> StaffAccountForm:
        return StaffAccountForm()

    def get_staff_context(self) -> dict[str, Any]:
        """The Staff tab's table and its toolbar."""
        rows = lecturer_directory.filter_staff(
            lecturer_directory.visible_staff(),
            search=self.request.GET.get("q", ""),
            role=self.request.GET.get("role", ""),
        )
        return {
            "staff_rows": rows,
            "staff_count": rows.count(),
            "staff_notice": StaffAccountForm.notice,
            "staff_search": self.request.GET.get("q", ""),
            "staff_role": self.request.GET.get("role", ""),
            "role_options": StaffUser.Role.choices,
            # The signed-in administrator, so the table can refuse to offer
            # them a control that would lock the registry out of itself (D4).
            "own_pk": self.request.user.pk,
        }


class SettingsView(SettingsScreenMixin, TemplateView):
    """`/settings/` -- renders the tab named by `?tab=` (UI_Design/settings.png)."""

    def get(self, request, *args: Any, **kwargs: Any):
        requested = request.GET.get("tab", "")
        if requested in ADMIN_ONLY_TABS and not self.may_open(requested):
            return self.render_forbidden(request, ADMIN_ONLY_TABS[requested])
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


class StaffScreenMixin(SettingsScreenMixin):
    """The Staff tab's shared guard and lookup.

    `lecturers.manage` rather than a new matrix cell: creating and
    deactivating staff is the authority decision 6 already granted to the
    administrator alone, and inventing a cell would mean editing the matrix
    for no new idea.
    """

    required_area = ADMIN_ONLY_TABS["staff"]
    active_tab = "staff"

    def get(self, request, *args: Any, **kwargs: Any):
        return redirect(_tab_url("staff"))

    def get_staff_member(self, staff_id: str) -> StaffUser:
        return get_object_or_404(lecturer_directory.visible_staff(), staff_id=staff_id)

    def refuse_self(self, request, staff: StaffUser, action: str) -> bool:
        """An administrator may not do this to their own account (D4).

        An application whose last administrator demoted themselves cannot be
        repaired from inside itself, so the refusal is a rule rather than a
        warning.
        """
        if staff.pk != request.user.pk:
            return False
        messages.error(
            request,
            f"You cannot {action} your own account. Ask another administrator.",
        )
        return True


class StaffCreateView(StaffScreenMixin, TemplateView):
    """POST the Staff tab's create form: a new account of any role."""

    def post(self, request, *args: Any, **kwargs: Any):
        form = StaffAccountForm(request.POST)
        if not form.is_valid():
            focus_first_error(form)
            return self.render_to_response(
                self.get_context_data(staff_form=form, active_tab="staff")
            )

        staff = form.save()
        messages.success(
            request,
            f"{staff.get_role_display()} account created for {staff.full_name} "
            f"({staff.staff_id}). The invitation was written to the server "
            "console; set an initial password before they can sign in.",
        )
        logger.info(
            "Settings: staff account created %s role=%s by user=%s",
            staff.staff_id,
            staff.role,
            request.user.pk,
        )
        return redirect(_tab_url("staff"))


class StaffPasswordView(StaffScreenMixin, TemplateView):
    """An administrator sets any staff member's password, not only a lecturer's.

    Reuses `LecturerPasswordResetForm`, which already validates against the
    project's validators and logs that a password changed without logging
    what it was.
    """

    def post(self, request, *args: Any, **kwargs: Any):
        staff = self.get_staff_member(kwargs["staff_id"])
        form = LecturerPasswordResetForm(request.POST, lecturer=staff)
        if not form.is_valid():
            messages.error(request, _first_error(form))
            return redirect(_tab_url("staff"))

        form.save()
        messages.success(
            request,
            f"A new password was set for {staff.full_name} ({staff.staff_id}). "
            "The account is marked Pending reset until they choose their own.",
        )
        return redirect(_tab_url("staff"))


class StaffDeactivateView(StaffScreenMixin, TemplateView):
    """Deactivate any staff account. Nothing here deletes a record."""

    def post(self, request, *args: Any, **kwargs: Any):
        staff = self.get_staff_member(kwargs["staff_id"])
        if self.refuse_self(request, staff, "deactivate"):
            return redirect(_tab_url("staff"))

        staff.is_active = False
        staff.save(update_fields=["is_active"])
        messages.success(
            request,
            f"{staff.full_name} ({staff.staff_id}) was deactivated. Their "
            "courses and attendance history are retained.",
        )
        logger.info("Settings: staff deactivated %s by user=%s", staff.staff_id, request.user.pk)
        return redirect(_tab_url("staff"))


def _first_error(form) -> str:
    for errors in form.errors.values():
        return errors[0]
    return "That form could not be submitted."
