"""Assembling a roster, deciding a status, and saving a register.

The view parses the request and renders; everything that *decides* a value on
the attendance register lives here and is unit-testable without HTTP
(AGENTS.md section 6). Nothing in this module imports `django.http` or sees a
request object.

Four decisions live here and nowhere else:

* **The late window is policy, never a constant.** `derive_status` reads
  `SystemPolicy.late_after_minutes`; a bare `10` in this file would be a
  defect (AGENTS.md section 10.4).
* **The arrival stamp depends on the clock being inside the session.** Inside
  the window the checkbox stamps the current time; outside it, the session's
  own start time. That is what stops a register backfilled a fortnight later
  marking a whole class Late (design doc decision 12).
* **A submitted row is read against what is stored, not against a hidden
  "changed" flag.** The form renders the stored values, so "the submitted
  status differs from the stored one" *is* "the user changed the status".
  That keeps the resolution honest even if the page was open for an hour.
* **One save writes one audit row, and a save that changed nothing writes
  none.** AGENTS.md section 10.5 requires exactly one row listing every
  changed row; with nothing changed there is nothing to list, and a history
  of empty saves would bury the real ones on the audit screen.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from django.db import transaction
from django.db.models import Count, Q, QuerySet
from django.utils import timezone

from apps.academics.models import ClassSession
from apps.attendance.models import CHANGE_DETAIL_LIMIT, AttendanceRecord, RegisterSaveAudit
from apps.policy.models import SystemPolicy
from apps.students.models import Student
from core.services.session_planner import session_window
from core.templatetags.format_tags import clock

Status = AttendanceRecord.Status

#: The four statuses, in the order the row menu and the bulk control offer
#: them. Exactly four, never a fifth (AGENTS.md section 10.1).
STATUS_ORDER: tuple[str, ...] = (
    Status.PRESENT,
    Status.LATE,
    Status.ABSENT,
    Status.EXCUSED,
)

#: The statuses that count as having attended, for the rate's numerator.
ATTENDED: frozenset[str] = frozenset({Status.PRESENT, Status.LATE})


@dataclass(frozen=True)
class StatusChip:
    """A status chip: key for CSS, label for people.

    One mapping, so the register, the student profile's attendance tab, the
    audit screen and any later screen cannot colour the same status three
    ways. The label always renders, so colour is never the only signal
    (AGENTS.md section 16).
    """

    key: str
    label: str


#: Transcribed from `UI_Design/attendance.png`: Present green, Late amber,
#: Absent oxblood, Excused blue.
STATUS_CHIPS: dict[str, StatusChip] = {
    Status.PRESENT: StatusChip("good", "Present"),
    Status.LATE: StatusChip("monitor", "Late"),
    Status.ABSENT: StatusChip("warning", "Absent"),
    Status.EXCUSED: StatusChip("blue", "Excused"),
}

NOT_MARKED = StatusChip("neutral", "Not marked")


def chip_for(status: str | None) -> StatusChip:
    """The chip for a stored status, or the neutral one when nothing is stored."""
    if status is None:
        return NOT_MARKED
    return STATUS_CHIPS.get(status, NOT_MARKED)


#: The four statuses as `(value, label)`, for a form's choices.
STATUS_CHOICES: list[tuple[str, str]] = [
    (status, STATUS_CHIPS[status].label) for status in STATUS_ORDER
]


# --- Sessions ---------------------------------------------------------------


def visible_sessions(user: object, *, own_scoped: bool) -> QuerySet[ClassSession]:
    """Every class session this user may take a register for.

    A lecturer is narrowed to the sessions on the courses they are assigned
    to — in the queryset, never in the template (AGENTS.md section 11), so a
    lecturer who types another course's session id gets a 404 rather than
    someone else's roster.
    """
    queryset = ClassSession.objects.select_related("course__lecturer", "course__semester")
    if not own_scoped:
        return queryset
    if user is None:
        return queryset.none()
    return queryset.filter(course__lecturer=user)


def sessions_on(queryset: QuerySet[ClassSession], day: dt.date) -> QuerySet[ClassSession]:
    """One day's sessions, with their roster sizes, in timetable order.

    The enrolled count is annotated rather than counted per card: the session
    list is a loop, and a query inside it would be an N+1 (AGENTS.md 18).
    """
    return (
        queryset.filter(session_date=day)
        .annotate(enrolled=Count("course__enrollments", distinct=True))
        .order_by("start_time", "course__code")
    )


def live_count(sessions: list[ClassSession], now: dt.datetime) -> int:
    """How many of these sessions the clock is currently inside.

    The screenshot reads `8 live` against a larger timetable than the demo
    database holds; this counts what is really there (AGENTS.md section 9.8).
    """
    return sum(1 for session in sessions if is_live(session, now))


def is_live(session: ClassSession, now: dt.datetime) -> bool:
    """Whether `now` falls inside the session's window."""
    if session.status == ClassSession.Status.CANCELLED:
        return False
    start, end = session_window(session)
    return start <= now <= end


