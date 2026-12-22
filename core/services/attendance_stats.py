"""The attendance rate, implemented exactly once.

AGENTS.md section 10.2 and design doc decision 1 fix the formula:

    rate = (present + late) / (total_sessions - excused)

A late arrival still attended, so it counts in the numerator. An excused
absence was approved and documented, so it leaves the denominator rather than
punishing the student.

Every percentage in the application -- dashboard, directory, profile,
analysis, warnings, reports -- calls this module. Nothing recomputes a rate
inline, which is why this file exists before `AttendanceRecord` does: step 3
shows the "not yet recorded" case, step 6 feeds it real rows, and the formula
never has to be written a second time.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from django.db.models import Count, Q, QuerySet

from apps.academics.models import ClassSession, Course
from apps.attendance.models import AttendanceRecord
from apps.policy.models import SystemPolicy

if TYPE_CHECKING:  # pragma: no cover - typing only
    from core.services.student_directory import Standing

Status = AttendanceRecord.Status


def attendance_rate(present: int, late: int, excused: int, total: int) -> float | None:
    """The fraction of attendable sessions the student attended, or None.

    None means "no opinion yet", not zero: with no sessions, or with every
    session excused, the denominator is zero and there is no rate to show. The
    UI renders that as an em dash rather than inventing 0%.
    """
    for label, value in (
        ("present", present),
        ("late", late),
        ("excused", excused),
        ("total", total),
    ):
        if value < 0:
            raise ValueError(f"{label} count cannot be negative (got {value}).")

    attendable = total - excused
    if attendable <= 0:
        return None
    return (present + late) / attendable


def attendance_percentage(present: int, late: int, excused: int, total: int) -> float | None:
    """`attendance_rate` expressed as 0-100, for display and thresholds."""
    rate = attendance_rate(present, late, excused, total)
    return None if rate is None else rate * 100


# ===========================================================================
# Build-order step 7 — the figures the overview, analysis and warnings
# screens show. The two functions above are untouched: everything below
# calls them, and no percentage in the application is computed anywhere else.
# ===========================================================================


class Counted(Protocol):
    """Anything carrying the four numbers the rate formula is given.

    Structural rather than imported: `core.services.attendance_history`
    already imports this module for the formula, so importing its
    `SessionCounts` back would close a cycle. Taking the shape instead keeps
    every function below pure and testable with a plain stub.
    """

    present: int
    late: int
    excused: int
    total: int


# --- Warning stages ---------------------------------------------------------


def stage_for(percentage: float | None, policy: SystemPolicy) -> str | None:
    """The lowest warning stage this percentage falls below, or None.

    Design doc §8: "Step 7 picks the lowest stage a student's rate falls
    below." With the default ladder 75 / 65 / 50, a rate of 71 falls below
    FIRST only, 62 falls below FIRST and SECOND — so SECOND — and 45 falls
    below all three, so FINAL. Above every threshold there is no stage, and a
    student with no rate at all (every session excused) has no stage either:
    they are not a warning candidate, and must never be read as 0%.
    """
    if percentage is None:
        return None
    lowest: str | None = None
    for entry in policy.warning_stages:
        if percentage < entry["threshold"]:
            lowest = entry["stage"]
    return lowest


def stage_threshold(stage: str, policy: SystemPolicy) -> int | None:
    """The configured threshold for one stage name, or None if unknown."""
    for entry in policy.warning_stages:
        if entry["stage"] == stage:
            return int(entry["threshold"])
    return None


# --- Cohort metrics ---------------------------------------------------------


@dataclass(frozen=True)
class CohortMetrics:
    """What a group of students' counted attendance adds up to.

    Every percentage here is `attendance_percentage` applied to the summed
    counts, so the cohort figure and a student's own figure cannot disagree
    about what a rate means.
    """

    students: int
    present: int
    late: int
    excused: int
    total: int

    @property
    def percentage(self) -> float | None:
        return attendance_percentage(
            present=self.present, late=self.late, excused=self.excused, total=self.total
        )

    @property
    def absenteeism(self) -> float | None:
        """The complement of the rate: the share of attendable sessions missed."""
        rate = self.percentage
        return None if rate is None else 100.0 - rate

    @property
    def excused_share(self) -> float | None:
        """Excused absences as a share of every session that was held."""
        if self.total <= 0:
            return None
        return self.excused / self.total * 100


def cohort_metrics(counts: Iterable[Counted]) -> CohortMetrics:
    """Sum many students' counted semesters into one cohort figure."""
    students = present = late = excused = total = 0
    for item in counts:
        students += 1
        present += item.present
        late += item.late
        excused += item.excused
        total += item.total
    return CohortMetrics(
        students=students, present=present, late=late, excused=excused, total=total
    )


def percentages(counts: Iterable[Counted]) -> list[float | None]:
    """Each student's own percentage, in the order given."""
    return [
        attendance_percentage(
            present=item.present, late=item.late, excused=item.excused, total=item.total
        )
        for item in counts
    ]


