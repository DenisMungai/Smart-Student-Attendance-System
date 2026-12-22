"""The attendance warnings screen, and the act of issuing a warning.

`UI_Design/warnings.png` and brief E. Two things live here: the candidate
rows the screen lists, and the write that turns a candidate into an
`AttendanceWarning`.

Three decisions shape this module:

* **Warnings are issued by staff, never generated.** Nothing in a job or a
  save hook writes a row. The list below is derived from `AttendanceRecord`
  and `SystemPolicy` on every request; a warning exists only because somebody
  with `warnings.issue` chose to issue it. That keeps `AttendanceRecord` the
  single source of attendance truth and keeps the model a record of human
  decisions.
* **The Warning stage column shows the issued stage, not the eligible one.**
  `warnings.png` shows a student at 71% reading "Monitor" while one at 62%
  reads "First warning" — figures that no derived ladder produces. So the
  column renders the stage of the student's most recent *open* warning, and
  a student below the threshold with no open warning reads "Monitor".
* **`attendance_rate_at_issue` is a snapshot.** It is captured here, at the
  moment of issue, and never recomputed: a warning records what was true when
  it was issued. The live Attendance column will legitimately differ from it.

Services never import `django.http` and never touch a request (section 6).
"""

from __future__ import annotations

import datetime as dt
import logging
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from django.db import transaction
from django.db.models import Max, Q, QuerySet
from django.urls import reverse
from django.utils import timezone

from apps.attendance.models import AttendanceRecord, AttendanceWarning
from apps.policy.models import SystemPolicy
from apps.students.models import Student
from core.services import attendance_history, attendance_stats, exports, student_directory
from core.services.academic_calendar import current_semester
from core.services.analysis import Card, scope_label, scoped_students

logger = logging.getLogger(__name__)

#: An open warning older than this is a follow-up somebody owes the student.
FOLLOW_UP_DAYS = 7

#: The amber chip a student below the threshold carries before any warning
#: has been issued to them. It is not an `AttendanceWarning.Stage`: no row
#: exists yet, which is exactly what the chip says.
MONITOR = "MONITOR"
MONITOR_LABEL = "Monitor"

#: Toolbar options, worst last, with Monitor first because it is the state
#: most rows on a fresh screen are in.
STAGE_FILTERS: list[tuple[str, str]] = [
    (MONITOR, MONITOR_LABEL),
    *[(stage.value, stage.label) for stage in AttendanceWarning.Stage],
]

#: What `next_action` records when a warning is issued from this screen.
DEFAULT_NEXT_ACTION = "Review participation with the student and record the outcome."


class WarningNotWarranted(Exception):
    """Raised when a student's rate is not below any configured stage.

    Issuing is refused rather than quietly recorded at the mildest stage: a
    warning against a student who is meeting the policy would be a false
    record about a named person.
    """


@dataclass(frozen=True)
class WarningRow:
    """One row of the warnings table."""

    student: Student
    percentage: float | None
    last_present: dt.date | None
    warning: AttendanceWarning | None
    #: The Attendance column's chip key, resolved against policy when the row
    #: is built so the template does no deciding of its own.
    chip: str = "neutral"
    #: The stage this rate would earn, or None when it is below the at-risk
    #: threshold but above every warning stage. The two numbers are separate
    #: policy values, so that gap is real and the screen must not pretend a
    #: warning can be issued in it.
    eligible_stage: str | None = None

    @property
    def rate_display(self) -> str:
        if self.percentage is None:
            return student_directory.NO_RATE_DISPLAY
        return f"{round(self.percentage)}%"

    @property
    def stage(self) -> str:
        """The issued stage, or `MONITOR` when no warning is open."""
        return self.warning.stage if self.warning is not None else MONITOR

    @property
    def stage_label(self) -> str:
        return self.warning.get_stage_display() if self.warning is not None else MONITOR_LABEL

    @property
    def stage_chip(self) -> str:
        """Red once a warning is open, amber while the student is only watched."""
        return "warning" if self.warning is not None else "monitor"

    @property
    def is_monitor(self) -> bool:
        return self.warning is None

    @property
    def can_issue(self) -> bool:
        """Whether a warning can actually be written for this row.

        A student below the at-risk threshold but above every warning stage is
        watched, not warned: offering `Issue warning` there would be a control
        that refuses itself.
        """
        return self.warning is None and self.eligible_stage is not None

    @property
    def action_label(self) -> str:
        """`Contact` is gone (AGENTS.md section 9.8); the column still acts."""
        return "Issue warning" if self.can_issue else "Review"

    @property
    def action_url(self) -> str:
        if self.can_issue:
            return reverse("warning_issue", args=[self.student.student_id])
        return f"{reverse('student_profile', args=[self.student.student_id])}?tab=attendance"


def attendance_chip(percentage: float | None, policy: SystemPolicy) -> str:
    """The Attendance column's chip: red below the second stage, amber above.

    Read from the policy ladder rather than from a literal, so moving a stage
    in Settings moves the colours with it (AGENTS.md section 10.4).
    """
    if percentage is None:
        return "neutral"
    second = attendance_stats.stage_threshold(AttendanceWarning.Stage.SECOND, policy)
    if second is not None and percentage < second:
        return "warning"
    if percentage < policy.at_risk_threshold:
        return "monitor"
    return "good"


