"""Counting what is stored, for every screen that shows a percentage.

`core.services.attendance_stats` owns the formula; this module owns the four
numbers the formula is given. Keeping them apart is what lets the rate exist
in exactly one function while the question "which sessions count?" is answered
once, here.

Two decisions:

* **The denominator comes from `ClassSession`, not from the record count.**
  AGENTS.md section 10.2 fixes `rate = (present + late) / (total − excused)`,
  and `total` is how many sessions the student could have attended — every
  elapsed, uncancelled session of a course they are enrolled on. Counting
  records instead would score a student on the registers somebody happened to
  save, which is not the same question.
* **Counting is batched, never per row.** `summaries_for` answers a whole
  directory page in two queries; `summary_for` is the single-student case
  built on it. A query per student on a directory table is a defect
  (AGENTS.md section 18).
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from django.db.models import Count, Q, QuerySet
from django.utils import timezone

from apps.academics.models import ClassSession, Semester
from apps.attendance.models import AttendanceRecord
from apps.students.models import Student
from core.services.attendance_stats import attendance_percentage

Status = AttendanceRecord.Status

#: The shape every caller of `attendance_summary` already expects.
EMPTY_SUMMARY: dict[str, int] = {"present": 0, "late": 0, "excused": 0, "total": 0}


@dataclass(frozen=True)
class SessionCounts:
    """One student's counted semester, in the rate formula's own terms."""

    present: int = 0
    late: int = 0
    excused: int = 0
    total: int = 0

    def as_dict(self) -> dict[str, int]:
        return {
            "present": self.present,
            "late": self.late,
            "excused": self.excused,
            "total": self.total,
        }

    @property
    def absent(self) -> int:
        """Sessions with no attendance recorded — the rate's missing share."""
        return max(0, self.total - self.present - self.late - self.excused)

    @property
    def percentage(self) -> float | None:
        return attendance_percentage(**self.as_dict())


def summaries_for(
    students: QuerySet[Student] | list[Student],
    semester: Semester | None = None,
    today: dt.date | None = None,
) -> dict[int, SessionCounts]:
    """Counted attendance for many students at once, keyed by primary key.

    Two queries however many students are passed: one aggregating the
    sessions they could have attended, one aggregating the records they have.
    """
    students = list(students)
    if not students or semester is None:
        return {student.pk: SessionCounts() for student in students}

    # A future session is not an absence and a cancelled one was nobody's
    # fault, so neither belongs in the denominator.
    today = today or timezone.localdate()

    totals = dict(
        Student.objects.filter(pk__in=[student.pk for student in students])
        .annotate(
            attendable=Count(
                "enrollments__course__sessions",
                filter=Q(enrollments__course__semester=semester)
                & Q(enrollments__course__sessions__session_date__lte=today)
                & ~Q(enrollments__course__sessions__status=ClassSession.Status.CANCELLED),
                distinct=True,
            )
        )
        .values_list("pk", "attendable")
    )

    tallies: dict[int, dict[str, int]] = {}
    rows = (
        AttendanceRecord.objects.filter(
            student__in=students,
            session__course__semester=semester,
        )
        .filter(session__session_date__lte=today)
        .exclude(session__status=ClassSession.Status.CANCELLED)
        .values("student_id", "status")
        .annotate(tally=Count("id"))
    )
    for row in rows:
        tallies.setdefault(row["student_id"], {})[row["status"]] = row["tally"]

    summaries: dict[int, SessionCounts] = {}
    for student in students:
        counted = tallies.get(student.pk, {})
        summaries[student.pk] = SessionCounts(
            present=counted.get(Status.PRESENT, 0),
            late=counted.get(Status.LATE, 0),
            excused=counted.get(Status.EXCUSED, 0),
            total=totals.get(student.pk, 0),
        )
    return summaries


def summary_for(
    student: Student,
    semester: Semester | None,
    today: dt.date | None = None,
) -> SessionCounts:
    """Counted attendance for one student in one semester.

    The semester is required rather than defaulted, so that passing `None`
    unambiguously means "there is no current period" and returns zeroes,
    instead of quietly meaning "whichever one is current".
    """
    return summaries_for([student], semester, today)[student.pk]


def records_for(
    student: Student,
    semester: Semester | None = None,
) -> QuerySet[AttendanceRecord]:
    """One student's session-by-session record, newest first.

    What the student profile's Attendance tab lists. `select_related` is not
    optional: the table renders the course and the session date for every
    row (AGENTS.md section 18).
    """
    queryset = AttendanceRecord.objects.filter(student=student).select_related(
        "session__course", "marked_by"
    )
    if semester is not None:
        queryset = queryset.filter(session__course__semester=semester)
    return queryset.order_by("-session__session_date", "-session__start_time")


def session_tally(session: ClassSession) -> dict[str, int]:
    """How many of each status is stored for one session, in one query."""
    counted = dict.fromkeys((Status.PRESENT, Status.LATE, Status.ABSENT, Status.EXCUSED), 0)
    rows = (
        AttendanceRecord.objects.filter(session=session)
        .values("status")
        .annotate(tally=Count("id"))
    )
    for row in rows:
        counted[row["status"]] = row["tally"]
    return counted
