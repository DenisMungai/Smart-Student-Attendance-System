"""The three course screens, plus sessions, enrolment and deactivation.

Views are thin by rule (AGENTS.md section 6): they read the request, call
`core.services.course_directory` or `core.services.session_planner`, and
render. Nothing here counts a roster, builds a schedule string or decides a
chip, and nothing re-checks a role by hand -- `RoleRequiredMixin` reads the
matrix and the queryset narrows what a scoped role may see.

Scoping is applied in the queryset, never in the template: a lecturer who
types another course's URL gets a 404 from their own queryset, not a leak.
"""

from __future__ import annotations

import logging
from typing import Any

from django.contrib import messages
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.views.generic import CreateView, DetailView, ListView, UpdateView, View

from apps.academics.forms import FORM_NOTICE, ClassSessionForm, CourseForm, EnrolmentForm
from apps.academics.models import Course, Department, Enrollment, Semester
from core import permissions
from core.forms import focus_first_error
from core.mixins import RoleRequiredMixin
from core.services import course_directory, session_planner
from core.services.academic_calendar import current_semester

logger = logging.getLogger(__name__)

#: courses.png shows a short table; the register's 50 is its own rule.
PAGE_SIZE = 25


class CourseScreenMixin(RoleRequiredMixin):
    """Shell context and the scoped queryset every course screen shares."""

    nav_key = "courses"
    breadcrumb = "Courses & classes"
    page_eyebrow = "ACADEMIC TIMETABLE"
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

    def scoped_courses(self):
        """Every course this user may see, before filtering."""
        return course_directory.visible_courses(
            self.request.user,
            own_scoped=permissions.is_own_scoped(self.request.user, "courses.view"),
        )

    def can_manage(self) -> bool:
        """Whether to offer create, edit and deactivate. Never the only guard."""
        return permissions.can_access(self.request.user, "courses.manage")

    def get_course(self) -> Course:
        return get_object_or_404(self.scoped_courses(), slug=self.kwargs["slug"])


class CourseDirectoryView(CourseScreenMixin, ListView):
    """The directory table (UI_Design/courses.png)."""

    required_area = "courses.view"
    template_name = "courses/directory.html"
    context_object_name = "courses"
    paginate_by = PAGE_SIZE
    page_title = "Courses & class sessions"

    def get_queryset(self):
        today = timezone.localdate()
        return course_directory.apply_filters(
            course_directory.with_directory_data(
                course_directory.active_courses(self.scoped_courses()), today
            ),
            search=self.request.GET.get("q", ""),
            semester=self.request.GET.get("semester", ""),
            department=self.request.GET.get("department", ""),
        )

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        total = course_directory.active_courses(self.scoped_courses()).count()
        context.update(
            {
                "rows": course_directory.build_rows(context["courses"], timezone.localtime()),
                "page_supporting": course_directory.unit_count_sentence(current_semester(), total),
                "is_filtered": _is_filtered(self.request),
                "lecturer_scoped": permissions.is_own_scoped(self.request.user, "courses.view"),
                "add_url": reverse("course_add"),
                "reset_url": reverse("courses"),
            }
        )
        context.update(_toolbar_context(self.request))
        return context


class CourseFormScreenMixin(CourseScreenMixin):
    """Shared wiring for the two screens that post `CourseForm`."""

    required_area = "courses.manage"
    model = Course
    form_class = CourseForm
    template_name = "courses/form.html"
    breadcrumb = "Create class"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        context["form_notice"] = FORM_NOTICE
        context.setdefault("cancel_url", reverse("courses"))
        return context

    def form_invalid(self, form):
        focus_first_error(form)
        return super().form_invalid(form)

    def get_success_url(self) -> str:
        return self.object.get_absolute_url()


