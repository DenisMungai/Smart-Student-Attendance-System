"""The three reports screens, plus generation, download and re-export.

Views are thin by rule (AGENTS.md section 6): they read the request, hand
already-scoped querysets to `core.services.report_builder`, and render.
Nothing here counts a session, computes a percentage, decides a label or
writes a file -- the builder, the renderers and the model's `record` manager
do those, and each of them is testable without an HTTP request.

Two layers guard every route (AGENTS.md section 11). `RoleRequiredMixin`
reads the matrix cell `reports`, which already lists ADMIN, FACULTY
COORDINATOR and LECTURER-own; the querysets decide which courses a report
may cover and which archived reports exist at all. A lecturer who edits a
report id in the URL gets a 404 from their own queryset, not someone else's
students.

The download view is the only way to read a generated file: report files
live outside `MEDIA_ROOT` and are on no URL map of their own (section 17).
"""

from __future__ import annotations

import logging
from typing import Any

from django.contrib import messages
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.views.generic import ListView, TemplateView, View

from apps.academics.models import Department
from apps.policy.models import SystemPolicy
from apps.reports.forms import ReportFilterForm, ReportRequestForm
from apps.reports.models import GeneratedReport
from core.forms import focus_first_error
from core.mixins import RoleRequiredMixin
from core.services import analysis, exports, report_builder, report_files

logger = logging.getLogger(__name__)

#: The directories' page size, which the archive follows (prompt decision D3).
PAGE_SIZE = 25

#: How many rows the Recent generated reports panel lists before the archive.
RECENT_LIMIT = 5

#: What each card says under its heading. The first card's line names the
#: resolved period in words, so the retitling the period selector performs is
#: never silent (prompt decision D1).
CARD_DESCRIPTIONS: dict[str, str] = {
    report_builder.DAILY: "Class-by-class presence for {period}.",
    report_builder.WEEKLY: "Class-by-class presence for {period}.",
    report_builder.MONTHLY: "Class-by-class presence for {period}.",
    report_builder.COURSE: "Performance by course, lecturer and session.",
    report_builder.STUDENT: "Detailed attendance history and status.",
}


class ReportScreenMixin(RoleRequiredMixin):
    """Shell context and the scoped querysets every reports route shares."""

    required_area = "reports"
    nav_key = "reports"
    breadcrumb = "Reports"
    page_eyebrow = "REPORTING CENTRE"
    page_title = ""
    page_supporting = ""

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        context.setdefault("nav_key", self.nav_key)
        context.setdefault("breadcrumb_section", self.breadcrumb)
        context.setdefault("page_eyebrow", self.page_eyebrow)
        context.setdefault("page_title", self.page_title)
        context.setdefault("page_supporting", self.page_supporting)
        return context

    def scoped_courses(self):
        return analysis.scoped_courses(self.request.user, own_scoped=self.is_own_scoped())

    def scoped_students(self):
        return analysis.scoped_students(self.request.user, own_scoped=self.is_own_scoped())

    def scoped_departments(self):
        """Only the departments this user's courses actually belong to."""
        return Department.objects.filter(
            pk__in=self.scoped_courses().values("department_id")
        ).order_by("name")

    def scoped_reports(self):
        return GeneratedReport.objects.visible_to(
            self.request.user, own_scoped=self.is_own_scoped()
        )

    def get_report(self) -> GeneratedReport:
        return get_object_or_404(self.scoped_reports(), pk=self.kwargs["pk"])

    def form_kwargs(self) -> dict[str, Any]:
        return {
            "departments": self.scoped_departments(),
            "courses": self.scoped_courses().order_by("code"),
            "students": self.scoped_students().order_by("full_name"),
        }


