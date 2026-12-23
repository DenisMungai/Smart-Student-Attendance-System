"""What a report says, decided once and rendered three ways.

AGENTS.md section 13: "Report building lives in `core/services/report_builder.py`,
returns a data structure, and is unit tested without rendering a file." This
module is that data structure and the queries behind it. It never opens a
file, never imports ReportLab or openpyxl, and never touches a request.

Three rules shape everything below.

**Saved rows only.** Design doc section 4 names "reports generated from
whatever is on screen" as a failure of the project. Every figure here comes
from `AttendanceRecord` rows and the sessions that were actually held, and
every percentage is `attendance_stats`' -- the same function the dashboard,
the directory and the warnings screen call. A report cannot disagree with the
screen it was generated from, because neither computes a rate of its own.

**The period, not the semester.** `attendance_history.summaries_for` counts a
semester, which is the right window for a profile and the wrong one for a
report titled "October 2026". The counting here is therefore period-bounded,
but the arithmetic on those counts is still `attendance_stats`': the
denominator rule (elapsed, uncancelled sessions times the roster) is
`course_rates`', and the rate itself is `attendance_percentage`.

**The output is a snapshot.** `ReportData.as_payload` turns the whole thing
into JSON so `GeneratedReport.payload` can store it. The preview renders that
snapshot and so does every later export, which is what keeps a report issued
on 3 November saying the same thing in December.
"""

from __future__ import annotations

import calendar
import datetime as dt
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

from django.db.models import Count, Q, QuerySet

from apps.academics.models import ClassSession, Course, Enrollment
from apps.attendance.models import AttendanceRecord
from apps.policy.models import SystemPolicy
from apps.students.models import Student
from core.services import attendance_stats, student_directory
from core.services.attendance_history import SessionCounts

Status = AttendanceRecord.Status

#: Report type keys. Mirrors `apps.reports.models.GeneratedReport.Type`,
#: stated here as plain strings so this module imports no app model it does
#: not need and stays unit-testable without one.
DAILY = "DAILY"
WEEKLY = "WEEKLY"
MONTHLY = "MONTHLY"
COURSE = "COURSE"
STUDENT = "STUDENT"

#: The `Report period` selector on UI_Design/reports.png, and the report type
#: each of its options resolves the first card to (prompt decision D1). All
#: five types stay reachable: the three cards plus this selector cover them.
PERIOD_CHOICES: tuple[tuple[str, str], ...] = (
    ("TODAY", "Today"),
    ("WEEK", "This week"),
    ("MONTH", "This month"),
)
DEFAULT_PERIOD = "MONTH"

PERIOD_TYPES: dict[str, str] = {"TODAY": DAILY, "WEEK": WEEKLY, "MONTH": MONTHLY}

#: What the first card calls itself once the period selector has resolved it.
TYPE_TITLES: dict[str, str] = {
    DAILY: "Daily attendance report",
    WEEKLY: "Weekly attendance report",
    MONTHLY: "Monthly attendance report",
    COURSE: "Course attendance report",
    STUDENT: "Individual student record",
}

#: Scope wording. The screenshots print "University-wide" rather than the
#: exports module's "All departments", because a report is a document about an
#: institution and the directory exports are tables about a filter.
WHOLE_INSTITUTION = "University-wide"


def _academic_date(value: dt.date) -> str:
    """`03 November 2026` -- AGENTS.md section 10.7's display format."""
    return f"{value.day:02d} {value.strftime('%B')} {value.year}"


# ---------------------------------------------------------------------------
# The data structure
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Cell:
    """One table cell. A tone turns it into a status chip in the preview."""

    text: str
    tone: str = ""

    def as_payload(self) -> dict[str, str]:
        return {"text": self.text, "tone": self.tone}

    @classmethod
    def from_payload(cls, raw: dict[str, Any]) -> Cell:
        return cls(text=str(raw.get("text", "")), tone=str(raw.get("tone", "")))


@dataclass(frozen=True)
class Column:
    """One table column: its header, and how its cells are read."""

    label: str
    numeric: bool = False
    chip: bool = False

    def as_payload(self) -> dict[str, Any]:
        return {"label": self.label, "numeric": self.numeric, "chip": self.chip}

    @classmethod
    def from_payload(cls, raw: dict[str, Any]) -> Column:
        return cls(
            label=str(raw.get("label", "")),
            numeric=bool(raw.get("numeric", False)),
            chip=bool(raw.get("chip", False)),
        )