def session_card_meta(session: ClassSession) -> str:
    """A session card's second line: `LT 3 · 86 students · 10:00–12:00`."""
    enrolled = getattr(session, "enrolled", 0)
    noun = "student" if enrolled == 1 else "students"
    return f"{session.venue} · {enrolled} {noun} · {session.time_display}"


def session_window_sentence(session: ClassSession) -> str:
    """The page header's supporting line: `Monday · 16 November 2026 · 10:00–12:00`."""
    day = session.session_date
    return (
        f"{day.strftime('%A')} · {day.day:02d} {day.strftime('%B')} {day.year} "
        f"· {session.time_display}"
    )


# --- Roster -----------------------------------------------------------------


@dataclass(frozen=True)
class RosterEntry:
    """One roster line: the enrolled student and whatever is stored for them."""

    student: Student
    record: AttendanceRecord | None

    @property
    def status(self) -> str:
        """The stored status, or `ABSENT` when nothing has been recorded yet.

        Absent is the honest default: the roster lists everyone enrolled, and
        a student with no record has not been marked present.
        """
        return self.record.status if self.record else Status.ABSENT

    @property
    def chip(self) -> StatusChip:
        return chip_for(self.status)

    @property
    def present(self) -> bool:
        return self.status in ATTENDED

    @property
    def arrival(self) -> dt.time | None:
        return self.record.arrival_time if self.record else None

    @property
    def departure(self) -> dt.time | None:
        return self.record.departure_time if self.record else None


def roster_students(session: ClassSession, *, search: str = "") -> QuerySet[Student]:
    """Every student enrolled on this session's course, in name order.

    Enrolment is the only origin of a roster (AGENTS.md section 8). Search
    narrows by name or student ID, which is what the roster toolbar posts.
    """
    queryset = Student.objects.filter(enrollments__course_id=session.course_id).distinct()
    search = (search or "").strip()
    if search:
        queryset = queryset.filter(Q(full_name__icontains=search) | Q(student_id__icontains=search))
    return queryset.order_by("full_name", "student_id")


def roster_for(
    session: ClassSession,
    students: QuerySet[Student] | list[Student],
) -> list[RosterEntry]:
    """Pair each student with their stored record, in roster order.

    One extra query however long the roster is: the records are fetched in a
    single `IN` and joined in memory. A per-row lookup would be the N+1 that
    acceptance criterion 16 asserts against.
    """
    students = list(students)
    # `record.student_id` is the foreign key's column, not `Student.student_id`
    # the registry prints on a card. Both exist; this dictionary is keyed on
    # the primary key, which is what `student.pk` below supplies.
    records = {
        record.student_id: record
        for record in AttendanceRecord.objects.filter(session=session, student__in=students)
    }
    return [RosterEntry(student, records.get(student.pk)) for student in students]


def roster_sub_line(enrolled: int, session: ClassSession) -> str:
    """The roster panel's second line: `86 enrolled · 16 Nov 2026`."""
    day = session.session_date
    return f"{enrolled} enrolled · {day.day:02d} {day.strftime('%b')} {day.year}"


# --- Deciding a status ------------------------------------------------------


def minutes_after_start(arrival: dt.time, session: ClassSession) -> float:
    """How late, in minutes, an arrival is against the session's start time.

    Computed on datetimes rather than on `time` values so that a session
    whose late window crosses midnight cannot wrap and call the whole class
    late.
    """
    start = dt.datetime.combine(session.session_date, session.start_time)
    at = dt.datetime.combine(session.session_date, arrival)
    return (at - start).total_seconds() / 60


def derive_status(
    arrival: dt.time | None,
    session: ClassSession,
    policy: SystemPolicy,
) -> str:
    """`LATE` when the arrival is past the policy window, else `PRESENT`.

    The window is `SystemPolicy.late_after_minutes`, read every time. A bare
    `10` here would be the defect AGENTS.md section 10.4 names.

    No arrival at all is `ABSENT`: nothing was recorded, which is exactly
    what that status means (AGENTS.md section 10.1).
    """
    if arrival is None:
        return Status.ABSENT
    if minutes_after_start(arrival, session) > policy.late_after_minutes:
        return Status.LATE
    return Status.PRESENT


