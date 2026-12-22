"""The three lecturer screens, plus export, password reset and deactivation.

A separate module from `views.py`, which owns authentication: the two have
nothing in common beyond the app they live in, and one file holding both would
be the "view grows past readability" case AGENTS.md section 6 warns about.

Views are thin by rule: they read the request, call
`core.services.lecturer_directory`, and render. Nothing here counts a course,
builds the supporting sentence or decides a chip, and nothing re-checks a role
by hand -- `RoleRequiredMixin` reads the matrix.

The two areas are deliberately split. `lecturers.directory` reaches the
directory, the profile and the export; `lecturers.manage` is required for
every screen that writes. A faculty coordinator holds the first and not the
second, so they read the directory and get a 403 on the rest -- enforced on
the view, never by hiding the button (AGENTS.md section 11).
"""

from __future__ import annotations

import csv
import logging
from typing import Any

from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.views.generic import CreateView, DetailView, ListView, UpdateView, View

from apps.academics.models import Department
from apps.accounts.forms import (
    LECTURER_FORM_NOTICE,
    LecturerForm,
    LecturerPasswordResetForm,
)
from apps.accounts.models import StaffUser
from core import permissions
from core.forms import focus_first_error
from core.mixins import RoleRequiredMixin
from core.services import lecturer_directory, session_planner
from core.services.course_directory import representative_session

logger = logging.getLogger(__name__)

#: lecturers.png shows a short table; the register's 50 is its own rule.
PAGE_SIZE = 25

#: Profile tabs, in the screenshot's order. All three are real URLs.
TABS: tuple[tuple[str, str], ...] = (
    ("details", "Details"),
    ("courses", "Assigned courses"),
    ("account", "Account"),
)


class LecturerScreenMixin(RoleRequiredMixin):
    """Shell context and the queryset every lecturer screen shares."""

    nav_key = "lecturers"
    breadcrumb = "Lecturers"
    page_eyebrow = "ACADEMIC STAFF"
    page_title = ""
    page_supporting = ""

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        context.setdefault("nav_key", self.nav_key)
        context.setdefault("breadcrumb_section", self.breadcrumb)
        context.setdefault("page_eyebrow", self.page_eyebrow)
        context.setdefault("page_title", self.page_title)
        context.setdefault("page_supporting", self.page_supporting)
        context.setdefault("can_manage", self.can_manage())
        return context

    def can_manage(self) -> bool:
        """Whether to offer create, edit, reset and deactivate.

        Presentation only. Every writing view also sets
        `required_area = "lecturers.manage"`, so a coordinator who types one
        of those URLs still gets the 403 page.
        """
        return permissions.can_access(self.request.user, "lecturers.manage")

    def get_lecturer(self) -> StaffUser:
        return get_object_or_404(
            lecturer_directory.visible_lecturers(), staff_id=self.kwargs["staff_id"]
        )


class LecturerDirectoryView(LecturerScreenMixin, ListView):
    """The directory table (UI_Design/lecturers.png)."""

    required_area = "lecturers.directory"
    template_name = "lecturers/directory.html"
    context_object_name = "lecturers"
    paginate_by = PAGE_SIZE
    page_title = "Lecturers"

    def get_queryset(self):
        return lecturer_directory.apply_filters(
            lecturer_directory.with_course_counts(lecturer_directory.visible_lecturers()),
            search=self.request.GET.get("q", ""),
            department=self.request.GET.get("department", ""),
        )

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        everyone = lecturer_directory.visible_lecturers()
        context.update(
            {
                "rows": lecturer_directory.build_rows(context["lecturers"]),
                "page_supporting": lecturer_directory.directory_supporting(
                    everyone.count(), lecturer_directory.department_count(everyone)
                ),
                "is_filtered": _is_filtered(self.request),
                "add_url": reverse("lecturer_add"),
                "reset_url": reverse("lecturers"),
            }
        )
        context.update(_toolbar_context(self.request))
        return context


