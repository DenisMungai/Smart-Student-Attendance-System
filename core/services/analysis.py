"""The overview and analysis screens, assembled from the figures.

`attendance_stats` owns every percentage and `attendance_history` owns the
counting; this module is what turns them into the cards, bars, meters and
donut that `UI_Design/dashboard.png` and `UI_Design/analytics.png` show. It
exists because neither of those two modules may import the other —
`attendance_history` already imports the rate formula, so the module that
needs both has to sit above them.

Nothing here touches a request (AGENTS.md section 6): the view passes the
user, whether that user is own-scoped, and the clock.

Two decisions worth stating:

* **Scoping is a queryset concern.** A lecturer's dashboard counts their own
  courses' sessions and their own students, because the querysets this module
  asks for are already narrowed (AGENTS.md section 11). No card is hidden and
  no template filters anything.
* **Comparison is a semester selector, not a second screen** (design doc
  brief E.6). `?semester=` puts a second set of course rates beside the
  current ones and rewrites the card meta lines; the layout is unchanged.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from urllib.parse import urlencode

from django.db.models import QuerySet
from django.urls import reverse

from apps.academics.models import ClassSession, Course, Semester
from apps.policy.models import SystemPolicy
from apps.students.models import Student
from core.services import (
    attendance_history,
    attendance_stats,
    course_directory,
    exports,
    register,
    student_directory,
)
from core.services.academic_calendar import current_semester
from core.services.attendance_stats import ParticipationSplit, TrendBar

#: How far back the "this week" and "vs last <weekday>" comparisons look.
COMPARISON_DAYS = 7


@dataclass(frozen=True)
class Card:
    """One KPI card: the four figures across the top of all three screens."""

    label: str
    value: str
    meta: str = ""
    tone: str = ""


@dataclass(frozen=True)
class ClassRow:
    """One row of "Classes in progress": a session and its course's rate."""

    session: ClassSession
    rate_label: str
    chip_key: str


@dataclass(frozen=True)
class QuickAction:
    """One pale tile on the dashboard. Every tile points at a real route."""

    label: str
    description: str
    url: str


@dataclass(frozen=True)
class MeterRow:
    """One "Attendance by course" row, with its comparison when one is asked for."""

    code: str
    title: str
    value_label: str
    meter_value: float
    tone: str
    comparison: str = ""


@dataclass(frozen=True)
class OverviewScreen:
    """Everything `templates/overview.html` renders."""

    cards: tuple[Card, ...]
    bars: list[TrendBar]
    chart_summary: str
    classes: list[ClassRow]
    quick_actions: tuple[QuickAction, ...]


@dataclass(frozen=True)
class AnalysisScreen:
    """Everything `templates/analysis/analysis.html` renders."""

    cards: tuple[Card, ...]
    meters: list[MeterRow]
    split: ParticipationSplit
    standing_key: str
    standing_label: str
    semesters: list[Semester]
    comparison: Semester | None
    comparison_label: str


# --- Scope ------------------------------------------------------------------


def scope_label(user: object, *, own_scoped: bool) -> str:
    """What an export's Scope row says about whose figures these are."""
    if not own_scoped:
        return exports.WHOLE_INSTITUTION
    name = getattr(user, "display_name", None) or getattr(user, "full_name", "")
    return f"Courses taught by {name}"


def scoped_students(user: object, *, own_scoped: bool) -> QuerySet[Student]:
    """The active students whose attendance this user's figures are about."""
    return student_directory.active_students(
        student_directory.visible_students(user, own_scoped=own_scoped)
    )


def scoped_courses(user: object, *, own_scoped: bool) -> QuerySet[Course]:
    """The course units this user's figures are about."""
    return course_directory.active_courses(
        course_directory.visible_courses(user, own_scoped=own_scoped)
    )


# --- Shared figures ---------------------------------------------------------


def _counted(
    students: Sequence[Student],
    semester: Semester | None,
    today: dt.date,
) -> list[attendance_history.SessionCounts]:
    """Every student's counted semester, once.

    Two queries for the whole cohort. Both the cohort average and the
    per-student percentages are derived from this one list, because asking
    twice would double the cost of every screen for the same answer.
    """
    summaries = attendance_history.summaries_for(students, semester, today)
    return [summaries[student.pk] for student in students]


def _display(percentage: float | None, *, decimals: int = 1) -> str:
    """A percentage as the screenshots print it: `88.4%`, or an em dash."""
    if percentage is None:
        return "—"
    return f"{percentage:.{decimals}f}%"