def at_risk_count(values: Iterable[float | None], policy: SystemPolicy) -> int:
    """How many students sit below the policy threshold.

    One function behind both the dashboard's "Needs attention" card and the
    analysis screen's "At-risk students" card, so the two can never disagree.
    A student with no rate is not at risk: there is no opinion to have yet.
    """
    return sum(1 for value in values if value is not None and value < policy.at_risk_threshold)


# --- Participation health (the analysis donut) ------------------------------

#: Geometry of the donut, stated once so the service and the SVG agree.
DONUT_RADIUS = 54
DONUT_CIRCUMFERENCE = 2 * 3.141592653589793 * DONUT_RADIUS


@dataclass(frozen=True)
class ParticipationSplit:
    """The two-slice donut: good standing against needs support."""

    good: int
    needs_support: int
    threshold: int

    @property
    def rated(self) -> int:
        return self.good + self.needs_support

    @property
    def good_percentage(self) -> float | None:
        if self.rated <= 0:
            return None
        return self.good / self.rated * 100

    @property
    def needs_percentage(self) -> float | None:
        share = self.good_percentage
        return None if share is None else 100.0 - share

    @property
    def centre_label(self) -> str:
        share = self.good_percentage
        return "—" if share is None else f"{round(share)}%"

    @property
    def good_label(self) -> str:
        return self.centre_label

    @property
    def needs_label(self) -> str:
        share = self.needs_percentage
        return "—" if share is None else f"{round(share)}%"

    @property
    def caption(self) -> str:
        """`N students above the 75% threshold`, with the threshold from policy."""
        noun = "student" if self.good == 1 else "students"
        return f"{self.good} {noun} above the {self.threshold}% threshold"

    @property
    def radius(self) -> int:
        return DONUT_RADIUS

    @property
    def dash(self) -> str:
        """`arc gap` for the SVG circle's stroke-dasharray."""
        share = self.good_percentage or 0.0
        arc = DONUT_CIRCUMFERENCE * share / 100
        return f"{arc:.2f} {DONUT_CIRCUMFERENCE - arc:.2f}"


def participation_split(values: Iterable[float | None], policy: SystemPolicy) -> ParticipationSplit:
    """Split the rated students either side of the policy threshold."""
    rated = [value for value in values if value is not None]
    good = sum(1 for value in rated if value >= policy.at_risk_threshold)
    return ParticipationSplit(
        good=good,
        needs_support=len(rated) - good,
        threshold=int(policy.at_risk_threshold),
    )


# --- Per-course comparison (the analysis meters) ----------------------------


@dataclass(frozen=True)
class CourseRate:
    """One meter row: a course unit and the rate its roster achieved."""

    course: Course
    present: int
    late: int
    excused: int
    total: int

    @property
    def percentage(self) -> float | None:
        return attendance_percentage(
            present=self.present, late=self.late, excused=self.excused, total=self.total
        )

    @property
    def value_label(self) -> str:
        share = self.percentage
        return "—" if share is None else f"{round(share)}%"

    @property
    def meter_value(self) -> float:
        """What sizes the bar. The number beside it is the real representation."""
        return self.percentage or 0.0

    def tone(self, policy: SystemPolicy) -> str:
        """Green at or above the threshold, amber below — from `standing_for`.

        Imported here rather than at module scope: `student_directory` imports
        this module for the rate formula, so a module-level import would close
        a cycle. The mapping itself is not restated — it is the directory's.
        """
        from core.services.student_directory import standing_for

        standing: Standing = standing_for(self.percentage, policy)
        return standing.key


def course_rates(
    courses: QuerySet[Course] | Sequence[Course],
    today: dt.date,
) -> list[CourseRate]:
    """Each course's attendance rate, in course-code order.

    Three queries however many courses are passed. The denominator matches
    `attendance_history`'s: every enrolled student could have attended every
    elapsed, uncancelled session, so `total = elapsed sessions × enrolled`.
    Counting records instead would score a course on the registers somebody
    happened to save.
    """
    courses = list(courses)
    if not courses:
        return []

    shape = {
        row["pk"]: row
        for row in Course.objects.filter(pk__in=[course.pk for course in courses])
        .annotate(
            elapsed=Count(
                "sessions",
                filter=Q(sessions__session_date__lte=today)
                & ~Q(sessions__status=ClassSession.Status.CANCELLED),
                distinct=True,
            ),
            roster=Count("enrollments", distinct=True),
        )
        .values("pk", "elapsed", "roster")
    }

    tallies: dict[int, dict[str, int]] = {}
    rows = (
        AttendanceRecord.objects.filter(
            session__course__in=courses,
            session__session_date__lte=today,
        )
        .exclude(session__status=ClassSession.Status.CANCELLED)
        .values("session__course_id", "status")
        .annotate(tally=Count("id"))
    )
    for row in rows:
        tallies.setdefault(row["session__course_id"], {})[row["status"]] = row["tally"]

    rates: list[CourseRate] = []
    for course in sorted(courses, key=lambda item: item.code):
        counted = tallies.get(course.pk, {})
        measured = shape.get(course.pk, {"elapsed": 0, "roster": 0})
        rates.append(
            CourseRate(
                course=course,
                present=counted.get(Status.PRESENT, 0),
                late=counted.get(Status.LATE, 0),
                excused=counted.get(Status.EXCUSED, 0),
                total=measured["elapsed"] * measured["roster"],
            )
        )
    return rates


