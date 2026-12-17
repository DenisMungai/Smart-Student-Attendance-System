"""Reference data: the academic structure every other app hangs off.

Build-order step 2. `Course`, `ClassSession` and `Enrollment` are deliberately
absent — they arrive at step 5, once there are students to enrol.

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