def stamp_arrival(session: ClassSession, now: dt.datetime) -> dt.time:
    """The time the row checkbox writes into `arrival_time`.

    Inside the session window that is the current time. Outside it — the
    register being backfilled, or opened before the class — it is the
    session's own start time, so backfilling never marks a whole class Late
    (design doc decision 12).
    """
    start, end = session_window(session)
    if start <= now <= end:
        return timezone.localtime(now).time().replace(second=0, microsecond=0)
    return session.start_time


# --- Saving -----------------------------------------------------------------


@dataclass(frozen=True)
class RegisterRow:
    """One submitted roster row, as the form cleaned it."""

    student_id: str
    present: bool
    arrival: dt.time | None
    departure: dt.time | None
    status: str


@dataclass(frozen=True)
class ResolvedRow:
    """What a submitted row means once read against what is stored."""

    student: Student
    status: str
    arrival: dt.time | None
    departure: dt.time | None


@dataclass(frozen=True)
class RegisterSaveResult:
    """What one save did, for the confirmation banner and for the tests."""

    created: int
    updated: int
    rows_changed: int
    audit: RegisterSaveAudit | None
    counts: dict[str, int]

    @property
    def changed(self) -> bool:
        return self.rows_changed > 0


class RosterChanged(Exception):
    """A submitted row names a student who is not on this session's roster.

    Raised rather than silently skipped: the save is refused whole, and the
    operator is told to reload, because a partly-applied register is exactly
    the state the transaction exists to prevent.
    """


def resolve_row(
    row: RegisterRow,
    entry: RosterEntry,
    session: ClassSession,
    policy: SystemPolicy,
    now: dt.datetime,
) -> ResolvedRow:
    """Decide one row's status from what was submitted against what is stored.

    Precedence, highest first:

    1. **An explicit status wins.** Staff may override any derived status, and
       the override is audited (AGENTS.md section 10.3).
    2. **Ticking the checkbox** stamps an arrival if the row has none and
       derives Present or Late from it.
    3. **Unticking it** returns the row to Absent and clears the arrival, so
       the control is not a one-way door.
    4. **Editing the arrival alone** derives the status from the new time;
       clearing it returns the row to Absent.
    5. **Nothing else changed** leaves the stored status exactly as it was —
       which is what keeps an Excused row excused when a colleague saves the
       register again.
    """
    stored_status = entry.status
    arrival = row.arrival
    departure = row.departure

    if row.status != stored_status:
        return ResolvedRow(entry.student, row.status, arrival, departure)

    if row.present != entry.present:
        if row.present:
            arrival = arrival or stamp_arrival(session, now)
            return ResolvedRow(
                entry.student, derive_status(arrival, session, policy), arrival, departure
            )
        return ResolvedRow(entry.student, Status.ABSENT, None, departure)

    if arrival != entry.arrival:
        return ResolvedRow(
            entry.student, derive_status(arrival, session, policy), arrival, departure
        )

    return ResolvedRow(entry.student, stored_status, arrival, departure)


def _detail_entry(student: Student, field: str, old: object, new: object) -> dict[str, object]:
    """One line of `change_detail`, in the shape the audit screen reads."""
    return {
        "student_id": student.student_id,
        "student": student.full_name,
        "field": field,
        "from": _readable(old),
        "to": _readable(new),
    }


def _readable(value: object) -> str | None:
    """A JSON-safe, human-readable rendering of an audited value."""
    if value is None:
        return None
    if isinstance(value, dt.time):
        return clock(value)
    if isinstance(value, str) and value in STATUS_CHIPS:
        return STATUS_CHIPS[value].label
    return str(value)


def _row_changes(resolved: ResolvedRow, entry: RosterEntry) -> list[dict[str, object]]:
    """Every audited field this row changed. Empty means the row is untouched."""
    changes: list[dict[str, object]] = []
    if resolved.status != entry.status or entry.record is None:
        changes.append(
            _detail_entry(
                resolved.student,
                "status",
                entry.record.status if entry.record else None,
                resolved.status,
            )
        )
    if resolved.arrival != entry.arrival:
        changes.append(_detail_entry(resolved.student, "arrival", entry.arrival, resolved.arrival))
    if resolved.departure != entry.departure:
        changes.append(
            _detail_entry(resolved.student, "departure", entry.departure, resolved.departure)
        )
    return changes


