"""Searching, filtering and grading the student directory.

The view parses the request and renders; everything that decides *which*
students appear and *what standing* they are in lives here, so it can be
tested without HTTP (AGENTS.md section 6).

Two decisions are worth stating:

* **Standing comes from policy, never from a constant.** The boundary between
  "Good standing" and "Monitor" is `SystemPolicy.at_risk_threshold`; the
  boundary between "Monitor" and "Warning issued" is the second warning stage.
  A bare 75 anywhere in attendance logic is a defect (AGENTS.md section 10.4).
* **A lecturer sees the students enrolled on their own courses.** The matrix
  scopes a lecturer to "courses the user is assigned to"; step 5 delivered
  `Course` and `Enrollment`, so that scope is now a real filter rather than an
  empty queryset. Scoping is applied here, in the queryset, never in the
  template (AGENTS.md section 11), and a scope with no user still resolves to
  nothing rather than to everything.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from django.db.models import Q, QuerySet

from apps.policy.models import SystemPolicy
from apps.students.models import Student
from core.services import attendance_history
from core.services.academic_calendar import current_semester
from core.services.attendance_stats import attendance_percentage

#: What the attendance column shows while no `AttendanceRecord` exists.
NO_RATE_DISPLAY = "—"


@dataclass(frozen=True)
class Standing:
    """A student's standing chip: key for CSS, label for people."""

    key: str
    label: str


GOOD_STANDING = Standing("good", "Good standing")
MONITOR = Standing("monitor", "Monitor")
WARNING_ISSUED = Standing("warning", "Warning issued")
NOT_RECORDED = Standing("neutral", "Not yet recorded")


@dataclass(frozen=True)
class DirectoryRow:
    """One table row: the record, its rate and the standing derived from it."""

    student: Student
    percentage: float | None
    standing: Standing

    @property
    def rate_display(self) -> str:
        if self.percentage is None:
            return NO_RATE_DISPLAY
        return f"{round(self.percentage)}%"


def visible_students(user: object = None, *, own_scoped: bool) -> QuerySet[Student]:
    """The base queryset for this user, scoped but not yet filtered.

    A lecturer is narrowed to the students enrolled on the courses they are
    assigned to. `distinct()` matters: a student on two of the lecturer's
    courses is one row in the directory, not two.

    `select_related` is not optional: the table renders programme and
    department for every row, and an N+1 on a directory table is a defect
    (AGENTS.md section 18).
    """
    base = Student.objects.select_related("programme", "department")
    if not own_scoped:
        return base
    if user is None:
        # An unidentified scoped caller sees nothing: the insecure default
        # would be to show everything.
        return base.none()
    return base.filter(enrollments__course__lecturer=user).distinct()


def active_students(queryset: QuerySet[Student]) -> QuerySet[Student]:
    """Only records the registry still considers live. Archiving never deletes."""
    return queryset.filter(status=Student.Status.ACTIVE)


def apply_filters(
    queryset: QuerySet[Student],
    *,
    search: str = "",
    department: str = "",
    year: str = "",
) -> QuerySet[Student]:
    """Narrow by the toolbar's three controls. Unknown values narrow nothing."""
    search = (search or "").strip()
    if search:
        queryset = queryset.filter(
            Q(full_name__icontains=search)
            | Q(student_id__icontains=search)
            | Q(registration_number__icontains=search)
            | Q(programme__name__icontains=search)
        )

    if department and department.isdigit():
        queryset = queryset.filter(department_id=int(department))

    if year and year.isdigit():
        queryset = queryset.filter(year_of_study=int(year))

    return queryset


def standing_for(percentage: float | None, policy: SystemPolicy) -> Standing:
    """Map an attendance percentage onto the chip the directory shows.

    The ladder is read from policy so that changing the threshold in Settings
    moves every chip in the application at once.
    """
    if percentage is None:
        return NOT_RECORDED
    if percentage >= policy.at_risk_threshold:
        return GOOD_STANDING
    if percentage >= _monitor_floor(policy):
        return MONITOR
    return WARNING_ISSUED


def _monitor_floor(policy: SystemPolicy) -> int:
    """The second warning stage: below it, a student is past "Monitor"."""
    stages = policy.warning_stages
    return int(stages[1]["threshold"])


def attendance_summary(student: Student) -> dict[str, int]:
    """Counted attendance for one student in the current semester.

    Real rows since build-order step 6. The counting itself lives in
    `core.services.attendance_history`, because the student profile's
    attendance tab asks the same question and the two must not answer it
    differently; the rate is still `attendance_stats`' and nobody else's.
    """
    return attendance_history.summary_for(student, current_semester()).as_dict()


def percentage_for(student: Student) -> float | None:
    counts = attendance_summary(student)
    return attendance_percentage(**counts)


def build_rows(students: QuerySet[Student] | list[Student], policy: SystemPolicy):
    """Pair each student with its rate and standing, in table order.

    The counts are fetched for the whole page in one batch rather than one
    student at a time: a query per row on a directory table is a defect
    (AGENTS.md section 18).
    """
    students = list(students)
    summaries = attendance_history.summaries_for(students, current_semester())
    rows = []
    for student in students:
        counts = summaries[student.pk]
        percentage = counts.percentage
        rows.append(DirectoryRow(student, percentage, standing_for(percentage, policy)))
    return rows


CSV_HEADER: list[str] = [
    "Student ID",
    "Registration number",
    "Full name",
    "Programme",
    "Department",
    "Year of study",
    "Telephone",
    "Email address",
    "Attendance rate",
    "Standing",
    "Status",
    "Registered",
]


def csv_rows(
    students: QuerySet[Student] | list[Student],
    policy: SystemPolicy,
) -> Iterator[list[str]]:
    """The export, header first. Dates are ISO-8601 in exports (section 10.7)."""
    yield CSV_HEADER
    for row in build_rows(students, policy):
        student = row.student
        yield [
            student.student_id,
            student.registration_number,
            student.full_name,
            student.programme.name,
            student.department.name,
            str(student.year_of_study),
            student.phone,
            student.email,
            row.rate_display,
            row.standing.label,
            student.get_status_display(),
            student.created_at.date().isoformat(),
        ]
