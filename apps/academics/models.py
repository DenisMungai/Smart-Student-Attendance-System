"""The academic structure every other app hangs off.

Build-order step 2 delivered the reference data; step 5 added `Course`,
`ClassSession` and `Enrollment`, the three models that lecturer assignment,
the attendance register, analysis and reports all hang off.

Two rules shape this module:

* Deletion is always `PROTECT`. Attendance history must survive the removal of
  a programme or a semester (AGENTS.md section 8), so a reference row that is
  still referenced cannot be deleted at all.
* "Current" is enforced by the database, not by convention. A second current
  semester would silently split every figure in the application between two
  periods, so a partial unique index refuses it outright.
"""

from __future__ import annotations

from django.db import models
from django.db.models import F, Q
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify

from core.templatetags.format_tags import clock


class Department(models.Model):
    """A teaching department. Brief A.5 and B.3."""

    name = models.CharField(max_length=120, unique=True)
    code = models.CharField(max_length=16, unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Programme(models.Model):
    """A course of study a student is registered on. Brief A.4."""

    name = models.CharField(max_length=120)
    code = models.CharField(max_length=16, unique=True)
    department = models.ForeignKey(
        Department,
        on_delete=models.PROTECT,
        related_name="programmes",
    )

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["department", "name"],
                name="unique_programme_name_per_department",
            )
        ]

    def __str__(self) -> str:
        return self.name


class AcademicYear(models.Model):
    """An academic year, e.g. 2026/27. Brief C.9."""

    label = models.CharField(max_length=16, unique=True)
    start_date = models.DateField()
    end_date = models.DateField()
    is_current = models.BooleanField(default=False)

    class Meta:
        ordering = ["-start_date"]
        constraints = [
            models.CheckConstraint(
                condition=Q(end_date__gt=F("start_date")),
                name="academic_year_ends_after_it_starts",
            ),
            models.UniqueConstraint(
                fields=["is_current"],
                condition=Q(is_current=True),
                name="only_one_current_academic_year",
            ),
        ]

    def __str__(self) -> str:
        return self.label

    @property
    def display_label(self) -> str:
        """The sidebar footer's first line, as in dashboard.png."""
        return f"Academic Year {self.label}"