def _movement(now_value: float | None, then_value: float | None, period: str) -> tuple[str, str]:
    """`↑ 2.1 pts this semester` and the tone that colours it.

    The arrow is never the only signal: the sentence states the direction in
    words as well, and the figure it describes is the card's own value.
    """
    if now_value is None or then_value is None:
        return (f"No comparable figure {period}", "")
    delta = now_value - then_value
    if abs(delta) < 0.05:
        return (f"Unchanged {period}", "")
    arrow = "\u2191" if delta > 0 else "\u2193"
    tone = "good" if delta > 0 else "warning"
    return (f"{arrow} {abs(delta):.1f} pts {period}", tone)


# --- The overview dashboard -------------------------------------------------


def quick_actions() -> tuple[QuickAction, ...]:
    """The four tiles. Every one points at a route that exists today.

    "Generate report" reaches the reports screen, which is still the step-8
    placeholder — a live link to a real page that explains itself, never a
    dead control.
    """
    return (
        QuickAction(
            "Record attendance",
            "Open a live class register",
            reverse("attendance"),
        ),
        QuickAction("Add student", "Register a new student", reverse("student_register")),
        QuickAction("Generate report", "Prepare an official report", reverse("reports")),
        QuickAction("Manage courses", "Review today's timetable", reverse("courses")),
    )


def overview_screen(user: object, *, own_scoped: bool, now: dt.datetime) -> OverviewScreen:
    """The dashboard's four cards, its trend chart and its class list."""
    today = now.date()
    semester = current_semester()
    policy = SystemPolicy.load()

    sessions = register.visible_sessions(user, own_scoped=own_scoped)
    courses = scoped_courses(user, own_scoped=own_scoped)
    students = list(scoped_students(user, own_scoped=own_scoped))

    counts = attendance_stats.today_counts(sessions, courses, now)
    baseline_day = today - dt.timedelta(days=COMPARISON_DAYS)
    baseline = attendance_stats.present_on(sessions, baseline_day)

    counted = _counted(students, semester, today)
    cohort = attendance_stats.cohort_metrics(counted)
    before = attendance_stats.cohort_metrics(_counted(students, semester, baseline_day))
    rate_meta, rate_tone = _movement(cohort.percentage, before.percentage, "this semester")

    at_risk = attendance_stats.at_risk_count(attendance_stats.percentages(counted), policy)

    todays_sessions = [
        session
        for session in sessions.filter(session_date=today).select_related("course")
        if session.status != ClassSession.Status.CANCELLED
    ]
    bars = attendance_stats.trend_bars(todays_sessions, now)

    cards = (
        Card(
            "Present today",
            f"{counts.present_today:,}",
            *_present_meta(counts.present_today, baseline, baseline_day),
        ),
        Card("Attendance rate", _display(cohort.percentage), rate_meta, rate_tone),
        Card(
            "Active classes",
            f"{counts.active_classes:,}",
            f"{counts.in_session} currently in session",
            "blue",
        ),
        Card(
            "Needs attention",
            f"{at_risk:,}",
            f"Students below {policy.at_risk_threshold}%",
            "warning",
        ),
    )

    return OverviewScreen(
        cards=cards,
        bars=bars,
        chart_summary=_chart_summary(bars),
        classes=_class_rows(todays_sessions, now, today, policy),
        quick_actions=quick_actions(),
    )


def _present_meta(present: int, baseline: int, baseline_day: dt.date) -> tuple[str, str]:
    """`↑ 6.8% vs last Monday`, against the same weekday a week back."""
    weekday = baseline_day.strftime("%A")
    if baseline <= 0:
        return (f"No attendance recorded last {weekday}", "")
    change = (present - baseline) / baseline * 100
    if abs(change) < 0.05:
        return (f"Unchanged vs last {weekday}", "")
    arrow = "\u2191" if change > 0 else "\u2193"
    return (f"{arrow} {abs(change):.1f}% vs last {weekday}", "good" if change > 0 else "warning")


def _chart_summary(bars: Sequence[TrendBar]) -> str:
    """The sentence that carries the chart's shape in words (section 9.6)."""
    if not bars:
        return "No class sessions are scheduled today, so there is no attendance trend to show."
    rated = [bar for bar in bars if bar.percentage is not None]
    if not rated:
        return (
            f"{len(bars)} teaching period{'' if len(bars) == 1 else 's'} today, "
            "none of them with a saved register yet."
        )
    best = max(rated, key=lambda bar: bar.percentage or 0)
    worst = min(rated, key=lambda bar: bar.percentage or 0)
    return (
        f"Attendance across {len(bars)} teaching period"
        f"{'' if len(bars) == 1 else 's'} today, highest at {best.label} "
        f"({best.value_label}) and lowest at {worst.label} ({worst.value_label})."
    )