class LecturerExportView(LecturerDirectoryView):
    """CSV of the filtered directory (the screenshot's `Export directory`)."""

    def get(self, request, *args: Any, **kwargs: Any) -> HttpResponse:
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="lecturers.csv"'
        csv.writer(response).writerows(lecturer_directory.csv_rows(self.get_queryset()))
        logger.info("Lecturer directory exported by user=%s", request.user.pk)
        return response


class LecturerFormScreenMixin(LecturerScreenMixin):
    """Shared wiring for the two screens that post `LecturerForm`."""

    required_area = "lecturers.manage"
    model = StaffUser
    form_class = LecturerForm
    template_name = "lecturers/form.html"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        context["form_notice"] = LECTURER_FORM_NOTICE
        context.setdefault("cancel_url", reverse("lecturers"))
        return context

    def form_invalid(self, form):
        focus_first_error(form)
        return super().form_invalid(form)

    def get_success_url(self) -> str:
        return reverse("lecturer_profile", args=[self.object.staff_id])


class LecturerCreateView(LecturerFormScreenMixin, CreateView):
    """The create form (UI_Design/lecturerRegister.png)."""

    breadcrumb = "Add lecturer"
    page_title = "Add lecturer"
    page_supporting = "Create a lecturer account and assign department access"
    submit_label = "Create lecturer account"
    header_label = "Save lecturer"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        context["submit_label"] = self.submit_label
        context["header_label"] = self.header_label
        return context

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            f"Lecturer account created for {self.object.full_name}. "
            "The invitation was written to the server console; no email was sent.",
        )
        logger.info("Lecturer created: %s by user=%s", self.object.staff_id, self.request.user.pk)
        return response


class LecturerEditView(LecturerFormScreenMixin, UpdateView):
    """The same form against an existing account."""

    breadcrumb = "Lecturer profile"
    page_title = "Edit lecturer account"
    page_supporting = "Correct identity, contact, department or course assignment"

    def get_object(self, queryset=None) -> StaffUser:
        return self.get_lecturer()

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        context["submit_label"] = "Save changes"
        context["header_label"] = "Save changes"
        context["cancel_url"] = reverse("lecturer_profile", args=[self.object.staff_id])
        return context

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f"{self.object.full_name}'s record was updated.")
        logger.info("Lecturer edited: %s by user=%s", self.object.staff_id, self.request.user.pk)
        return response


class LecturerProfileView(LecturerScreenMixin, DetailView):
    """One lecturer's record (UI_Design/lecturerProfile.png)."""

    required_area = "lecturers.directory"
    template_name = "lecturers/profile.html"
    context_object_name = "lecturer"
    breadcrumb = "Lecturer profile"
    page_eyebrow = "ACADEMIC STAFF RECORD"

    def get_object(self, queryset=None) -> StaffUser:
        return self.get_lecturer()

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        lecturer = self.object
        tab = self.request.GET.get("tab", "details")
        tab = tab if tab in dict(TABS) else "details"

        context.update(
            {
                "page_title": lecturer.full_name,
                "page_supporting": lecturer_directory.record_descriptor(lecturer),
                "tabs": TABS,
                "active_tab": tab,
                "password_form": LecturerPasswordResetForm(lecturer=lecturer),
                "edit_url": reverse("lecturer_edit", args=[lecturer.staff_id]),
                # Offered only to a role the register's own matrix cell lets
                # in, so the button never leads to a 403. The 403 is still
                # the real guard -- hiding a link is presentation (section 11).
                "can_view_audit": permissions.can_access(self.request.user, "attendance.register"),
                "audit_url": reverse("register_audit", args=[lecturer.staff_id]),
            }
        )
        context.update(_assigned_courses_context(lecturer))
        return context


def _assigned_courses_context(lecturer: StaffUser) -> dict[str, Any]:
    """The profile's assigned-courses table and its count chip."""
    now = timezone.localtime()
    courses = lecturer_directory.with_session_windows(
        lecturer_directory.assigned_courses(lecturer), now.date()
    )
    rows = [
        (course, session_planner.session_state(representative_session(course, now), now))
        for course in courses
    ]
    count = len(rows)
    return {
        "course_rows": rows,
        "course_count_label": f"{count} course{'' if count == 1 else 's'}",
    }