class ReportsCentreView(ReportScreenMixin, TemplateView):
    """`/reports/` -- the filter panel, the three cards and the recent panel.

    GET reads the filter panel out of the query string, so a chosen period is
    a real URL and survives a reload. POST is a card's Generate button, and
    an invalid one re-renders this same page with the error under the field
    that caused it rather than redirecting the mistake away.
    """

    template_name = "reports/reports.html"
    page_title = "Attendance reports"
    page_supporting = "Generate official records for review, faculty meetings and student support"

    #: Set only when a Generate post failed validation.
    invalid: ReportRequestForm | None = None

    def post(self, request, *args: Any, **kwargs: Any):
        form = ReportRequestForm(request.POST, **self.form_kwargs())
        if not form.is_valid():
            focus_first_error(form)
            self.invalid = form
            return self.render_to_response(self.get_context_data())

        report = self.generate(form)
        messages.success(
            request,
            f"{report.name} generated as {report.format}. "
            "It is in the archive and ready to download.",
        )
        return redirect(report.get_absolute_url())

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        shared = self.form_kwargs()
        filters = ReportFilterForm(
            self.request.POST or self.request.GET or None,
            departments=shared["departments"],
            courses=shared["courses"],
        )
        period = report_builder.resolve_period(filters.period_key, timezone.localdate())
        context.update(
            {
                "filters": filters,
                "period": period,
                "cards": self.cards(period, shared),
                "recent": list(self.scoped_reports()[:RECENT_LIMIT]),
                "archive_url": reverse("report_archive"),
                "reports_url": reverse("reports"),
                "carried": self.carried(filters),
                "lecturer_scoped": self.is_own_scoped(),
            }
        )
        return context

    def cards(self, period: report_builder.Period, shared: dict[str, Any]) -> list[dict[str, Any]]:
        """The three cards of `UI_Design/reports.png`, left to right.

        The first takes its identity from the period selector, so all five
        report types are reachable without inventing a fourth card.
        """
        types = (period.report_type, report_builder.COURSE, report_builder.STUDENT)
        return [
            {
                "report_type": report_type,
                "title": report_builder.TYPE_TITLES[report_type],
                "description": CARD_DESCRIPTIONS[report_type].format(period=period.words),
                "needs_student": report_type == report_builder.STUDENT,
                "form": self.card_form(report_type, shared),
                "has_errors": self.is_invalid_card(report_type),
            }
            for report_type in types
        ]

    def card_form(self, report_type: str, shared: dict[str, Any]) -> ReportRequestForm:
        if self.is_invalid_card(report_type):
            return self.invalid
        return ReportRequestForm(**shared)

    def is_invalid_card(self, report_type: str) -> bool:
        return self.invalid is not None and self.invalid.data.get("report_type") == report_type

    def generate(self, form: ReportRequestForm) -> GeneratedReport:
        """Build, render and record -- one row and one file, in that order."""
        report = GeneratedReport.objects.record(
            data=self.build(form),
            actor=self.request.user,
            file_format=form.cleaned_data["format"],
        )
        logger.info(
            "Report generated: user=%s type=%s scope=%s format=%s",
            self.request.user.pk,
            report.report_type,
            report.scope_label,
            report.format,
        )
        return report

    def build(self, form: ReportRequestForm) -> report_builder.ReportData:
        """Narrow this user's scope by the chosen filters, then build."""
        chosen = form.cleaned_data
        period = report_builder.resolve_period(chosen["period"], timezone.localdate())
        policy = SystemPolicy.load()
        courses, students = report_builder.narrow(
            self.scoped_courses(),
            self.scoped_students(),
            department=chosen["department"],
            course=chosen["course"],
        )
        scope = report_builder.scope_for(
            period=period,
            department=chosen["department"],
            course=chosen["course"],
            student=chosen["student"],
            own_scoped=self.is_own_scoped(),
            actor=self.request.user,
        )
        return report_builder.build(
            report_type=chosen["report_type"],
            period=period,
            courses=courses,
            students=students,
            student=chosen["student"],
            scope_label=scope["label"],
            scope=scope,
            institution=policy.institution_name,
            generated_by=exports.generated_by_label(self.request.user),
            generated_at=timezone.localtime(),
            policy=policy,
        )

    @staticmethod
    def carried(filters: ReportFilterForm) -> dict[str, str]:
        """The filter values each card's POST carries forward, as hidden inputs."""
        values = {"period": filters.period_key}
        for name in ("department", "course"):
            chosen = filters.chosen(name)
            if chosen is not None:
                values[name] = str(chosen.pk)
        return values


