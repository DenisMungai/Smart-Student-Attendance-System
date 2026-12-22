"""The course, class-session and enrolment forms.

Django `ModelForm`s, never hand-built fields in the template (AGENTS.md
section 14). Three things are decided here rather than in a view:

* **`Class date` is the first class session.** `courseCreate.png` collects one
  date; `Course.weekday` is derived from it and the series is generated from
  it to the semester end (design doc decision 10). That is what reconciles the
  single date on the form with the `Mon · 10:00–12:00` recurrence the
  directory shows.
* **Time inputs are 24-hour.** The screenshot reads `08:00 AM`, but the UI
  spec states the screenshot set is internally inconsistent and an
  implementation must choose one convention; design doc decision 3 and
  AGENTS.md section 10.7 choose 24-hour, which `<input type="time">` renders.
  Field position, label and asterisk still match the screenshot exactly.
* **Department is not asked for.** `courseCreate.png` has no department field,
  so `Course.save()` derives it from the assigned lecturer. A lecturer with no
  department is refused here, with the error on the lecturer field.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from django import forms
from django.utils.text import slugify

from apps.academics.models import AcademicYear, Course, Semester
from apps.students.models import Student
from core.services import session_planner
from core.templatetags.format_tags import academic_date

#: Placeholders transcribed verbatim from UI_Design/courseCreate.png.
PLACEHOLDERS: dict[str, str] = {
    "code": "CSC 101",
    "title": "Introduction to Computer Science",
    "expected_enrollment": "92 students",
}

#: The gold notice under the form grid, transcribed from the screenshot.
FORM_NOTICE = (
    "The class session will appear in the attendance register on its scheduled "
    "date. You can add additional sessions after creating the course."
)


def _style(form: forms.Form) -> None:
    """Assign the widget classes, exactly as `StudentForm` does."""
    for name, field in form.fields.items():
        if isinstance(field.widget, forms.SelectMultiple):
            field.widget.attrs["class"] = "field__multiselect"
        elif isinstance(field.widget, forms.Select):
            field.widget.attrs["class"] = "field__select"
        else:
            field.widget.attrs["class"] = "field__input"
        if name in PLACEHOLDERS:
            field.widget.attrs["placeholder"] = PLACEHOLDERS[name]


class CourseForm(forms.ModelForm):
    """Create or edit a course unit. Field order follows courseCreate.png."""

    # Not a model field: the form collects the first session, and the model
    # stores the weekday that date falls on.
    class_date = forms.DateField(
        label="Class date",
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    # Shown because the screenshot shows it. It constrains the semester
    # choice; the semester itself is what the course stores.
    academic_year = forms.ModelChoiceField(
        label="Academic year",
        queryset=AcademicYear.objects.all(),
        empty_label="Select an academic year",
    )

    class Meta:
        model = Course
        fields = [
            "code",
            "title",
            "lecturer",
            "venue",
            "semester",
            "start_time",
            "end_time",
            "expected_enrollment",
        ]
        labels = {
            "code": "Course code",
            "title": "Course title",
            "lecturer": "Assigned lecturer",
            "venue": "Class venue",
            "semester": "Semester",
            "start_time": "Starting time",
            "end_time": "Ending time",
            "expected_enrollment": "Expected enrollment",
        }
        widgets = {
            "start_time": forms.TimeInput(attrs={"type": "time"}),
            "end_time": forms.TimeInput(attrs={"type": "time"}),
        }

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)

        self.fields["lecturer"].empty_label = "Select a lecturer"
        self.fields["lecturer"].label_from_instance = _lecturer_label
        self.fields["semester"].queryset = Semester.objects.select_related("academic_year")
        self.fields["semester"].empty_label = "Select a semester"
        # No asterisk on Expected enrollment in the screenshot.
        self.fields["expected_enrollment"].required = False

        if self.instance.pk:
            self.fields["academic_year"].initial = self.instance.semester.academic_year_id
            self.fields["class_date"].initial = session_planner.first_session_date(self.instance)

        _style(self)

        self.sessions_created = 0

    def clean_code(self) -> str:
        """Normalise the code, and refuse one whose slug is already taken.

        Two codes can differ and still slugify alike (`CSC 214`, `CSC-214`).
        The slug is the URL, so the collision has to surface under the field
        rather than as an IntegrityError.
        """
        code = " ".join(self.cleaned_data["code"].split())
        clash = Course.objects.filter(slug=slugify(code))
        if self.instance.pk:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise forms.ValidationError("A course with this code already exists.")
        return code

    def clean_title(self) -> str:
        return " ".join(self.cleaned_data["title"].split())

    def clean_lecturer(self):
        lecturer = self.cleaned_data["lecturer"]
        if lecturer.department_id is None:
            raise forms.ValidationError(
                f"{lecturer.full_name} has no department. A course takes its department "
                "from its lecturer, so set one on the lecturer's record first."
            )
        return lecturer

    def clean(self) -> dict[str, Any]:
        """The three rules that need more than one field to decide."""
        cleaned = super().clean()
        start, end = cleaned.get("start_time"), cleaned.get("end_time")
        if start and end and end <= start:
            self.add_error("end_time", "The ending time must be later than the starting time.")

        semester, year = cleaned.get("semester"), cleaned.get("academic_year")
        if semester and year and semester.academic_year_id != year.pk:
            self.add_error(
                "semester",
                f"{semester.label} does not belong to {year.label}. "
                "Choose a semester from the academic year above.",
            )

        class_date = cleaned.get("class_date")
        if semester and class_date and not _inside(semester, class_date):
            self.add_error("class_date", _outside_semester_message(semester))
        return cleaned

    def save(self, commit: bool = True) -> Course:
        """Set the weekday from the class date, then lay down the series."""
        course = super().save(commit=False)
        class_date = self.cleaned_data["class_date"]
        course.weekday = class_date.weekday()
        if not commit:
            return course

        course.save()
        self.sessions_created = session_planner.generate_sessions(course, starting=class_date)
        return course


class ClassSessionForm(forms.Form):
    """One date for `+ Create class`: it extends the series from that date."""

    session_date = forms.DateField(
        label="First date of the new sessions",
        widget=forms.DateInput(attrs={"type": "date"}),
    )

    def __init__(self, *args: Any, course: Course, **kwargs: Any) -> None:
        self.course = course
        super().__init__(*args, **kwargs)
        _style(self)

    def clean_session_date(self) -> dt.date:
        session_date = self.cleaned_data["session_date"]
        semester = self.course.semester
        if not _inside(semester, session_date):
            raise forms.ValidationError(_outside_semester_message(semester))
        return session_date


class EnrolmentForm(forms.Form):
    """Add active students to a course's roster, from the Manage enrolment panel."""

    students = forms.ModelMultipleChoiceField(
        label="Students to enrol",
        queryset=Student.objects.none(),
        widget=forms.SelectMultiple(attrs={"size": 8}),
    )

    def __init__(self, *args: Any, course: Course, **kwargs: Any) -> None:
        self.course = course
        super().__init__(*args, **kwargs)
        self.fields["students"].queryset = available_students(course)
        _style(self)


def available_students(course: Course):
    """Active students not already enrolled on this course."""
    return (
        Student.objects.filter(status=Student.Status.ACTIVE)
        .exclude(enrollments__course=course)
        .select_related("programme")
    )


def _lecturer_label(lecturer) -> str:
    """`Dr. Elias Mwangi` in the select, matching the directory column."""
    return f"{lecturer.title} {lecturer.full_name}".strip()


def _inside(semester: Semester, day: dt.date) -> bool:
    return semester.start_date <= day <= semester.end_date


def _outside_semester_message(semester: Semester) -> str:
    """Name the semester's dates, so the refusal says what would be accepted."""
    return (
        f"{semester.label} runs from {academic_date(semester.start_date)} to "
        f"{academic_date(semester.end_date)}. Choose a date inside it."
    )