def _class_rows(
    sessions: Sequence[ClassSession],
    now: dt.datetime,
    today: dt.date,
    policy: SystemPolicy,
) -> list[ClassRow]:
    """Today's classes that have not finished, with their course's rate.

    The rate chip is the course's own attendance rate, so the figure beside a
    live class is the same one the analysis screen's meter shows for it.
    """
    running = [session for session in sessions if session.end_time >= now.time()]
    if not running:
        return []
    rates = {
        rate.course.pk: rate
        for rate in attendance_stats.course_rates({session.course for session in running}, today)
    }
    rows: list[ClassRow] = []
    for session in sorted(running, key=lambda item: (item.start_time, item.course.code)):
        rate = rates.get(session.course.pk)
        rows.append(
            ClassRow(
                session=session,
                rate_label=rate.value_label if rate else "—",
                chip_key=rate.tone(policy) if rate else "neutral",
            )
        )
    return rows


# --- The analysis screen ----------------------------------------------------


def comparison_semesters(current: Semester | None) -> list[Semester]:
    """Every semester but the current one, newest first (design doc E.6)."""
    queryset = Semester.objects.select_related("academic_year").order_by("-start_date")
    if current is not None:
        queryset = queryset.exclude(pk=current.pk)
    return list(queryset)


def semester_for(raw: str, current: Semester | None) -> Semester | None:
    """The semester `?semester=` names, if it is a real one and not the current."""
    if not raw or not raw.isdigit():
        return None
    return next(
        (item for item in comparison_semesters(current) if item.pk == int(raw)),
        None,
    )


def analysis_screen(
    user: object,
    *,
    own_scoped: bool,
    today: dt.date,
    comparison: Semester | None = None,
) -> AnalysisScreen:
    """The analysis screen's four cards, its meters and its donut."""
    semester = current_semester()
    policy = SystemPolicy.load()

    students = list(scoped_students(user, own_scoped=own_scoped))
    counted = _counted(students, semester, today)
    values = attendance_stats.percentages(counted)
    cohort = attendance_stats.cohort_metrics(counted)

    baseline_day = today - dt.timedelta(days=COMPARISON_DAYS)
    counted_before = _counted(students, semester, baseline_day)
    before = attendance_stats.cohort_metrics(counted_before)
    was_at_risk = attendance_stats.at_risk_count(
        attendance_stats.percentages(counted_before), policy
    )
    at_risk = attendance_stats.at_risk_count(values, policy)

    courses = scoped_courses(user, own_scoped=own_scoped)
    meters = _meter_rows(courses, today, policy, comparison)
    comparison_cohort = (
        attendance_stats.cohort_metrics(_counted(students, comparison, today))
        if comparison is not None
        else None
    )

    split = attendance_stats.participation_split(values, policy)
    standing = student_directory.standing_for(split.good_percentage, policy)

    return AnalysisScreen(
        cards=_analysis_cards(
            cohort, before, comparison, comparison_cohort, at_risk, was_at_risk, policy
        ),
        meters=meters,
        split=split,
        standing_key=standing.key,
        standing_label=_standing_label(standing.key),
        semesters=comparison_semesters(semester),
        comparison=comparison,
        comparison_label=exports.period_label(comparison) if comparison else "",
    )


def _standing_label(key: str) -> str:
    """The donut panel's header chip: Healthy / Monitor / At risk."""
    return {"good": "Healthy", "monitor": "Monitor", "warning": "At risk"}.get(
        key, "Not yet recorded"
    )


def _analysis_cards(
    cohort: attendance_stats.CohortMetrics,
    before: attendance_stats.CohortMetrics,
    comparison: Semester | None,
    comparison_cohort: attendance_stats.CohortMetrics | None,
    at_risk: int,
    was_at_risk: int,
    policy: SystemPolicy,
) -> tuple[Card, ...]:
    if comparison is not None and comparison_cohort is not None:
        period = f"vs {exports.period_label(comparison)}"
        average_meta, average_tone = _movement(
            cohort.percentage, comparison_cohort.percentage, period
        )
        absence_meta, absence_tone = _movement(
            cohort.absenteeism, comparison_cohort.absenteeism, period
        )
        absence_tone = {"good": "warning", "warning": "good"}.get(absence_tone, absence_tone)
    else:
        average_meta, average_tone = _movement(
            cohort.percentage, before.percentage, "this semester"
        )
        absence_meta, absence_tone = _movement(
            cohort.absenteeism, before.absenteeism, "this semester"
        )
        absence_tone = {"good": "warning", "warning": "good"}.get(absence_tone, absence_tone)

    new_at_risk = max(0, at_risk - was_at_risk)
    return (
        Card("Average attendance", _display(cohort.percentage), average_meta, average_tone),
        Card("Absenteeism", _display(cohort.absenteeism), absence_meta, absence_tone),
        Card(
            "At-risk students",
            f"{at_risk:,}",
            f"{new_at_risk} new this week"
            if new_at_risk
            else f"Below {policy.at_risk_threshold}% this semester",
            "warning",
        ),
        Card(
            "Excused absences",
            _display(cohort.excused_share),
            "Share of every session held",
            "blue",
        ),
    )


