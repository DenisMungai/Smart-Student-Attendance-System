"""The three student screens, plus export, archive and restore.

Views are thin by rule (AGENTS.md section 6): they read the request, call
`core.services.student_directory`, and render. Nothing here computes a rate or
decides a standing, and nothing re-checks a role by hand -- `RoleRequiredMixin`
reads the matrix, and the queryset narrows what a scoped role may see.
"""

from __future__ import annotations

import csv
import logging
from typing import Any

from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views.generic import CreateView, DetailView, ListView, UpdateView, View

from apps.academics.models import Department
from apps.policy.models import SystemPolicy
from apps.students.forms import PHOTO_CONSTRAINT, StudentForm
from apps.students.models import YEAR_CHOICES, Student
from core import permissions
from core.forms import focus_first_error
from core.mixins import RoleRequiredMixin
from core.services import attendance_history, faces, register, student_directory
from core.services.academic_calendar import current_semester

logger = logging.getLogger(__name__)

#: students.png shows a dense first page. 50 is the attendance register's rule,
#: not this screen's (AGENTS.md section 10.5).
PAGE_SIZE = 25

#: Profile tabs. All three are real since build-order step 9 filled the
#: third; the Face consent tab is rendered by `apps.faces`' own partial.
TABS: tuple[tuple[str, str], ...] = (
    ("details", "Profile details"),
    ("attendance", "Attendance record"),
    ("consent", "Face consent"),
)


class StudentScreenMixin(RoleRequiredMixin):
    """Shell context and the scoped queryset every student screen shares."""

    nav_key = "students"
    breadcrumb = "Students"
    page_eyebrow = ""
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

    def scoped_students(self):
        """Every student this user may see, before filtering.

        The user goes in because a lecturer's scope is "the students enrolled
        on my courses" -- the service resolves that; the view only supplies
        who is asking.
        """
        return student_directory.visible_students(
            self.request.user, own_scoped=self.is_own_scoped()
        )

    def can_manage(self) -> bool:
        """Whether to offer register, edit and archive. Never the only guard."""
        return permissions.can_access(self.request.user, "students.manage")

    def get_student(self):
        return get_object_or_404(self.scoped_students(), student_id=self.kwargs["student_id"])


class StudentDirectoryView(StudentScreenMixin, ListView):
    """The directory table (UI_Design/students.png)."""

    required_area = "students.directory"
    template_name = "students/directory.html"
    context_object_name = "students"
    paginate_by = PAGE_SIZE
    page_eyebrow = "REGISTRY"
    page_title = "Students"

    def get_queryset(self):
        return student_directory.apply_filters(
            student_directory.active_students(self.scoped_students()),
            search=self.request.GET.get("q", ""),
            department=self.request.GET.get("department", ""),
            year=self.request.GET.get("year", ""),
        )

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        total_active = student_directory.active_students(self.scoped_students()).count()
        context.update(
            {
                "rows": student_directory.build_rows(context["students"], SystemPolicy.load()),
                "page_supporting": _directory_supporting(total_active),
                "is_filtered": _is_filtered(self.request),
                "lecturer_scoped": self.is_own_scoped(),
                "register_url": reverse("student_register"),
                "reset_url": reverse("students"),
            }
        )
        context.update(_toolbar_context(self.request))
        return context


class StudentExportView(StudentDirectoryView):
    """CSV of the filtered directory (UI spec 6.3's Export action)."""

    def get(self, request, *args: Any, **kwargs: Any) -> HttpResponse:
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="students.csv"'
        csv.writer(response).writerows(
            student_directory.csv_rows(self.get_queryset(), SystemPolicy.load())
        )
        logger.info("Student directory exported by user=%s", request.user.pk)
        return response


