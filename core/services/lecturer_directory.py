"""Scoping, searching, filtering and counting the lecturer directory.

The view parses the request and renders; everything that decides *which*
lecturers appear, *how many* courses each is assigned and *what* the export
contains lives here, so it can be tested without HTTP (AGENTS.md section 6).

Three things are worth stating:

* **A lecturer is a `StaffUser`, not a parallel table.** The directory is the
  staff table filtered to `role=LECTURER` (design doc section 8), so a role
  change is the only thing that adds or removes a row.
* **The assigned-course count is annotated, never counted per row.** The
  column reads `4 courses` for every lecturer on the page; touching
  `lecturer.courses` from the template would be one query per row, and an N+1
  on a directory table is a defect (AGENTS.md section 18).
* **The account chip comes from the model.** `StaffUser.account_state` is the
  one place that decides Active / Pending reset / Inactive, so the directory
  column, the summary card and the detail grid cannot disagree.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from django.db.models import Count, Prefetch, Q, QuerySet

from apps.academics.models import ClassSession, Course
from apps.accounts.models import AccountState, StaffUser


@dataclass(frozen=True)
class LecturerRow:
    """One directory row: the account and the number of courses it holds."""

    lecturer: StaffUser
    course_count: int

    @property
    def course_count_label(self) -> str:
        """`4 courses`, pluralised, exactly as lecturers.png reads."""
        return f"{self.course_count} course{'' if self.course_count == 1 else 's'}"

    @property
    def state(self) -> AccountState:
        return self.lecturer.account_state


def visible_lecturers() -> QuerySet[StaffUser]:
    """Every lecturer account, before filtering.

    No own-scoping: the matrix gives this area to the administrator and the
    faculty coordinator only, and neither is scoped to their own courses
    (design doc decision 6). A lecturer never reaches the screen at all, so
    there is no narrower queryset to build.
    """
    return StaffUser.objects.filter(role=StaffUser.Role.LECTURER).select_related("department")


def visible_staff() -> QuerySet[StaffUser]:
    """Every staff account, whatever its role.

    Beside `visible_lecturers` rather than replacing it: `lecturers.png` lists
    lecturers and must keep listing only lecturers, while Settings' Staff tab
    exists precisely because a faculty coordinator created today appears on no
    other screen in the application.

    No own-scoping. The only cell that reaches this queryset is
    `lecturers.manage`, which decision 6 gives to the administrator alone.
    """
    return StaffUser.objects.select_related("department").order_by("role", "full_name")


def filter_staff(
    queryset: QuerySet[StaffUser], *, search: str = "", role: str = ""
) -> QuerySet[StaffUser]:
    """The Staff tab's toolbar: one search box and one role filter."""
    search = search.strip()
    if search:
        queryset = queryset.filter(
            Q(full_name__icontains=search)
            | Q(staff_id__icontains=search)
            | Q(email__icontains=search)
        )
    if role in StaffUser.Role.values:
        queryset = queryset.filter(role=role)
    return queryset


def with_course_counts(queryset: QuerySet[StaffUser]) -> QuerySet[StaffUser]:
    """Add the `Assigned courses` count, in table order.

    Only active course units are counted: a deactivated course is absent from
    the course directory, so counting it here would make the two screens
    disagree about how many courses exist.

    `order_by` is not redundant -- `annotate` adds a GROUP BY, and a grouped
    queryset reports itself as unordered to the paginator even though
    `StaffUser.Meta.ordering` still applies.
    """
    return queryset.annotate(
        course_count=Count("courses", filter=Q(courses__is_active=True), distinct=True)
    ).order_by("full_name")


def apply_filters(
    queryset: QuerySet[StaffUser],
    *,
    search: str = "",
    department: str = "",
) -> QuerySet[StaffUser]:
    """Narrow by the toolbar's two controls. Unknown values narrow nothing."""
    search = (search or "").strip()
    if search:
        queryset = queryset.filter(Q(full_name__icontains=search) | Q(staff_id__icontains=search))

    if department and department.isdigit():
        queryset = queryset.filter(department_id=int(department))

    return queryset


def build_rows(lecturers: QuerySet[StaffUser] | list[StaffUser]) -> list[LecturerRow]:
    """Pair each lecturer with its assigned-course count, in table order."""
    return [
        LecturerRow(lecturer=lecturer, course_count=getattr(lecturer, "course_count", 0))
        for lecturer in lecturers
    ]


def assigned_courses(lecturer: StaffUser) -> QuerySet[Course]:
    """The profile's `Assigned courses` table, with its enrolment counts.

    Deactivated units are included and chipped as such: the profile is the
    record of what this person holds, and dropping a deactivated course would
    quietly misstate it.
    """
    return (
        lecturer.courses.select_related("semester__academic_year")
        .annotate(student_count=Count("enrollments", distinct=True))
        .order_by("code")
    )


def with_session_windows(queryset: QuerySet[Course], today) -> QuerySet[Course]:
    """Prefetch the sessions the profile's `Status` column needs.

    The same bounded two-prefetch shape the course directory uses, so the
    assigned-courses table costs a fixed number of queries however many
    courses a lecturer holds.
    """
    return queryset.prefetch_related(
        Prefetch(
            "sessions",
            queryset=ClassSession.objects.filter(session_date__gte=today).order_by(
                "session_date", "start_time"
            ),
            to_attr="forward_sessions",
        ),
        Prefetch(
            "sessions",
            queryset=ClassSession.objects.filter(session_date__lt=today).order_by(
                "-session_date", "-start_time"
            ),
            to_attr="previous_sessions",
        ),
    )


def department_count(queryset: QuerySet[StaffUser]) -> int:
    """How many distinct departments the visible lecturers belong to."""
    return queryset.exclude(department=None).values("department").distinct().count()


def directory_supporting(total: int, departments: int) -> str:
    """`126 lecturer accounts · 18 departments`, from the real queryset.

    The screenshot's figures are larger than a demo database. That is an
    accepted deviation (AGENTS.md section 9.8), not a number to fake.
    """
    accounts = f"{total} lecturer account{'' if total == 1 else 's'}"
    department_noun = f"{departments} department{'' if departments == 1 else 's'}"
    return f"{accounts} · {department_noun}"


def record_descriptor(lecturer: StaffUser) -> str:
    """`LEC-0034 · Computing & Informatics · active lecturer account`."""
    department = lecturer.department.name if lecturer.department_id else "No department"
    standing = "active" if lecturer.is_active else "deactivated"
    return f"{lecturer.staff_id} · {department} · {standing} lecturer account"


CSV_HEADER: list[str] = [
    "Staff ID",
    "Full name",
    "Title",
    "Department",
    "Assigned courses",
    "Telephone",
    "Email address",
    "Account status",
    "Joined",
]


def csv_rows(lecturers: QuerySet[StaffUser] | list[StaffUser]) -> Iterator[list[str]]:
    """The export, header first. Dates are ISO-8601 in exports (section 10.7)."""
    yield CSV_HEADER
    for row in build_rows(lecturers):
        lecturer = row.lecturer
        yield [
            lecturer.staff_id,
            lecturer.full_name,
            lecturer.title,
            lecturer.department.name if lecturer.department_id else "",
            str(row.course_count),
            lecturer.phone,
            lecturer.email,
            row.state.label,
            lecturer.date_joined.date().isoformat(),
        ]