@transaction.atomic
def save_register(
    session: ClassSession,
    rows: list[RegisterRow],
    staff: object,
    now: dt.datetime,
    *,
    policy: SystemPolicy | None = None,
) -> RegisterSaveResult:
    """Write one record per submitted roster row, and one audit row if anything changed.

    Absent rows are written, not skipped: the screenshot shows an explicit
    `Absent` chip and decision 12 treats absence as a recorded state. The rate
    formula is unaffected either way — its denominator counts `ClassSession`
    rows, never records (AGENTS.md section 10.2).

    The whole save is one transaction: a half-written register is not a state
    the database may hold.
    """
    policy = policy or SystemPolicy.load()
    submitted = {row.student_id: row for row in rows}

    students = list(
        Student.objects.filter(
            enrollments__course_id=session.course_id,
            student_id__in=list(submitted),
        ).distinct()
    )
    if len(students) != len(submitted):
        raise RosterChanged(
            "The roster changed while this register was open. Reload it and save again."
        )

    entries = {entry.student.student_id: entry for entry in roster_for(session, students)}

    to_create: list[AttendanceRecord] = []
    to_update: list[AttendanceRecord] = []
    detail: list[dict[str, object]] = []
    changed_students = 0
    counts = dict.fromkeys(STATUS_ORDER, 0)

    for student_id, row in submitted.items():
        entry = entries[student_id]
        resolved = resolve_row(row, entry, session, policy, now)
        counts[resolved.status] += 1

        changes = _row_changes(resolved, entry)
        if changes:
            changed_students += 1
            detail.extend(changes)

        record = entry.record
        if record is None:
            to_create.append(
                AttendanceRecord(
                    session=session,
                    student=resolved.student,
                    status=resolved.status,
                    arrival_time=resolved.arrival,
                    departure_time=resolved.departure,
                    method=AttendanceRecord.Method.MANUAL,
                    marked_by=staff,
                )
            )
        elif changes:
            record.status = resolved.status
            record.arrival_time = resolved.arrival
            record.departure_time = resolved.departure
            record.marked_by = staff
            # `auto_now` fires on save() and on bulk_create(), but not on
            # bulk_update(), so the stamp is set by hand here.
            record.marked_at = now
            to_update.append(record)

    if to_create:
        AttendanceRecord.objects.bulk_create(to_create)
    if to_update:
        AttendanceRecord.objects.bulk_update(
            to_update, ["status", "arrival_time", "departure_time", "marked_by", "marked_at"]
        )

    audit = None
    if changed_students:
        audit = RegisterSaveAudit.objects.create(
            session=session,
            saved_by=staff,
            rows_changed=changed_students,
            change_detail=detail[:CHANGE_DETAIL_LIMIT],
        )

    return RegisterSaveResult(
        created=len(to_create),
        updated=len(to_update),
        rows_changed=changed_students,
        audit=audit,
        counts=counts,
    )


def bulk_rows(
    entries: list[RosterEntry],
    status: str,
    session: ClassSession,
    now: dt.datetime,
) -> list[RegisterRow]:
    """The rows "Mark all present" posts: one per student on the filtered roster.

    An arrival is stamped only for a status that implies someone turned up;
    Absent and Excused keep whatever is already stored, because inventing an
    arrival for a student who was not there would be a lie in the record.
    """
    attended = status in ATTENDED
    return [
        RegisterRow(
            student_id=entry.student.student_id,
            present=attended,
            arrival=(entry.arrival or stamp_arrival(session, now)) if attended else entry.arrival,
            departure=entry.departure,
            status=status,
        )
        for entry in entries
    ]


def save_confirmation(session: ClassSession, result: RegisterSaveResult) -> str:
    """The banner UI spec 8 names verbatim, or an honest "nothing changed"."""
    if not result.changed:
        return (
            f"No changes to save for {session.course.code}. "
            "The register already matched what you submitted."
        )
    return f"Attendance register saved for {session.course.code}."


def bulk_confirmation_question(status: str, count: int) -> str:
    """The confirm dialog's question: "Mark 86 students present?" (10.5)."""
    label = STATUS_CHIPS[status].label.lower()
    noun = "student" if count == 1 else "students"
    return f"Mark {count} {noun} {label}?"
