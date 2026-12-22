"""The overview dashboard, the analysis screen, and what is still a placeholder.

Build-order step 1 gave every sidebar link a real page so none of them 404ed
before its screen existed. Steps 3 to 6 replaced students, lecturers, courses
and the attendance register with their own apps' views; step 7 replaces the
last two Insights placeholders here — `OverviewView`
(`UI_Design/dashboard.png`) and `AnalysisView` (`UI_Design/analytics.png`).

Reports, face verification and settings are still `PlaceholderView`, which is
why that class stays.

Both real views are thin by rule (AGENTS.md section 6): they read the request,
call `core.services.analysis`, and render. Nothing here computes a
percentage, and nothing re-checks a role by hand — `RoleRequiredMixin` reads
the matrix and the service's querysets narrow what an own-scoped lecturer
sees.
"""

from __future__ import annotations

import csv
import logging
from typing import Any

from django.http import HttpResponse
from django.urls import reverse
from django.utils import timezone
from django.views.generic import TemplateView

from core.mixins import RoleRequiredMixin
from core.services import analysis, exports
from core.services.academic_calendar import current_semester
from core.templatetags.format_tags import academic_date

logger = logging.getLogger(__name__)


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


class ScreenView(RoleRequiredMixin, TemplateView):
    """Shell context for a screen this module owns."""

    nav_key: str = ""
    breadcrumb: str = ""
    eyebrow: str = ""
    title: str = ""
    supporting: str = ""

    def get_eyebrow(self) -> str:
        return self.eyebrow

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        context.setdefault("nav_key", self.nav_key)
        context.setdefault("breadcrumb_section", self.breadcrumb)
        context.setdefault("page_eyebrow", self.get_eyebrow())
        context.setdefault("page_title", self.title)
        context.setdefault("page_supporting", self.supporting)
        return context


class OverviewView(ScreenView):
    """The dashboard (UI_Design/dashboard.png)."""

    required_area = "overview"
    template_name = "overview.html"
    nav_key = "overview"
    breadcrumb = "Overview"
    title = "Attendance at a glance"
    supporting = "A clear operational view of today's teaching activity."

    def get_eyebrow(self) -> str:
        today = timezone.localdate()
        return f"{today.strftime('%A')} \u00b7 {academic_date(today)}".upper()

    def get_screen(self) -> analysis.OverviewScreen:
        return analysis.overview_screen(
            self.request.user,
            own_scoped=self.is_own_scoped(),
            now=timezone.localtime(),
        )

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        context["screen"] = kwargs.get("screen") or self.get_screen()
        context["export_url"] = reverse("overview_export")
        context["register_url"] = reverse("attendance")
        context["courses_url"] = reverse("courses")
        return context


class OverviewExportView(OverviewView):
    """`Export summary` — CSV of exactly what the dashboard shows."""

    def get(self, request, *args: Any, **kwargs: Any) -> HttpResponse:
        now = timezone.localtime()
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = (
            f'attachment; filename="attendance-summary-{now.date().isoformat()}.csv"'
        )
        csv.writer(response).writerows(
            exports.safe_rows(
                analysis.overview_csv_rows(
                    request.user,
                    own_scoped=self.is_own_scoped(),
                    now=now,
                    screen=self.get_screen(),
                )
            )
        )
        logger.info("Dashboard summary exported by user=%s", request.user.pk)
        return response


class AnalysisView(ScreenView):
    """The analysis screen (UI_Design/analytics.png)."""

    required_area = "analysis"
    template_name = "analysis/analysis.html"
    nav_key = "analysis"
    breadcrumb = "Attendance analysis"
    eyebrow = "INSIGHTS"
    title = "Attendance analysis"
    supporting = "A semester view of participation, risk and course performance"

    def get_screen(self) -> analysis.AnalysisScreen:
        return analysis.analysis_screen(
            self.request.user,
            own_scoped=self.is_own_scoped(),
            today=timezone.localdate(),
            comparison=analysis.semester_for(
                self.request.GET.get("semester", ""), current_semester()
            ),
        )

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        screen = kwargs.get("screen") or self.get_screen()
        context.update(
            {
                "screen": screen,
                "export_url": reverse("analysis_export"),
                "warnings_url": reverse("warnings"),
                "compare_url": analysis.compare_url(screen.comparison, screen.semesters),
                "reset_url": reverse("analysis"),
            }
        )
        return context


class AnalysisExportView(AnalysisView):
    """`Download analysis` — CSV honouring the chosen comparison semester."""

    def get(self, request, *args: Any, **kwargs: Any) -> HttpResponse:
        now = timezone.localtime()
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = (
            f'attachment; filename="attendance-analysis-{now.date().isoformat()}.csv"'
        )
        csv.writer(response).writerows(
            exports.safe_rows(
                analysis.analysis_csv_rows(
                    request.user,
                    own_scoped=self.is_own_scoped(),
                    now=now,
                    screen=self.get_screen(),
                )
            )
        )
        logger.info("Attendance analysis exported by user=%s", request.user.pk)
        return response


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