class LecturerPasswordView(LecturerScreenMixin, View):
    """An administrator sets an initial or replacement password. POST only."""

    required_area = "lecturers.manage"

    def post(self, request, *args: Any, **kwargs: Any):
        lecturer = self.get_lecturer()
        form = LecturerPasswordResetForm(request.POST, lecturer=lecturer)
        if not form.is_valid():
            messages.error(request, _first_error(form))
            return redirect(_profile_url(lecturer, tab="account"))

        form.save()
        messages.success(
            request,
            f"A new password was set for {lecturer.full_name}. The account is marked "
            "Pending reset until they choose their own.",
        )
        return redirect(_profile_url(lecturer, tab="account"))


class LecturerDeactivateView(LecturerScreenMixin, DetailView):
    """Confirm first, then deactivate. Nothing here deletes a record."""

    required_area = "lecturers.manage"
    template_name = "lecturers/deactivate.html"
    context_object_name = "lecturer"
    breadcrumb = "Lecturer profile"
    page_title = "Deactivate lecturer account"
    page_supporting = "Deactivating keeps every course, enrolment and attendance row."

    def get_object(self, queryset=None) -> StaffUser:
        return self.get_lecturer()

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        lecturer = self.object
        held = lecturer.courses.count()
        context.update(
            {
                "confirm_title": f"Deactivate {lecturer.full_name}?",
                "confirm_body": (
                    f"{lecturer.full_name} ({lecturer.staff_id}) will no longer be able "
                    "to sign in, and the account will read Inactive in the directory."
                ),
                "confirm_detail": (
                    f"Their {held} assigned course{'' if held == 1 else 's'} stay "
                    "attached to them, and every attendance record and enrolment is "
                    "retained in full (design doc decision 7). Nothing is deleted, and "
                    "an administrator can reactivate the account from the Django admin."
                ),
                "confirm_action_url": reverse("lecturer_deactivate", args=[lecturer.staff_id]),
                "cancel_url": _profile_url(lecturer),
            }
        )
        return context

    def post(self, request, *args: Any, **kwargs: Any):
        lecturer = self.get_lecturer()
        lecturer.is_active = False
        lecturer.save(update_fields=["is_active"])
        messages.success(
            request,
            f"{lecturer.full_name} ({lecturer.staff_id}) was deactivated. "
            "Their courses and attendance history are retained.",
        )
        logger.info("Lecturer deactivated: %s by user=%s", lecturer.staff_id, request.user.pk)
        return redirect(_profile_url(lecturer))


def _profile_url(lecturer: StaffUser, *, tab: str = "") -> str:
    url = reverse("lecturer_profile", args=[lecturer.staff_id])
    return f"{url}?tab={tab}" if tab else url


def _first_error(form) -> str:
    for errors in form.errors.values():
        return errors[0]
    return "That form could not be submitted."


def _is_filtered(request) -> bool:
    return any(request.GET.get(key) for key in ("q", "department"))


def _export_url(request) -> str:
    """The export link, carrying whatever filters are currently applied."""
    params = request.GET.copy()
    params.pop("page", None)
    query = params.urlencode()
    base = reverse("lecturer_export")
    return f"{base}?{query}" if query else base


def _toolbar_context(request) -> dict[str, Any]:
    """The toolbar's contract: one search box, one filter, one export."""
    return {
        "toolbar_action": reverse("lecturers"),
        "toolbar_search": {
            "name": "q",
            "value": request.GET.get("q", ""),
            "label": "Search lecturers by staff name or ID",
            "placeholder": "Search staff name or ID",
        },
        "toolbar_filters": [
            {
                "name": "department",
                "label": "Filter by department",
                "all_label": "All departments",
                "value": request.GET.get("department", ""),
                "options": list(Department.objects.values_list("id", "name")),
            },
        ],
        "toolbar_export_url": _export_url(request),
        "toolbar_export_label": "Export directory",
    }