class StudentFormScreenMixin(StudentScreenMixin):
    """Shared wiring for the two screens that post `StudentForm`."""

    model = Student
    form_class = StudentForm
    template_name = "students/register.html"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        context["photo_constraint"] = PHOTO_CONSTRAINT
        context.setdefault("cancel_url", reverse("students"))
        return context

    def form_invalid(self, form):
        focus_first_error(form)
        return super().form_invalid(form)

    def get_success_url(self) -> str:
        return reverse("student_profile", args=[self.object.student_id])


class StudentRegisterView(StudentFormScreenMixin, CreateView):
    """The registration form (UI_Design/register.png)."""

    required_area = "students.manage"
    breadcrumb = "Student registration"
    page_eyebrow = "REGISTRY INTAKE"
    page_title = "Register a new student"
    page_supporting = (
        "Create a complete student record with programme, contact and identity details."
    )
    submit_label = "Register student"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        context["submit_label"] = self.submit_label
        return context

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            f"{self.object.full_name} was registered as {self.object.student_id}.",
        )
        logger.info(
            "Student registered: %s by user=%s",
            self.object.student_id,
            self.request.user.pk,
        )
        return response


class StudentEditView(StudentFormScreenMixin, UpdateView):
    """The same form against an existing record."""

    required_area = "students.manage"
    breadcrumb = "Student profile"
    page_eyebrow = "REGISTRY RECORD"
    page_title = "Edit student record"
    page_supporting = "Correct identity, contact or placement details for this student."

    def get_object(self, queryset=None):
        return self.get_student()

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        context["submit_label"] = "Save changes"
        context["cancel_url"] = self.object.get_absolute_url()
        return context

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f"{self.object.full_name}'s record was updated.")
        logger.info(
            "Student record edited: %s by user=%s",
            self.object.student_id,
            self.request.user.pk,
        )
        return response


class StudentProfileView(StudentScreenMixin, DetailView):
    """One student's record (UI_Design/studentProfile.png)."""

    required_area = "students.directory"
    template_name = "students/profile.html"
    context_object_name = "student"
    breadcrumb = "Student profile"
    page_eyebrow = "STUDENT RECORD"

    def get_object(self, queryset=None):
        return self.get_student()

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        student = self.object
        tab = self.request.GET.get("tab", "details")
        tab = tab if tab in dict(TABS) else "details"
        counts = attendance_history.summary_for(student, current_semester())
        percentage = counts.percentage
        row = student_directory.DirectoryRow(
            student, percentage, student_directory.standing_for(percentage, SystemPolicy.load())
        )

        context.update(
            {
                "page_title": student.full_name,
                "page_supporting": student.record_descriptor,
                "tabs": TABS,
                "active_tab": tab,
                "standing": row.standing,
                "rate_display": row.rate_display,
                "counts": counts.as_dict(),
                "attendance_chip_label": _attendance_chip_label(row),
                "edit_url": reverse("student_edit", args=[student.student_id]),
            }
        )
        if tab == "attendance":
            context["attendance_records"] = [
                {"record": record, "chip": register.chip_for(record.status)}
                for record in attendance_history.records_for(student, current_semester())
            ]
        if tab == "consent":
            # Read only on the tab that shows it: the directory table and the
            # other two tabs have no use for a consent lookup.
            context.update(_consent_context(self.request.user, student))
        return context


class StudentArchiveView(StudentScreenMixin, DetailView):
    """Confirm first, then archive. Nothing in this step deletes a student."""

    required_area = "students.manage"
    template_name = "students/archive.html"
    context_object_name = "student"
    breadcrumb = "Student profile"
    page_eyebrow = "REGISTRY RECORD"
    page_title = "Archive student record"
    page_supporting = "Archiving keeps the record and every attendance row attached to it."

    def get_object(self, queryset=None):
        return self.get_student()

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        student = self.object
        context.update(
            {
                "confirm_title": f"Archive {student.full_name}?",
                "confirm_body": (
                    f"{student.full_name} ({student.student_id}) will be removed from "
                    "the active directory and will no longer appear in the active "
                    "record count."
                ),
                "confirm_detail": (
                    "The record itself is kept, along with every attendance row "
                    "attached to it, and an administrator can return the student to "
                    "the directory at any time. Nothing is deleted."
                ),
                "confirm_action_url": reverse("student_archive", args=[student.student_id]),
                "cancel_url": student.get_absolute_url(),
            }
        )
        return context

    def post(self, request, *args: Any, **kwargs: Any):
        student = self.get_student()
        student.status = Student.Status.ARCHIVED
        student.save(update_fields=["status"])
        messages.success(
            request,
            f"{student.full_name} ({student.student_id}) was archived. "
            "The record and its attendance history are retained.",
        )
        logger.info("Student archived: %s by user=%s", student.student_id, request.user.pk)
        return redirect("student_profile", student_id=student.student_id)


