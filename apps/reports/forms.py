"""What a Generate button posts, and what makes that post coherent.

The filter panel on `UI_Design/reports.png` is a GET form -- changing the
period changes the page, not the database. This form is what each report
card's Generate button posts: the three filters carried forward, plus the
card's own report type and its format selector.

Validation is the form's job, not the view's (AGENTS.md section 14). Two
things can be incoherent and both render as an inline field error rather than
a silent empty report: an individual student record with nobody chosen, and
a course or student that is not inside the querysets the signed-in user may
see. The second is a security check expressed as validation -- the choices
are built from the scoped querysets, so a posted id outside them is simply
not a valid choice.
"""

from __future__ import annotations

from typing import Any

from django import forms
from django.db.models import QuerySet

from apps.academics.models import Course, Department
from apps.reports.models import GeneratedReport
from apps.students.models import Student
from core.services.report_builder import DEFAULT_PERIOD, PERIOD_CHOICES, STUDENT

#: `UI_Design/reports.png` shows the closed pill reading "Report period:
#: This month", so the prefix belongs to the option text -- a native
#: select renders only its selected option, and the pill has no room for a
#: separate visible label. Each option stays self-describing when the list
#: is open, which is what a screen reader announces.
PERIOD_FIELD_CHOICES: list[tuple[str, str]] = [
    (key, f"Report period: {label}") for key, label in PERIOD_CHOICES
]


class ReportFilterForm(forms.Form):
    """The three pill selects across the filter panel. GET, never POST."""

    period = forms.ChoiceField(
        label="Report period",
        choices=PERIOD_FIELD_CHOICES,
        initial=DEFAULT_PERIOD,
        required=False,
    )
    department = forms.ModelChoiceField(
        label="Department",
        queryset=Department.objects.none(),
        required=False,
        empty_label="All departments",
    )
    course = forms.ModelChoiceField(
        label="Course unit",
        queryset=Course.objects.none(),
        required=False,
        empty_label="All courses",
    )

    def __init__(
        self,
        *args: Any,
        departments: QuerySet[Department],
        courses: QuerySet[Course],
        **kwargs: Any,
    ) -> None:
        super().__init__(*args, **kwargs)
        self.fields["department"].queryset = departments
        self.fields["course"].queryset = courses
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "pill-select")

    @property
    def period_key(self) -> str:
        """The chosen period, or the default. Never raises on a junk query string."""
        if self.is_valid():
            return self.cleaned_data.get("period") or DEFAULT_PERIOD
        return DEFAULT_PERIOD

    def chosen(self, name: str) -> Any:
        return self.cleaned_data.get(name) if self.is_valid() else None


class ReportRequestForm(ReportFilterForm):
    """One report card's Generate: the filters, the type and the format."""

    report_type = forms.ChoiceField(choices=GeneratedReport.Type.choices)
    format = forms.ChoiceField(
        label="Format",
        choices=GeneratedReport.Format.choices,
        initial=GeneratedReport.Format.PDF,
    )
    student = forms.ModelChoiceField(
        label="Student",
        queryset=Student.objects.none(),
        required=False,
        empty_label="Choose a student",
    )

    def __init__(self, *args: Any, students: QuerySet[Student], **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.fields["student"].queryset = students
        self.fields["format"].widget.attrs.setdefault("class", "report-card__select")
        self.fields["student"].widget.attrs.setdefault("class", "report-card__select")

    def clean(self) -> dict[str, Any]:
        cleaned = super().clean()
        if cleaned.get("report_type") == STUDENT and cleaned.get("student") is None:
            self.add_error(
                "student",
                "Choose the student this record is about. An individual record "
                "cannot be generated for the whole registry.",
            )
        return cleaned
