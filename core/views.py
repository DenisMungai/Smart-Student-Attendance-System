"""Placeholder destinations for the nine sidebar links.

Build-order step 1 delivers the shell, not the screens. These views give every
nav link a real page -- real shell, real page header, real empty state naming
the step that delivers it -- so no sidebar link 404s and the shell can be
reviewed against `UI_Design/dashboard.png` before any screen exists.

Each is replaced by its own app's view at the build-order step it names.
"""

from __future__ import annotations

from typing import Any

from django.utils import timezone
from django.views.generic import TemplateView

from core.mixins import RoleRequiredMixin
from core.templatetags.format_tags import academic_date


class PlaceholderView(RoleRequiredMixin, TemplateView):
    """A shell page whose body explains which build-order step fills it."""

    template_name = "placeholder.html"

    nav_key: str = ""
    breadcrumb: str = ""
    eyebrow: str = ""
    title: str = ""
    supporting: str = ""
    build_step: str = ""

    def get_eyebrow(self) -> str:
        return self.eyebrow

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        context.update(
            {
                "nav_key": self.nav_key,
                "breadcrumb_section": self.breadcrumb,
                "page_eyebrow": self.get_eyebrow(),
                "page_title": self.title,
                "page_supporting": self.supporting,
                "build_step": self.build_step,
                "empty_title": f"{self.title} is not built yet",
                "empty_body": (
                    f"The shell, the page header and this panel are real. "
                    f"{self.title} itself is delivered by build-order {self.build_step}. "
                    f"Until then this route exists so no sidebar link leads nowhere."
                ),
            }
        )
        return context


class OverviewView(PlaceholderView):
    required_area = "overview"
    nav_key = "overview"
    breadcrumb = "Overview"
    title = "Attendance at a glance"
    supporting = "A clear operational view of today's teaching activity."
    build_step = "step 7"

    def get_eyebrow(self) -> str:
        today = timezone.localdate()
        return f"{today.strftime('%A')} \u00b7 {academic_date(today)}".upper()


class StudentsView(PlaceholderView):
    required_area = "students.directory"
    nav_key = "students"
    breadcrumb = "Students"
    eyebrow = "STUDENT RECORDS"
    title = "Student directory"
    supporting = "Search, filter and open the students registered in this semester."
    build_step = "step 3"


class LecturersView(PlaceholderView):
    required_area = "lecturers.directory"
    nav_key = "lecturers"
    breadcrumb = "Lecturers"
    eyebrow = "TEACHING STAFF"
    title = "Lecturer management"
    supporting = "Review teaching staff, their departments and the courses they are assigned."
    build_step = "step 4"


class CoursesView(PlaceholderView):
    required_area = "courses.view"
    nav_key = "courses"
    breadcrumb = "Courses & classes"
    eyebrow = "ACADEMIC TIMETABLE"
    title = "Courses and classes"
    supporting = "Maintain courses, their recurrence and the class sessions they generate."
    build_step = "step 5"


class AttendanceView(PlaceholderView):
    required_area = "attendance.register"
    nav_key = "attendance"
    breadcrumb = "Attendance"
    eyebrow = "LIVE REGISTER"
    title = "Attendance register"
    supporting = "Record attendance for a class session, with a full audit trail of every save."
    build_step = "step 6"


class AnalysisView(PlaceholderView):
    required_area = "analysis"
    nav_key = "analysis"
    breadcrumb = "Analysis"
    eyebrow = "PARTICIPATION INSIGHT"
    title = "Attendance analysis"
    supporting = "Participation rates, at-risk students and the warnings raised against them."
    build_step = "step 7"


class ReportsView(PlaceholderView):
    required_area = "reports"
    nav_key = "reports"
    breadcrumb = "Reports"
    eyebrow = "OFFICIAL RECORDS"
    title = "Reports centre"
    supporting = "Generate, preview and archive formal attendance reports."
    build_step = "step 8"


class FaceVerificationView(PlaceholderView):
    required_area = "faces"
    nav_key = "faces"
    breadcrumb = "Face verification"
    eyebrow = "CONSENT-BASED VERIFICATION"
    title = "Face verification desk"
    supporting = "An optional accelerator for marking attendance, never the only method."
    build_step = "step 9"


class SettingsView(PlaceholderView):
    required_area = "settings.profile"
    nav_key = "settings"
    breadcrumb = "Settings"
    eyebrow = "SYSTEM CONFIGURATION"
    title = "Settings"
    supporting = "Your profile, and the attendance policy that governs every calculation."
    build_step = "step 10"