class ReportPreviewView(ReportScreenMixin, TemplateView):
    """`/reports/<pk>/` -- the stored report, on screen (reportPreview.png).

    Rendered from `GeneratedReport.payload`, never from a fresh query. A
    report issued on 3 November must still say what it said on 3 November
    after November's registers are saved; re-querying here would quietly
    rewrite an official record (prompt decision D6).
    """

    template_name = "reports/preview.html"
    breadcrumb = "Report preview"
    page_eyebrow = "GENERATED REPORT"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        report = self.get_report()
        data = report_builder.ReportData.from_payload(report.payload)
        alternate = (
            GeneratedReport.Format.PDF
            if report.format == GeneratedReport.Format.XLSX
            else GeneratedReport.Format.XLSX
        )
        context.update(
            {
                "page_title": report.name,
                "page_supporting": data.supporting,
                "report": report,
                "data": data,
                "download_url": report.download_url,
                "alternate_format": alternate,
                "alternate_url": reverse("report_export", args=[report.pk, alternate]),
                "archive_url": reverse("report_archive"),
            }
        )
        return context


class ReportDownloadView(ReportScreenMixin, View):
    """`/reports/<pk>/download/` -- the stored file, and the only way to it.

    Signed out this redirects to login, and a role out of scope gets a 404
    from its own queryset. The file itself is under `REPORT_STORAGE_ROOT`,
    outside `MEDIA_ROOT`, so there is no second path to it to secure.
    """

    def get(self, request, *args: Any, **kwargs: Any) -> FileResponse:
        report = self.get_report()
        logger.info("Report downloaded: user=%s report=%s", request.user.pk, report.pk)
        return FileResponse(
            report.file.open("rb"),
            as_attachment=True,
            filename=report.file.name.rsplit("/", 1)[-1],
            content_type=report_files.FILE_TYPES[report.format][1],
        )


class ReportExportView(ReportScreenMixin, View):
    """`/reports/<pk>/export/<format>/` -- the same report, another format.

    Re-rendered from the stored payload, so the XLSX a reader exports cannot
    disagree with the PDF beside it. No new `GeneratedReport` row is written:
    this is the same report, read differently, not a second generation.
    """

    def get(self, request, *args: Any, **kwargs: Any) -> HttpResponse:
        report = self.get_report()
        file_format = self.kwargs["file_format"].upper()
        if file_format not in report_files.FILE_TYPES:
            raise Http404("No such report format.")

        data = report_builder.ReportData.from_payload(report.payload)
        filename = report_files.filename_for(data, file_format)
        response = HttpResponse(
            report_files.render(data, file_format),
            content_type=report_files.FILE_TYPES[file_format][1],
        )
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        logger.info(
            "Report re-exported: user=%s report=%s format=%s",
            request.user.pk,
            report.pk,
            file_format,
        )
        return response


class ReportArchiveView(ReportScreenMixin, ListView):
    """`/reports/archive/` -- every generated report, filterable and paged.

    No screenshot exists for this screen, so it introduces no new visual
    language: page header, toolbar, data table and the directories' pagination
    at 25, exactly as the register audit screen does (prompt decision D3).
    """

    template_name = "reports/archive.html"
    context_object_name = "reports"
    paginate_by = PAGE_SIZE
    breadcrumb = "Report archive"
    page_title = "Generated report archive"
    page_supporting = "Every report this registry has generated, newest first."

    def get_queryset(self):
        return (
            self.scoped_reports()
            .matching(self.request.GET.get("q", ""))
            .of_format(self.request.GET.get("format", ""))
            .of_type(self.request.GET.get("type", ""))
        )

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        context.update(
            {
                "is_filtered": any(self.request.GET.get(name) for name in ("q", "format", "type")),
                "reports_url": reverse("reports"),
                "reset_url": reverse("report_archive"),
                "toolbar_action": reverse("report_archive"),
                "toolbar_search": {
                    "name": "q",
                    "value": self.request.GET.get("q", ""),
                    "label": "Search generated reports by name",
                    "placeholder": "Search reports",
                },
                "toolbar_filters": [
                    {
                        "name": "format",
                        "value": self.request.GET.get("format", ""),
                        "label": "Filter by file format",
                        "all_label": "All formats",
                        "options": GeneratedReport.Format.choices,
                    },
                    {
                        "name": "type",
                        "value": self.request.GET.get("type", ""),
                        "label": "Filter by report type",
                        "all_label": "All report types",
                        "options": GeneratedReport.Type.choices,
                    },
                ],
            }
        )
        return context