class StudentRestoreView(StudentScreenMixin, View):
    """Undo an archive, so the action is not a one-way door in the UI."""

    required_area = "students.manage"

    def post(self, request, *args: Any, **kwargs: Any):
        student = self.get_student()
        student.status = Student.Status.ACTIVE
        student.save(update_fields=["status"])
        messages.success(request, f"{student.full_name} was returned to the active directory.")
        logger.info("Student restored: %s by user=%s", student.student_id, request.user.pk)
        return redirect("student_profile", student_id=student.student_id)


def _consent_context(user, student) -> dict[str, Any]:
    """What the Face consent tab needs, including whether to offer the actions.

    The panel itself is visible to anyone who may read the profile -- "no
    face data is held for this student" is part of the record -- but the
    three actions are offered only to a role that holds `faces.enroll`,
    which is the administrator alone (design doc decision 6). Hiding them is
    presentation; `apps.faces`' own views refuse the request (AGENTS.md 11).
    """
    return {
        "consent_state": faces.consent_state(student),
        "can_enroll": permissions.can_access(user, "faces.enroll"),
        "face_consent_url": reverse("face_consent", args=[student.student_id]),
        "face_capture_url": reverse("face_capture", args=[student.student_id]),
        "face_revoke_url": reverse("face_revoke", args=[student.student_id]),
    }


def _attendance_chip_label(row) -> str:
    """The rate chip above the attendance record, or an honest "not yet"."""
    if row.percentage is None:
        return "No rate yet"
    return f"{row.rate_display} attendance"


def _directory_supporting(total_active: int) -> str:
    """The header's supporting line, counting active records only."""
    noun = "record" if total_active == 1 else "records"
    return f"{total_active} active student {noun} · drawn live from the registry database"


def _is_filtered(request) -> bool:
    return any(request.GET.get(key) for key in ("q", "department", "year"))


def _export_url(request) -> str:
    """The export link, carrying whatever filters are currently applied."""
    params = request.GET.copy()
    params.pop("page", None)
    query = params.urlencode()
    base = reverse("student_export")
    return f"{base}?{query}" if query else base


def _toolbar_context(request) -> dict[str, Any]:
    """The toolbar component's contract: one search box and two filters.

    Built here rather than in the template so the component stays generic and
    the next directory screen can reuse it unchanged.
    """
    return {
        "toolbar_action": reverse("students"),
        "toolbar_search": {
            "name": "q",
            "value": request.GET.get("q", ""),
            "label": "Search students by name, ID or programme",
            "placeholder": "Search by name, ID or programme",
        },
        "toolbar_filters": [
            {
                "name": "department",
                "label": "Filter by department",
                "all_label": "All departments",
                "value": request.GET.get("department", ""),
                "options": list(Department.objects.values_list("id", "name")),
            },
            {
                "name": "year",
                "label": "Filter by year of study",
                "all_label": "All years",
                "value": request.GET.get("year", ""),
                "options": YEAR_CHOICES,
            },
        ],
        # The export carries the current filters, so what downloads is what
        # the user is looking at.
        "toolbar_export_url": _export_url(request),
        "toolbar_export_label": "Export",
    }