@dataclass(frozen=True)
class SummaryCell:
    """One of the three cells across the top of the document."""

    label: str
    value: str
    tone: str = ""

    def as_payload(self) -> dict[str, str]:
        return {"label": self.label, "value": self.value, "tone": self.tone}

    @classmethod
    def from_payload(cls, raw: dict[str, Any]) -> SummaryCell:
        return cls(
            label=str(raw.get("label", "")),
            value=str(raw.get("value", "")),
            tone=str(raw.get("tone", "")),
        )


@dataclass(frozen=True)
class ReportData:
    """Everything a report says, in one structure and in no file format.

    The three renderers in `report_files` each turn this into bytes, and the
    preview template renders the same fields on screen. Nothing downstream
    queries the database, computes a percentage or decides a label: a renderer
    that did would be a second opinion about what the report says.
    """

    report_type: str
    name: str
    document_title: str
    period_start: dt.date
    period_end: dt.date
    period_label: str
    scope_label: str
    institution: str
    generated_by: str
    generated_at: dt.datetime
    subject_count: int
    subject_noun: str
    summary: tuple[SummaryCell, ...] = ()
    columns: tuple[Column, ...] = ()
    rows: tuple[tuple[Cell, ...], ...] = ()
    scope: dict[str, Any] = field(default_factory=dict)

    @property
    def subject_label(self) -> str:
        """`1,842 students` -- the count the preview's supporting line ends on."""
        noun = self.subject_noun if self.subject_count == 1 else f"{self.subject_noun}s"
        return f"{self.subject_count:,} {noun}"

    @property
    def supporting(self) -> str:
        """`University-wide · generated 03 November 2026 · 1,842 students`."""
        return (
            f"{self.scope_label} \u00b7 generated "
            f"{_academic_date(self.generated_at.date())} \u00b7 {self.subject_label}"
        )

    @property
    def generated_on_label(self) -> str:
        """`03 Nov 2026` -- the short form the document's corner block uses."""
        moment = self.generated_at
        return f"{moment.day:02d} {moment.strftime('%b')} {moment.year}"

    @property
    def is_empty(self) -> bool:
        return not self.rows

    def as_payload(self) -> dict[str, Any]:
        """JSON-safe, for `GeneratedReport.payload`. Dates go out ISO-8601."""
        return {
            "report_type": self.report_type,
            "name": self.name,
            "document_title": self.document_title,
            "period_start": self.period_start.isoformat(),
            "period_end": self.period_end.isoformat(),
            "period_label": self.period_label,
            "scope_label": self.scope_label,
            "institution": self.institution,
            "generated_by": self.generated_by,
            "generated_at": self.generated_at.isoformat(),
            "subject_count": self.subject_count,
            "subject_noun": self.subject_noun,
            "summary": [cell.as_payload() for cell in self.summary],
            "columns": [column.as_payload() for column in self.columns],
            "rows": [[cell.as_payload() for cell in row] for row in self.rows],
            "scope": dict(self.scope),
        }

    @classmethod
    def from_payload(cls, raw: dict[str, Any]) -> ReportData:
        """Rebuild a stored report. The inverse of `as_payload`, and tested as one."""
        return cls(
            report_type=str(raw.get("report_type", "")),
            name=str(raw.get("name", "")),
            document_title=str(raw.get("document_title", "")),
            period_start=dt.date.fromisoformat(raw["period_start"]),
            period_end=dt.date.fromisoformat(raw["period_end"]),
            period_label=str(raw.get("period_label", "")),
            scope_label=str(raw.get("scope_label", "")),
            institution=str(raw.get("institution", "")),
            generated_by=str(raw.get("generated_by", "")),
            generated_at=dt.datetime.fromisoformat(raw["generated_at"]),
            subject_count=int(raw.get("subject_count", 0)),
            subject_noun=str(raw.get("subject_noun", "student")),
            summary=tuple(SummaryCell.from_payload(item) for item in raw.get("summary", [])),
            columns=tuple(Column.from_payload(item) for item in raw.get("columns", [])),
            rows=tuple(
                tuple(Cell.from_payload(cell) for cell in row) for row in raw.get("rows", [])
            ),
            scope=dict(raw.get("scope", {})),
        )