class Semester(models.Model):
    """A semester within an academic year. Brief C.8."""

    academic_year = models.ForeignKey(
        AcademicYear,
        on_delete=models.PROTECT,
        related_name="semesters",
    )
    label = models.CharField(max_length=32)
    start_date = models.DateField()
    end_date = models.DateField()
    is_current = models.BooleanField(default=False)

    class Meta:
        ordering = ["-start_date"]
        constraints = [
            models.CheckConstraint(
                condition=Q(end_date__gt=F("start_date")),
                name="semester_ends_after_it_starts",
            ),
            models.UniqueConstraint(
                fields=["academic_year", "label"],
                name="unique_semester_label_per_year",
            ),
            models.UniqueConstraint(
                fields=["is_current"],
                condition=Q(is_current=True),
                name="only_one_current_semester",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.label} · {self.academic_year.label}"


#: Teaching rooms, transcribed from courses.png and courseCreate.png.
VENUE_CHOICES: list[tuple[str, str]] = [
    (venue, venue) for venue in ("LT 1", "LT 2", "LT 3", "Lab 1", "Lab 2", "B14")
]

#: 0 = Monday, matching `datetime.date.weekday()`. The short labels are what
#: the directory's schedule column shows: "Mon · 10:00–12:00".
WEEKDAY_CHOICES: list[tuple[int, str]] = [
    (0, "Mon"),
    (1, "Tue"),
    (2, "Wed"),
    (3, "Thu"),
    (4, "Fri"),
    (5, "Sat"),
    (6, "Sun"),
]


class Course(models.Model):
    """A course unit and its weekly recurrence. Brief C.

    The recurrence lives here rather than on each session because it is what
    `courses.png` shows in a single cell and what generates the session
    series; a session is then one concrete occurrence of it.

    `department` is derived, never asked for: `courseCreate.png` has no
    department field, and the assigned lecturer already carries one.
    """

    code = models.CharField(
        max_length=16,
        unique=True,
        error_messages={"unique": "A course with this code already exists."},
    )
    # The code contains a space, so it cannot be the URL segment itself. The
    # slug is derived from it and never edited: `code` stays exactly as the
    # screenshot shows it and is what renders.
    slug = models.SlugField(max_length=24, unique=True)
    title = models.CharField(max_length=160)
    lecturer = models.ForeignKey(
        "accounts.StaffUser",
        on_delete=models.PROTECT,
        related_name="courses",
        limit_choices_to={"role": "LECTURER"},
    )
    department = models.ForeignKey(
        Department,
        on_delete=models.PROTECT,
        related_name="courses",
    )
    semester = models.ForeignKey(
        Semester,
        on_delete=models.PROTECT,
        related_name="courses",
    )
    venue = models.CharField(max_length=32, choices=VENUE_CHOICES)
    weekday = models.IntegerField(choices=WEEKDAY_CHOICES)
    start_time = models.TimeField()
    end_time = models.TimeField()
    # The planning figure the form collects. It is never what the directory's
    # "Enrolled" column shows -- that column counts real `Enrollment` rows.
    expected_enrollment = models.PositiveIntegerField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["code"]
        constraints = [
            models.CheckConstraint(
                condition=Q(end_time__gt=F("start_time")),
                name="course_ends_after_it_starts",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.code} · {self.title}"

    def save(self, *args, **kwargs):
        """Derive the two fields the form never asks for (assumptions 4, 9)."""
        self.slug = slugify(self.code)
        if self.lecturer_id and self.lecturer.department_id:
            self.department = self.lecturer.department
        super().save(*args, **kwargs)

    def get_absolute_url(self) -> str:
        return reverse("course_detail", args=[self.slug])

    @property
    def schedule_display(self) -> str:
        """`Mon · 10:00–12:00`, exactly as the directory's Schedule column reads.

        The directory, the course detail grid and the lecturer profile all read
        this one property, so the string cannot drift between screens.
        """
        return f"{self.get_weekday_display()} · {clock(self.start_time)}–{clock(self.end_time)}"

    @property
    def lecturer_display(self) -> str:
        """`Dr. Elias Mwangi`, as courses.png shows it.

        Delegates to `StaffUser.display_name` so this column and the lecturer
        directory cannot write the same person's name two ways.
        """
        return self.lecturer.display_name


class ClassSession(models.Model):
    """One concrete occurrence of a course's weekly slot. Brief C.5–C.7.

    `status` is stored because `CANCELLED` and a manually completed session
    have to persist. "Live now" is **not** stored: it is computed from the
    session window against the clock in `core.services.session_planner`, so no
    sweep job is needed to keep the directory honest.
    """

    class Status(models.TextChoices):
        SCHEDULED = "SCHEDULED", "Scheduled"
        LIVE = "LIVE", "Live"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    course = models.ForeignKey(
        Course,
        on_delete=models.PROTECT,
        related_name="sessions",
    )
    session_date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    venue = models.CharField(max_length=32)
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.SCHEDULED,
    )

    class Meta:
        ordering = ["session_date", "start_time"]
        constraints = [
            # What makes regeneration idempotent: `+ Create class` extends a
            # series rather than duplicating it.
            models.UniqueConstraint(
                fields=["course", "session_date"],
                name="one_session_per_course_per_day",
            ),
            models.CheckConstraint(
                condition=Q(end_time__gt=F("start_time")),
                name="session_ends_after_it_starts",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.course.code} · {self.session_date.isoformat()}"

    @property
    def time_display(self) -> str:
        """`10:00–12:00`, 24-hour (AGENTS.md section 10.7)."""
        return f"{clock(self.start_time)}–{clock(self.end_time)}"


class Enrollment(models.Model):
    """A student's membership of a course. The only origin of a roster."""

    student = models.ForeignKey(
        "students.Student",
        on_delete=models.PROTECT,
        related_name="enrollments",
    )
    course = models.ForeignKey(
        Course,
        on_delete=models.PROTECT,
        related_name="enrollments",
    )
    enrolled_on = models.DateField(default=timezone.localdate)

    class Meta:
        ordering = ["student__full_name"]
        constraints = [
            models.UniqueConstraint(
                fields=["student", "course"],
                name="one_enrollment_per_student_per_course",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.student.student_id} → {self.course.code}"