def _meter_rows(
    courses: QuerySet[Course],
    today: dt.date,
    policy: SystemPolicy,
    comparison: Semester | None,
) -> list[MeterRow]:
    """One meter per course unit, with the comparison semester beside it."""
    rates = attendance_stats.course_rates(courses, today)
    previous: dict[str, str] = {}
    if comparison is not None:
        previous = {
            rate.course.code: rate.value_label
            for rate in attendance_stats.course_rates(
                Course.objects.filter(semester=comparison), today
            )
        }

    rows: list[MeterRow] = []
    for rate in rates:
        rows.append(
            MeterRow(
                code=rate.course.code,
                title=rate.course.title,
                value_label=rate.value_label,
                meter_value=rate.meter_value,
                tone=rate.tone(policy),
                comparison=previous.get(rate.course.code, "—" if comparison else ""),
            )
        )
    return rows


def compare_url(semester: Semester | None, semesters: Sequence[Semester]) -> str:
    """Where `Compare semesters →` goes: the next semester in the list.

    The panel action is a real link rather than a scripted control, and the
    select beneath it is the full chooser; both write the same `?semester=`.
    """
    if not semesters:
        return reverse("analysis")
    if semester is None:
        target = semesters[0]
    else:
        index = next(
            (i for i, item in enumerate(semesters) if item.pk == semester.pk),
            len(semesters) - 1,
        )
        if index + 1 >= len(semesters):
            return reverse("analysis")
        target = semesters[index + 1]
    return f"{reverse('analysis')}?{urlencode({'semester': target.pk})}"


# --- Exports ----------------------------------------------------------------


def overview_csv_rows(
    user: object,
    *,
    own_scoped: bool,
    now: dt.datetime,
    screen: OverviewScreen,
) -> Iterator[list[str]]:
    """The dashboard's `Export summary`: its cards, its trend and its classes."""
    yield from exports.header_rows(
        title="Attendance summary",
        period=exports.period_label(current_semester()),
        scope=scope_label(user, own_scoped=own_scoped),
        actor=user,
        generated_at=now,
    )
    yield ["Measure", "Value", "Note"]
    for card in screen.cards:
        yield [card.label, card.value, card.meta]

    yield []
    yield ["Teaching period", "Attendance rate"]
    for bar in screen.bars:
        yield [bar.label, bar.value_label]

    yield []
    yield ["Course", "Title", "Venue", "Starts", "Ends", "Rate"]
    for row in screen.classes:
        session = row.session
        yield [
            session.course.code,
            session.course.title,
            session.venue,
            session.start_time.strftime("%H:%M"),
            session.end_time.strftime("%H:%M"),
            row.rate_label,
        ]


def analysis_csv_rows(
    user: object,
    *,
    own_scoped: bool,
    now: dt.datetime,
    screen: AnalysisScreen,
) -> Iterator[list[str]]:
    """The analysis screen's `Download analysis`: cards, meters and the split."""
    yield from exports.header_rows(
        title="Attendance analysis",
        period=exports.period_label(current_semester()),
        scope=scope_label(user, own_scoped=own_scoped),
        actor=user,
        generated_at=now,
    )
    yield ["Measure", "Value", "Note"]
    for card in screen.cards:
        yield [card.label, card.value, card.meta]

    yield []
    header = ["Course", "Title", "Attendance rate"]
    if screen.comparison is not None:
        header.append(screen.comparison_label)
    yield header
    for meter in screen.meters:
        row = [meter.code, meter.title, meter.value_label]
        if screen.comparison is not None:
            row.append(meter.comparison)
        yield row

    yield []
    yield ["Participation", "Students", "Share"]
    yield [
        "Good standing",
        str(screen.split.good),
        _display(screen.split.good_percentage, decimals=0),
    ]
    yield [
        "Needs support",
        str(screen.split.needs_support),
        _display(screen.split.needs_percentage, decimals=0),
    ]