# --- Candidate rows ---------------------------------------------------------


def open_warnings(students: Sequence[Student]) -> dict[int, AttendanceWarning]:
    """Each student's most recent open warning, keyed by student primary key."""
    latest: dict[int, AttendanceWarning] = {}
    rows = (
        AttendanceWarning.objects.filter(
            student__in=students,
            status=AttendanceWarning.Status.OPEN,
        )
        .select_related("student", "course")
        .order_by("student_id", "-issued_at", "-pk")
    )
    for warning in rows:
        latest.setdefault(warning.student_id, warning)
    return latest


def last_present_dates(students: Sequence[Student]) -> dict[int, dt.date]:
    """The most recent session each student actually attended, in one query."""
    rows = (
        AttendanceRecord.objects.filter(
            student__in=students,
            status__in=(AttendanceRecord.Status.PRESENT, AttendanceRecord.Status.LATE),
        )
        .values("student_id")
        .annotate(last=Max("session__session_date"))
    )
    return {row["student_id"]: row["last"] for row in rows}


def candidate_rows(
    students: Sequence[Student],
    policy: SystemPolicy,
    *,
    today: dt.date | None = None,
) -> list[WarningRow]:
    """Every student the screen has something to say about.

    A student appears when they are below the policy threshold, or when a
    warning is open against them — the second case matters, because a student
    whose attendance has recovered still has an open warning somebody must
    close. A student with no rate at all (every session excused) appears in
    neither case: there is no opinion to have yet.

    Four queries however many students are passed.
    """
    students = list(students)
    if not students:
        return []

    today = today or timezone.localdate()
    summaries = attendance_history.summaries_for(students, current_semester(), today)
    warnings = open_warnings(students)
    attended = last_present_dates(students)

    rows: list[WarningRow] = []
    for student in students:
        percentage = summaries[student.pk].percentage
        warning = warnings.get(student.pk)
        below = percentage is not None and percentage < policy.at_risk_threshold
        if not below and warning is None:
            continue
        rows.append(
            WarningRow(
                student=student,
                percentage=percentage,
                last_present=attended.get(student.pk),
                warning=warning,
                chip=attendance_chip(percentage, policy),
                eligible_stage=attendance_stats.stage_for(percentage, policy),
            )
        )
    rows.sort(key=lambda row: row.percentage if row.percentage is not None else 101)
    return rows


def apply_filters(
    rows: Sequence[WarningRow],
    *,
    search: str = "",
    stage: str = "",
    department: str = "",
) -> list[WarningRow]:
    """Narrow the derived rows by the toolbar's three controls.

    Filtering happens on the rows rather than in SQL because two of the three
    columns the toolbar filters are themselves derived — the stage comes from
    the open warning, and the row only exists because of a computed rate.
    """
    search = (search or "").strip().lower()
    filtered = list(rows)
    if search:
        filtered = [
            row
            for row in filtered
            if search in row.student.full_name.lower()
            or search in row.student.student_id.lower()
            or search in row.student.registration_number.lower()
        ]
    if stage:
        filtered = [row for row in filtered if row.stage == stage]
    if department and department.isdigit():
        filtered = [row for row in filtered if row.student.department_id == int(department)]
    return filtered


def monitor_rows(rows: Sequence[WarningRow]) -> list[WarningRow]:
    """The rows `Bulk issue warning` would act on.

    Only rows that would really produce a warning: no warning open already,
    and a rate below one of the configured stages. The confirmation states an
    exact count, so the count has to be the number of rows that will change.
    """
    return [row for row in rows if row.can_issue]


# --- The four KPI cards -----------------------------------------------------


def warning_cards(
    rows: Sequence[WarningRow],
    scope: QuerySet[AttendanceWarning],
    policy: SystemPolicy,
    *,
    today: dt.date | None = None,
) -> tuple[Card, ...]:
    """`warnings.png`'s four cards, counted from the rows and the stored rows."""
    today = today or timezone.localdate()
    below = sum(
        1
        for row in rows
        if row.percentage is not None and row.percentage < policy.at_risk_threshold
    )
    issued = scope.count()
    still_open = scope.filter(status=AttendanceWarning.Status.OPEN).count()
    due = scope.filter(
        status=AttendanceWarning.Status.OPEN,
        issued_at__date__lte=today - dt.timedelta(days=FOLLOW_UP_DAYS),
    ).count()
    resolved = scope.filter(
        status=AttendanceWarning.Status.RESOLVED,
        issued_at__year=today.year,
        issued_at__month=today.month,
    ).count()

    return (
        Card(
            f"Students below {policy.at_risk_threshold}%",
            f"{below:,}",
            f"{len(rows) - below} with an open warning above it"
            if len(rows) > below
            else "Derived from saved attendance records",
            "warning",
        ),
        Card(
            "Warnings issued",
            f"{issued:,}",
            f"{still_open} still open",
        ),
        Card(
            "Follow-ups due",
            f"{due:,}",
            f"Open for more than {FOLLOW_UP_DAYS} days",
            "monitor",
        ),
        Card(
            "Resolved this month",
            f"{resolved:,}",
            f"Issued and closed in {today.strftime('%B')}",
            "good",
        ),
    )