# ---------------------------------------------------------------------------
# The period
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Period:
    """The window a report covers, and what the report calls it."""

    key: str
    report_type: str
    start: dt.date
    end: dt.date
    label: str
    name: str
    words: str

    @property
    def title(self) -> str:
        return TYPE_TITLES[self.report_type]

    def window(self, as_of: dt.date) -> tuple[dt.date, dt.date]:
        """The dates actually counted, which end at `as_of` at the latest.

        A monthly report generated on the 12th still says "01 - 31 October"
        -- that is the period it covers -- but a session scheduled for the
        20th has not happened yet and is nobody's absence. Excluding it is
        the same rule `attendance_history.summaries_for` and
        `attendance_stats.course_rates` already apply, and without it a
        report run mid-period would understate every department in it.
        """
        return self.start, min(self.end, as_of)


def resolve_period(key: str, today: dt.date) -> Period:
    """Turn `Report period: This month` into real dates and real wording.

    The selector drives the first report card's identity (prompt decision D1):
    the card retitles itself, so a monthly report -- which the screenshots
    show but no card names -- is reachable without inventing a fourth card.
    An unrecognised key falls back to the default rather than raising: the
    value arrives from a query string.
    """
    key = key if key in PERIOD_TYPES else DEFAULT_PERIOD
    report_type = PERIOD_TYPES[key]

    if report_type == DAILY:
        start = end = today
        label = _academic_date(today)
        name = f"Daily attendance \u00b7 {label}"
        words = label
    elif report_type == WEEKLY:
        start = today - dt.timedelta(days=today.weekday())
        end = start + dt.timedelta(days=6)
        label = f"{_academic_date(start)} \u2013 {_academic_date(end)}"
        name = f"Weekly attendance \u00b7 week of {_academic_date(start)}"
        words = label
    else:
        start = today.replace(day=1)
        end = today.replace(day=calendar.monthrange(today.year, today.month)[1])
        label = f"{_academic_date(start)} \u2013 {_academic_date(end)}"
        name = f"Monthly attendance \u00b7 {today.strftime('%B')} {today.year}"
        words = f"{start.day:02d}\u2013{end.day:02d} {today.strftime('%B')} {today.year}"

    return Period(
        key=key,
        report_type=report_type,
        start=start,
        end=end,
        label=label,
        name=name,
        words=words,
    )


# ---------------------------------------------------------------------------
# Counting, period-bounded
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class GroupCounts:
    """One table row's raw counts, before any of them become a percentage.

    `total` is the attendable denominator: sessions held in the window times
    the roster that could have attended them. Counting stored records instead
    would score a department on the registers somebody happened to save.
    """

    label: str
    meta: str
    students: int
    sessions: int
    present: int = 0
    late: int = 0
    excused: int = 0
    total: int = 0

    @property
    def percentage(self) -> float | None:
        return attendance_stats.attendance_percentage(
            present=self.present, late=self.late, excused=self.excused, total=self.total
        )


def _held_sessions(courses: Sequence[Course], start: dt.date, end: dt.date):
    """The uncancelled sessions of these courses inside the window."""
    return ClassSession.objects.filter(
        course__in=courses,
        session_date__gte=start,
        session_date__lte=end,
    ).exclude(status=ClassSession.Status.CANCELLED)


def _course_shape(
    courses: Sequence[Course], start: dt.date, end: dt.date
) -> dict[int, dict[str, int]]:
    """course pk -> sessions held in the window, and the enrolled roster."""
    if not courses:
        return {}
    rows = (
        Course.objects.filter(pk__in=[course.pk for course in courses])
        .annotate(
            held=Count(
                "sessions",
                filter=Q(sessions__session_date__gte=start)
                & Q(sessions__session_date__lte=end)
                & ~Q(sessions__status=ClassSession.Status.CANCELLED),
                distinct=True,
            ),
            roster=Count("enrollments", distinct=True),
        )
        .values("pk", "held", "roster")
    )
    return {row["pk"]: {"held": row["held"], "roster": row["roster"]} for row in rows}