# --- Today's trend (the dashboard column chart) -----------------------------

#: The two-hour teaching periods UI_Design/dashboard.png labels. A bucket with
#: no session is omitted rather than drawn at 0%.
TREND_PERIODS: tuple[int, ...] = (8, 10, 12, 14, 16, 18)


@dataclass(frozen=True)
class TrendBar:
    """One column of the dashboard chart: a teaching period and its rate."""

    hour: int
    present: int
    late: int
    excused: int
    total: int
    is_current: bool

    @property
    def label(self) -> str:
        return f"{self.hour:02d}:00"

    @property
    def percentage(self) -> float | None:
        return attendance_percentage(
            present=self.present, late=self.late, excused=self.excused, total=self.total
        )

    @property
    def value_label(self) -> str:
        share = self.percentage
        return "—" if share is None else f"{round(share)}%"

    @property
    def height(self) -> float:
        return self.percentage or 0.0

    @property
    def tone(self) -> str:
        return "current" if self.is_current else "completed"


def period_for(moment: dt.time) -> int:
    """The two-hour bucket a time falls in: 09:30 is the 08:00 period."""
    first, last = TREND_PERIODS[0], TREND_PERIODS[-1]
    hour = min(max(moment.hour, first), last + 1)
    return min(last, first + (hour - first) // 2 * 2)


def trend_bars(
    sessions: QuerySet[ClassSession] | Sequence[ClassSession],
    now: dt.datetime,
) -> list[TrendBar]:
    """Today's attendance, one bar per teaching period that has a session.

    Each bar is the rate across the sessions whose `start_time` falls in that
    period, computed through `attendance_rate` like every other percentage.
    The bucket containing the current local time is the "current period" the
    screenshot renders in oxblood.
    """
    sessions = [session for session in sessions if session.status != ClassSession.Status.CANCELLED]
    if not sessions:
        return []

    rosters = dict(
        ClassSession.objects.filter(pk__in=[session.pk for session in sessions])
        .annotate(roster=Count("course__enrollments", distinct=True))
        .values_list("pk", "roster")
    )

    tallies: dict[int, dict[str, int]] = {}
    rows = (
        AttendanceRecord.objects.filter(session__in=sessions)
        .values("session_id", "status")
        .annotate(tally=Count("id"))
    )
    for row in rows:
        tallies.setdefault(row["session_id"], {})[row["status"]] = row["tally"]

    buckets: dict[int, dict[str, int]] = {}
    for session in sessions:
        bucket = buckets.setdefault(
            period_for(session.start_time),
            {"present": 0, "late": 0, "excused": 0, "total": 0},
        )
        counted = tallies.get(session.pk, {})
        bucket["present"] += counted.get(Status.PRESENT, 0)
        bucket["late"] += counted.get(Status.LATE, 0)
        bucket["excused"] += counted.get(Status.EXCUSED, 0)
        bucket["total"] += rosters.get(session.pk, 0)

    current = period_for(now.time())
    return [
        TrendBar(hour=hour, is_current=hour == current, **buckets[hour])
        for hour in TREND_PERIODS
        if hour in buckets
    ]


# --- Today's headline counts ------------------------------------------------


@dataclass(frozen=True)
class TodayCounts:
    """What the dashboard's first and third cards count."""

    present_today: int
    sessions_today: int
    in_session: int
    active_classes: int


def today_counts(
    sessions: QuerySet[ClassSession],
    courses: QuerySet[Course],
    now: dt.datetime,
) -> TodayCounts:
    """Attendance marked today, and how many classes are running.

    "Present today" counts students marked Present or Late at a session held
    today — the two statuses that mean the student attended (section 10.2).
    """
    today = now.date()
    todays = sessions.filter(session_date=today).exclude(status=ClassSession.Status.CANCELLED)
    present = AttendanceRecord.objects.filter(
        session__in=todays,
        status__in=(Status.PRESENT, Status.LATE),
    ).count()

    live = sum(1 for session in todays if session.start_time <= now.time() <= session.end_time)
    return TodayCounts(
        present_today=present,
        sessions_today=todays.count(),
        in_session=live,
        active_classes=courses.filter(is_active=True).count(),
    )


def present_on(sessions: QuerySet[ClassSession], day: dt.date) -> int:
    """How many students attended on one past day — the comparison baseline."""
    return AttendanceRecord.objects.filter(
        session__in=sessions.filter(session_date=day).exclude(status=ClassSession.Status.CANCELLED),
        status__in=(Status.PRESENT, Status.LATE),
    ).count()