class CourseCreateView(CourseFormScreenMixin, CreateView):
    """The create form (UI_Design/courseCreate.png)."""

    page_title = "Create course & class"
    page_supporting = "Define the course unit, assigned lecturer and first class session"
    submit_label = "Create course"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        context["submit_label"] = self.submit_label
        return context

    def form_valid(self, form):
        response = super().form_valid(form)
        created = form.sessions_created
        messages.success(
            self.request,
            f"{self.object.code} {self.object.title} was created with "
            f"{created} class session{'' if created == 1 else 's'}.",
        )
        logger.info(
            "Course created: %s (%s sessions) by user=%s",
            self.object.code,
            created,
            self.request.user.pk,
        )
        return response


class CourseEditView(CourseFormScreenMixin, UpdateView):
    """The same form against an existing course."""

    breadcrumb = "Course detail"
    page_title = "Edit course & class"
    page_supporting = "Correct the course unit, its lecturer, venue or recurrence"

    def get_object(self, queryset=None) -> Course:
        return self.get_course()

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        context["submit_label"] = "Save changes"
        context["cancel_url"] = self.object.get_absolute_url()
        return context

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f"{self.object.code} {self.object.title} was updated.")
        logger.info("Course edited: %s by user=%s", self.object.code, self.request.user.pk)
        return response


class CourseDetailView(CourseScreenMixin, DetailView):
    """One course, its session series and its roster (AGENTS.md section 9.8)."""

    required_area = "courses.view"
    template_name = "courses/detail.html"
    context_object_name = "course"
    breadcrumb = "Course detail"

    def get_object(self, queryset=None) -> Course:
        return self.get_course()

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        course = self.object
        now = timezone.localtime()
        enrollments = course.enrollments.select_related("student__programme")
        context.update(
            {
                "page_title": f"{course.code} · {course.title}",
                "page_supporting": (
                    f"{course.lecturer_display} · {course.venue} · {course.schedule_display}"
                ),
                "sessions": [
                    (session, session_planner.session_state(session, now))
                    for session in course.sessions.all()
                ],
                "enrollments": enrollments,
                "enrolled_label": _enrolled_label(enrollments.count()),
                "enrolment_form": EnrolmentForm(course=course),
                "session_form": ClassSessionForm(course=course),
                "edit_url": reverse("course_edit", args=[course.slug]),
            }
        )
        return context


class CourseSessionAddView(CourseScreenMixin, View):
    """`+ Create class`: extend the series, never duplicate it."""

    required_area = "courses.manage"

    def post(self, request, *args: Any, **kwargs: Any):
        course = self.get_course()
        form = ClassSessionForm(request.POST, course=course)
        if not form.is_valid():
            messages.error(request, _first_error(form))
            return redirect(course.get_absolute_url())

        created = session_planner.generate_sessions(
            course, starting=form.cleaned_data["session_date"]
        )
        messages.success(request, _sessions_added_message(course, created))
        logger.info("Sessions extended: %s (+%s) by user=%s", course.code, created, request.user.pk)
        return redirect(course.get_absolute_url())


class CourseEnrolmentView(CourseScreenMixin, View):
    """Add or remove roster membership from the Manage enrolment panel."""

    required_area = "courses.manage"

    def post(self, request, *args: Any, **kwargs: Any):
        course = self.get_course()
        remove = request.POST.get("remove")
        if remove:
            return self._remove(request, course, remove)
        return self._add(request, course)

    def _add(self, request, course: Course):
        form = EnrolmentForm(request.POST, course=course)
        if not form.is_valid():
            messages.error(request, _first_error(form))
            return redirect(course.get_absolute_url())

        students = list(form.cleaned_data["students"])
        Enrollment.objects.bulk_create(
            [Enrollment(course=course, student=student) for student in students],
            ignore_conflicts=True,
        )
        messages.success(
            request,
            f"{len(students)} student{'' if len(students) == 1 else 's'} "
            f"enrolled on {course.code} {course.title}.",
        )
        logger.info(
            "Enrolment added: %s (+%s) by user=%s", course.code, len(students), request.user.pk
        )
        return redirect(course.get_absolute_url())

    def _remove(self, request, course: Course, student_id: str):
        enrollment = get_object_or_404(course.enrollments, student__student_id=student_id)
        name = enrollment.student.full_name
        enrollment.delete()
        messages.success(request, f"{name} was removed from {course.code} {course.title}.")
        logger.info(
            "Enrolment removed: %s from %s by user=%s", student_id, course.code, request.user.pk
        )
        return redirect(course.get_absolute_url())