def _course_tallies(
    courses: Sequence[Course], start: dt.date, end: dt.date
) -> dict[int, dict[str, int]]:
    """course pk -> status -> how many records, inside the window."""
    if not courses:
        return {}
    tallies: dict[int, dict[str, int]] = {}
    rows = (
        AttendanceRecord.objects.filter(session__in=_held_sessions(courses, start, end))
        .values("session__course_id", "status")
        .annotate(tally=Count("id"))
    )
    for row in rows:
        tallies.setdefault(row["session__course_id"], {})[row["status"]] = row["tally"]
    return tallies


def _students_per_department(
    courses: Sequence[Course], students: Sequence[Student]
) -> dict[int, int]:
    """department pk -> how many in-scope students are enrolled on its courses."""
    if not courses or not students:
        return {}
    rows = (
        Enrollment.objects.filter(course__in=courses, student__in=students)
        .values("course__department_id")
        .annotate(tally=Count("student_id", distinct=True))
    )
    return {row["course__department_id"]: row["tally"] for row in rows}


def student_counts(
    students: Sequence[Student],
    courses: Sequence[Course],
    start: dt.date,
    end: dt.date,
) -> list[SessionCounts]:
    """Each student's counted window, in the shape the rate formula takes.

    `attendance_history.summaries_for` answers the same question for a
    semester. This is its period-bounded twin, and it exists because a report
    titled "October 2026" must count October and not the semester around it.
    Two queries however many students are passed.
    """
    students = list(students)
    courses = list(courses)
    if not students or not courses:
        return [SessionCounts() for _ in students]

    totals = dict(
        Student.objects.filter(pk__in=[student.pk for student in students])
        .annotate(
            attendable=Count(
                "enrollments__course__sessions",
                filter=Q(enrollments__course__in=courses)
                & Q(enrollments__course__sessions__session_date__gte=start)
                & Q(enrollments__course__sessions__session_date__lte=end)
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
            session__in=_held_sessions(courses, start, end),
        )
        .values("student_id", "status")
        .annotate(tally=Count("id"))
    )
    for row in rows:
        tallies.setdefault(row["student_id"], {})[row["status"]] = row["tally"]

    counted: list[SessionCounts] = []
    for student in students:
        seen = tallies.get(student.pk, {})
        counted.append(
            SessionCounts(
                present=seen.get(Status.PRESENT, 0),
                late=seen.get(Status.LATE, 0),
                excused=seen.get(Status.EXCUSED, 0),
                total=totals.get(student.pk, 0),
            )
        )
    return counted


# ---------------------------------------------------------------------------
# Shared presentation of a counted group
# ---------------------------------------------------------------------------


def _rate_text(percentage: float | None, *, decimals: int = 0) -> str:
    if percentage is None:
        return student_directory.NO_RATE_DISPLAY
    return f"{percentage:.{decimals}f}%"


def _group_rows(
    groups: Iterable[GroupCounts],
    policy: SystemPolicy,
    *,
    with_meta: bool = False,
) -> tuple[tuple[Cell, ...], ...]:
    """Label / students / sessions / attendance chip / absenteeism, per group.

    `with_meta` inserts the group's second identifying column -- the course
    report's lecturer. The department report has no second identifier, so it
    asks for five columns rather than printing an empty sixth.

    Absenteeism is `CohortMetrics.absenteeism`, not `100 - rate` written out
    here: the complement of the rate is the stats module's definition and this
    module does not get a second one.
    """
    rows: list[tuple[Cell, ...]] = []
    for group in groups:
        percentage = group.percentage
        metrics = attendance_stats.CohortMetrics(
            students=group.students,
            present=group.present,
            late=group.late,
            excused=group.excused,
            total=group.total,
        )
        cells = [Cell(group.label)]
        if with_meta:
            cells.append(Cell(group.meta))
        cells.extend(
            (
                Cell(f"{group.students:,}"),
                Cell(f"{group.sessions:,}"),
                Cell(
                    _rate_text(percentage),
                    tone=student_directory.standing_for(percentage, policy).key,
                ),
                Cell(_rate_text(metrics.absenteeism)),
            )
        )
        rows.append(tuple(cells))
    return tuple(rows)


def _summary_cells(
    groups: Sequence[GroupCounts],
    counted: Sequence[SessionCounts],
    policy: SystemPolicy,
) -> tuple[SummaryCell, ...]:
    """The three cells `UI_Design/reportPreview.png` puts above the table.

    The third one reads its threshold out of policy: a literal 75 in report
    logic is a defect (AGENTS.md section 10.4), and Settings must be able to
    move this cell along with every other figure in the application.
    """
    cohort = attendance_stats.cohort_metrics(groups)
    at_risk = attendance_stats.at_risk_count(attendance_stats.percentages(counted), policy)
    threshold = int(policy.at_risk_threshold)
    return (
        SummaryCell("Average attendance", _rate_text(cohort.percentage, decimals=1)),
        SummaryCell("Total sessions", f"{sum(group.sessions for group in groups):,}"),
        SummaryCell(f"Students below {threshold}%", f"{at_risk:,}", tone="warning"),
    )


# ---------------------------------------------------------------------------
# The builders -- one per report type
# ---------------------------------------------------------------------------


def build_period_report(
    *,
    period: Period,
    courses: Sequence[Course],
    students: Sequence[Student],
    scope_label: str,
    scope: dict[str, Any],
    institution: str,
    generated_by: str,
    generated_at: dt.datetime,
    policy: SystemPolicy,
) -> ReportData:
    """Daily, weekly or monthly: the institution broken down by department.

    One row per department that taught inside the window, which is what
    `UI_Design/reportPreview.png` shows. A department with no session held in
    the period is omitted rather than printed at 0%: it did not under-perform,
    it did not teach.
    """
    courses = list(courses)
    students = list(students)
    start, end = period.window(generated_at.date())
    shape = _course_shape(courses, start, end)
    tallies = _course_tallies(courses, start, end)
    rosters = _students_per_department(courses, students)

    buckets: dict[int, dict[str, Any]] = {}
    for course in courses:
        measured = shape.get(course.pk, {"held": 0, "roster": 0})
        if not measured["held"]:
            continue
        bucket = buckets.setdefault(
            course.department_id,
            {"label": course.department.name, "sessions": 0, "counts": [0, 0, 0, 0]},
        )
        seen = tallies.get(course.pk, {})
        bucket["sessions"] += measured["held"]
        bucket["counts"][0] += seen.get(Status.PRESENT, 0)
        bucket["counts"][1] += seen.get(Status.LATE, 0)
        bucket["counts"][2] += seen.get(Status.EXCUSED, 0)
        bucket["counts"][3] += measured["held"] * measured["roster"]

    groups = [
        GroupCounts(
            label=bucket["label"],
            meta="",
            students=rosters.get(department_id, 0),
            sessions=bucket["sessions"],
            present=bucket["counts"][0],
            late=bucket["counts"][1],
            excused=bucket["counts"][2],
            total=bucket["counts"][3],
        )
        for department_id, bucket in sorted(buckets.items(), key=lambda item: item[1]["label"])
    ]

    counted = student_counts(students, courses, start, end)

    return ReportData(
        report_type=period.report_type,
        name=period.name,
        document_title=period.title,
        period_start=period.start,
        period_end=period.end,
        period_label=period.label,
        scope_label=scope_label,
        institution=institution,
        generated_by=generated_by,
        generated_at=generated_at,
        subject_count=len(students),
        subject_noun="student",
        summary=_summary_cells(groups, counted, policy),
        columns=(
            Column("Department"),
            Column("Students", numeric=True),
            Column("Sessions", numeric=True),
            Column("Attendance", numeric=True, chip=True),
            Column("Absenteeism", numeric=True),
        ),
        rows=_group_rows(groups, policy),
        scope=scope,
    )


def build_course_report(
    *,
    period: Period,
    courses: Sequence[Course],
    students: Sequence[Student],
    scope_label: str,
    scope: dict[str, Any],
    institution: str,
    generated_by: str,
    generated_at: dt.datetime,
    policy: SystemPolicy,
) -> ReportData:
    """ "Performance by course, lecturer and session" -- one row per course unit."""
    courses = list(courses)
    students = list(students)
    start, end = period.window(generated_at.date())
    shape = _course_shape(courses, start, end)
    tallies = _course_tallies(courses, start, end)

    groups: list[GroupCounts] = []
    for course in sorted(courses, key=lambda item: item.code):
        measured = shape.get(course.pk, {"held": 0, "roster": 0})
        if not measured["held"]:
            continue
        seen = tallies.get(course.pk, {})
        groups.append(
            GroupCounts(
                label=f"{course.code} \u00b7 {course.title}",
                meta=course.lecturer.display_name if course.lecturer_id else "Unassigned",
                students=measured["roster"],
                sessions=measured["held"],
                present=seen.get(Status.PRESENT, 0),
                late=seen.get(Status.LATE, 0),
                excused=seen.get(Status.EXCUSED, 0),
                total=measured["held"] * measured["roster"],
            )
        )

    counted = student_counts(students, courses, start, end)

    return ReportData(
        report_type=COURSE,
        name=_course_report_name(courses, period),
        document_title=TYPE_TITLES[COURSE],
        period_start=period.start,
        period_end=period.end,
        period_label=period.label,
        scope_label=scope_label,
        institution=institution,
        generated_by=generated_by,
        generated_at=generated_at,
        subject_count=len(groups),
        subject_noun="course unit",
        summary=_summary_cells(groups, counted, policy),
        columns=(
            Column("Course"),
            Column("Lecturer"),
            Column("Students", numeric=True),
            Column("Sessions", numeric=True),
            Column("Attendance", numeric=True, chip=True),
            Column("Absenteeism", numeric=True),
        ),
        rows=_group_rows(groups, policy, with_meta=True),
        scope=scope,
    )


def _course_report_name(courses: Sequence[Course], period: Period) -> str:
    """`CSC 214 course summary` when one course was chosen, else the period's."""
    if len(courses) == 1:
        return f"{courses[0].code} course summary"
    return f"Course attendance \u00b7 {period.words}"


def build_student_report(
    *,
    period: Period,
    student: Student,
    courses: Sequence[Course],
    scope_label: str,
    scope: dict[str, Any],
    institution: str,
    generated_by: str,
    generated_at: dt.datetime,
    policy: SystemPolicy,
) -> ReportData:
    """ "Detailed attendance history and status" for one named student.

    Session by session rather than course by course: this is the document a
    student support meeting reads, and the question it answers is which
    classes were missed, not what the average was.
    """
    courses = list(courses)
    start, end = period.window(generated_at.date())
    counts = student_counts([student], courses, start, end)[0]
    percentage = counts.percentage

    held = (
        _held_sessions(courses, start, end).filter(course__enrollments__student=student).distinct()
    )
    records = {
        record.session_id: record
        for record in AttendanceRecord.objects.filter(student=student, session__in=held)
    }

    rows: list[tuple[Cell, ...]] = []
    for session in held.select_related("course").order_by("session_date", "start_time"):
        record = records.get(session.pk)
        status = record.get_status_display() if record else "Absent"
        tone = _STATUS_TONES.get(record.status if record else Status.ABSENT, "neutral")
        arrival = (
            f"{record.arrival_time.hour:02d}:{record.arrival_time.minute:02d}"
            if record is not None and record.arrival_time is not None
            else student_directory.NO_RATE_DISPLAY
        )
        rows.append(
            (
                Cell(_academic_date(session.session_date)),
                Cell(session.course.code),
                Cell(f"{session.start_time:%H:%M}\u2013{session.end_time:%H:%M}"),
                Cell(status, tone=tone),
                Cell(arrival),
            )
        )

    standing = student_directory.standing_for(percentage, policy)
    return ReportData(
        report_type=STUDENT,
        name=f"{student.full_name} \u00b7 attendance record",
        document_title=TYPE_TITLES[STUDENT],
        period_start=period.start,
        period_end=period.end,
        period_label=period.label,
        scope_label=scope_label,
        institution=institution,
        generated_by=generated_by,
        generated_at=generated_at,
        subject_count=len(rows),
        subject_noun="session",
        summary=(
            SummaryCell("Attendance rate", _rate_text(percentage, decimals=1)),
            SummaryCell("Sessions held", f"{counts.total:,}"),
            SummaryCell("Standing", standing.label, tone=standing.key),
        ),
        columns=(
            Column("Date"),
            Column("Course"),
            Column("Session"),
            Column("Status", chip=True),
            Column("Arrival"),
        ),
        rows=tuple(rows),
        scope=scope,
    )


#: Status to chip tone. The four statuses are AGENTS.md section 10.1's and
#: there is never a fifth; the colours match the register's.
_STATUS_TONES: dict[str, str] = {
    Status.PRESENT: "good",
    Status.LATE: "monitor",
    Status.ABSENT: "warning",
    Status.EXCUSED: "blue",
}


# ---------------------------------------------------------------------------
# The dispatcher
# ---------------------------------------------------------------------------


def narrow(
    courses: QuerySet[Course],
    students: QuerySet[Student],
    *,
    department: object | None,
    course: object | None,
) -> tuple[QuerySet[Course], QuerySet[Student]]:
    """Apply the filter panel to querysets that are already role-scoped.

    Narrowing only ever removes rows, which is why it is safe for this to sit
    below the scoping the view applied: a filter cannot widen a lecturer's
    report back out to the institution.
    """
    if department is not None:
        courses = courses.filter(department=department)
        students = students.filter(department=department)
    if course is not None:
        courses = courses.filter(pk=course.pk)
        students = students.filter(enrollments__course=course).distinct()
    return courses.select_related("department", "lecturer"), students


def scope_for(
    *,
    period: Period,
    department: object | None,
    course: object | None,
    student: object | None,
    own_scoped: bool,
    actor: object,
) -> dict[str, Any]:
    """The `scope` JSON a `GeneratedReport` row stores.

    Stored rather than re-derived, so the archive can still print the scope a
    report was generated under after the department has been renamed, and so
    the Scope row of every exported file says exactly what the archive says.
    """
    label = scope_label(
        department=department, course=course, student=student, own_scoped=own_scoped, actor=actor
    )
    return {
        "label": label,
        "period": period.key,
        "period_start": period.start.isoformat(),
        "period_end": period.end.isoformat(),
        "department": getattr(department, "name", "") if department is not None else "",
        "course": getattr(course, "code", "") if course is not None else "",
        "student": getattr(student, "student_id", "") if student is not None else "",
    }


def scope_label(
    *,
    department: object | None,
    course: object | None,
    student: object | None,
    own_scoped: bool,
    actor: object,
) -> str:
    """What the archive's Scope column and every file's Scope row print.

    Most specific filter wins, because that is the one that narrowed the
    report. A lecturer's unfiltered report is still scoped -- to their own
    courses -- and says so rather than claiming to be university-wide.
    """
    if student is not None:
        return f"{getattr(student, 'full_name', '')} ({getattr(student, 'student_id', '')})"
    if course is not None:
        return f"{getattr(course, 'code', '')} \u00b7 {getattr(course, 'title', '')}"
    if department is not None:
        return str(getattr(department, "name", ""))
    if own_scoped:
        name = getattr(actor, "display_name", None) or getattr(actor, "full_name", "")
        return f"Courses taught by {name}"
    return WHOLE_INSTITUTION


def build(
    *,
    report_type: str,
    period: Period,
    courses: QuerySet[Course] | Sequence[Course],
    students: QuerySet[Student] | Sequence[Student],
    student: Student | None = None,
    scope_label: str,
    scope: dict[str, Any],
    institution: str,
    generated_by: str,
    generated_at: dt.datetime,
    policy: SystemPolicy,
) -> ReportData:
    """Build any of the five report types from already-scoped querysets.

    The querysets arrive scoped (AGENTS.md section 11): a lecturer's report
    covers their own courses because the view handed over their own courses,
    not because anything here checks a role.
    """
    shared: dict[str, Any] = {
        "period": period,
        "courses": list(courses),
        "scope_label": scope_label,
        "scope": scope,
        "institution": institution,
        "generated_by": generated_by,
        "generated_at": generated_at,
        "policy": policy,
    }

    if report_type == STUDENT:
        if student is None:
            raise ValueError("An individual student record needs a student.")
        return build_student_report(student=student, **shared)
    if report_type == COURSE:
        return build_course_report(students=list(students), **shared)
    return build_period_report(students=list(students), **shared)
