"""Scoping, searching, filtering and counting the course directory.

The view parses the request and renders; everything that decides *which*
courses appear, *how many* students are enrolled on each and *what state* the
next class is in lives here, so it can be tested without HTTP (AGENTS.md
section 6).

Two things are worth stating:

* **Enrolled is a real count.** The directory's `Enrolled` column counts
  `Enrollment` rows, annotated onto the queryset. It is never
  `Course.expected_enrollment`, which is only the planning figure the create
  form collects.
* **The status column costs two queries, not one per row.** The chip needs
  one session per course, so the queryset prefetches a bounded slice of
  sessions either side of today rather than touching `course.sessions` from
  the template. An N+1 on a directory table is a defect (section 18).
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from django.db.models import Count, Prefetch, Q, QuerySet

from apps.academics.models import ClassSession, Course
from core.services.session_planner import SessionState, session_state, session_window


@dataclass(frozen=True)
class CourseRow:
    """One directory row: the record, its roster size and its class state."""

    course: Course
    enrolled: int
    state: SessionState


def visible_courses(user: object, *, own_scoped: bool) -> QuerySet[Course]:
    """Every course this user may see, before filtering.

    A lecturer is narrowed to the courses they are assigned to -- in the
    queryset, never in the template (AGENTS.md section 11), so a lecturer who
    types another course's URL gets a 404 rather than a leak.
    """
    queryset = Course.objects.select_related(
        "lecturer",
        "department",
        "semester__academic_year",
    )
    if own_scoped:
        return queryset.filter(lecturer=user)
    return queryset


def active_courses(queryset: QuerySet[Course]) -> QuerySet[Course]:
    """Only course units the registry still runs. Deactivating never deletes."""
    return queryset.filter(is_active=True)


def with_directory_data(queryset: QuerySet[Course], today: dt.date) -> QuerySet[Course]:
    """Add the enrolled count and the sessions the status column needs.

    Two prefetches, split either side of today and each already in the order
    the chip wants, so the whole table costs three queries however many
    courses it lists. Both are bounded by the semester's length, never by the
    number of rows on screen.
    """
    # `order_by` is not redundant: `annotate` adds a GROUP BY, and a grouped
    # queryset reports itself as unordered to the paginator even though
    # `Course.Meta.ordering` still applies.
    return (
        queryset.annotate(enrolled=Count("enrollments", distinct=True))
        .order_by("code")
        .prefetch_related(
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
    )


def apply_filters(
    queryset: QuerySet[Course],
    *,
    search: str = "",
    semester: str = "",
    department: str = "",
) -> QuerySet[Course]:
    """Narrow by the toolbar's three controls. Unknown values narrow nothing."""
    search = (search or "").strip()
    if search:
        queryset = queryset.filter(Q(code__icontains=search) | Q(title__icontains=search))

    if semester and semester.isdigit():
        queryset = queryset.filter(semester_id=int(semester))

    if department and department.isdigit():
        queryset = queryset.filter(department_id=int(department))

    return queryset


def representative_session(course: Course, now: dt.datetime) -> ClassSession | None:
    """The session the status chip speaks for: the current or next one.

    Falls back to the most recent past session once a course's series has run
    out, so a finished course reads "Completed" rather than "No sessions".
    """
    forward = list(getattr(course, "forward_sessions", []))
    for session in forward:
        if session_window(session)[1] >= now:
            return session
    if forward:
        return forward[-1]
    previous = list(getattr(course, "previous_sessions", []))
    return previous[0] if previous else None


def build_rows(courses: QuerySet[Course] | list[Course], now: dt.datetime) -> list[CourseRow]:
    """Pair each course with its roster size and its class state, in table order."""
    return [
        CourseRow(
            course=course,
            enrolled=getattr(course, "enrolled", 0),
            state=session_state(representative_session(course, now), now),
        )
        for course in courses
    ]


def unit_count_sentence(semester: object, total: int) -> str:
    """The header's supporting line: `Semester I · 2026/27 · 6 active course units`.

    The screenshot reads 68; a demo database reads smaller. That is an
    accepted deviation (AGENTS.md section 9.8), not a figure to fake.
    """
    noun = "unit" if total == 1 else "units"
    period = str(semester) if semester is not None else "No current semester"
    return f"{period} · {total} active course {noun}"