class CourseDeactivateView(CourseScreenMixin, DetailView):
    """Confirm first, then deactivate. Sessions and enrolments are kept."""

    required_area = "courses.manage"
    template_name = "courses/deactivate.html"
    context_object_name = "course"
    breadcrumb = "Course detail"
    page_title = "Deactivate course"
    page_supporting = "Deactivating keeps every class session and enrolment attached to it."

    def get_object(self, queryset=None) -> Course:
        return self.get_course()

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        course = self.object
        counts = Course.objects.filter(pk=course.pk).aggregate(
            sessions=Count("sessions", distinct=True),
            enrolled=Count("enrollments", distinct=True),
        )
        context.update(
            {
                "confirm_title": f"Deactivate {course.code} {course.title}?",
                "confirm_body": (
                    f"{course.code} will be removed from the active course directory "
                    f"and will no longer appear in the active unit count."
                ),
                "confirm_detail": (
                    f"Its {counts['sessions']} class session"
                    f"{'' if counts['sessions'] == 1 else 's'} and "
                    f"{counts['enrolled']} enrolment"
                    f"{'' if counts['enrolled'] == 1 else 's'} are kept, along with every "
                    "attendance row attached to them. Nothing is deleted."
                ),
                "confirm_action_url": reverse("course_deactivate", args=[course.slug]),
                "cancel_url": course.get_absolute_url(),
            }
        )
        return context

    def post(self, request, *args: Any, **kwargs: Any):
        course = self.get_course()
        course.is_active = False
        course.save(update_fields=["is_active"])
        messages.success(
            request,
            f"{course.code} {course.title} was deactivated. Its class sessions and "
            "enrolments are retained.",
        )
        logger.info("Course deactivated: %s by user=%s", course.code, request.user.pk)
        return redirect(course.get_absolute_url())


def _enrolled_label(count: int) -> str:
    """The count chip beside the Manage enrolment heading."""
    return f"{count} enrolled"


def _sessions_added_message(course: Course, created: int) -> str:
    """Say what happened, including when the answer is "nothing"."""
    if created == 0:
        return (
            f"{course.code} already has a class session on every "
            f"{course.get_weekday_display()} from that date. Nothing was duplicated."
        )
    return (
        f"{created} class session{'' if created == 1 else 's'} added to "
        f"{course.code} {course.title}."
    )


def _first_error(form) -> str:
    for errors in form.errors.values():
        return errors[0]
    return "That form could not be submitted."


def _is_filtered(request) -> bool:
    return any(request.GET.get(key) for key in ("q", "semester", "department"))


def _toolbar_context(request) -> dict[str, Any]:
    """The toolbar component's contract: one search box and two filters.

    No export and no import: courses.png shows neither, and `Import timetable`
    is on the removed-controls list (AGENTS.md section 9.8). The right-hand
    slot stays empty rather than gaining an invented substitute.
    """
    return {
        "toolbar_action": reverse("courses"),
        "toolbar_search": {
            "name": "q",
            "value": request.GET.get("q", ""),
            "label": "Search courses by code or title",
            "placeholder": "Find course or title",
        },
        "toolbar_filters": [
            {
                "name": "semester",
                "label": "Filter by semester",
                "all_label": "All semesters",
                "value": request.GET.get("semester", ""),
                "options": [
                    (semester.pk, str(semester))
                    for semester in Semester.objects.select_related("academic_year")
                ],
            },
            {
                "name": "department",
                "label": "Filter by department",
                "all_label": "All departments",
                "value": request.GET.get("department", ""),
                "options": list(Department.objects.values_list("id", "name")),
            },
        ],
    }