def visible_warnings(user: object, *, own_scoped: bool) -> QuerySet[AttendanceWarning]:
    """The stored warnings this user may count, scoped in the queryset.

    A lecturer counts warnings against the students on their own courses —
    including ones a coordinator issued, because the lecturer's screen must
    not claim a student has no warning when they have one.
    """
    queryset = AttendanceWarning.objects.select_related("student", "issued_by", "course")
    if not own_scoped:
        return queryset
    if user is None:
        return queryset.none()
    return queryset.filter(
        Q(student__enrollments__course__lecturer=user) | Q(course__lecturer=user)
    ).distinct()


# --- Issuing ----------------------------------------------------------------


@transaction.atomic
def issue_warning(
    student: Student,
    actor: object,
    policy: SystemPolicy,
    *,
    today: dt.date | None = None,
    next_action: str = DEFAULT_NEXT_ACTION,
) -> AttendanceWarning:
    """Write one warning, with the student's rate snapshotted at this moment.

    `issued_by` is the caller the view took from `request.user`; it is never
    read from a form, so a posted staff id cannot claim someone else's name.
    """
    today = today or timezone.localdate()
    percentage = attendance_history.summary_for(student, current_semester(), today).percentage
    stage = attendance_stats.stage_for(percentage, policy)
    if stage is None or percentage is None:
        raise WarningNotWarranted(
            f"{student.full_name} is not below any warning stage, so no warning was issued."
        )

    warning = AttendanceWarning.objects.create(
        student=student,
        stage=stage,
        attendance_rate_at_issue=percentage,
        issued_by=actor,
        next_action=next_action,
    )
    logger.info(
        "Attendance warning issued: student=%s stage=%s rate=%.1f by user=%s",
        student.student_id,
        stage,
        percentage,
        getattr(actor, "pk", None),
    )
    return warning


def bulk_issue(
    students: Sequence[Student],
    actor: object,
    policy: SystemPolicy,
    *,
    today: dt.date | None = None,
) -> list[AttendanceWarning]:
    """One warning per selected student. A student who no longer qualifies is skipped."""
    issued: list[AttendanceWarning] = []
    for student in students:
        try:
            issued.append(issue_warning(student, actor, policy, today=today))
        except WarningNotWarranted:
            logger.info(
                "Bulk issue skipped %s: no longer below a warning stage.",
                student.student_id,
            )
    return issued


def issue_confirmation(warning: AttendanceWarning) -> str:
    """The success banner: names the record and the action (section 15)."""
    return (
        f"{warning.get_stage_display()} issued to {warning.student.full_name} "
        f"at {warning.rate_display} attendance."
    )


def bulk_confirmation(issued: Sequence[AttendanceWarning]) -> str:
    if not issued:
        return "No warnings were issued: none of those students is below a warning stage."
    if len(issued) == 1:
        return issue_confirmation(issued[0])
    return f"{len(issued)} attendance warnings were issued."


# --- Export -----------------------------------------------------------------

CSV_HEADER: list[str] = [
    "Student ID",
    "Registration number",
    "Full name",
    "Programme",
    "Department",
    "Attendance rate",
    "Last present",
    "Warning stage",
    "Warning status",
    "Issued on",
    "Rate when issued",
    "Next action",
]


def csv_rows(
    rows: Sequence[WarningRow],
    user: object,
    *,
    own_scoped: bool,
    generated_at: dt.datetime,
) -> Iterator[list[str]]:
    """`Export warning list`, carrying exactly what the screen already shows."""
    yield from exports.header_rows(
        title="Attendance warnings",
        period=exports.period_label(current_semester()),
        scope=scope_label(user, own_scoped=own_scoped),
        actor=user,
        generated_at=generated_at,
    )
    yield CSV_HEADER
    for row in rows:
        warning = row.warning
        yield [
            row.student.student_id,
            row.student.registration_number,
            row.student.full_name,
            row.student.programme.name,
            row.student.department.name,
            row.rate_display,
            row.last_present.isoformat() if row.last_present else "",
            row.stage_label,
            warning.get_status_display() if warning else "",
            warning.issued_at.date().isoformat() if warning else "",
            warning.rate_display if warning else "",
            warning.next_action if warning else "",
        ]


def screen_rows(
    user: object,
    policy: SystemPolicy,
    *,
    own_scoped: bool,
    search: str = "",
    stage: str = "",
    department: str = "",
    today: dt.date | None = None,
) -> tuple[list[WarningRow], list[WarningRow]]:
    """The screen's unfiltered and filtered rows, in one call.

    Both are needed on every render: the cards count the unfiltered rows, the
    table lists the filtered ones, and deriving them twice would double the
    queries.
    """
    everything = candidate_rows(
        scoped_students(user, own_scoped=own_scoped),
        policy,
        today=today,
    )
    return everything, apply_filters(everything, search=search, stage=stage, department=department)
