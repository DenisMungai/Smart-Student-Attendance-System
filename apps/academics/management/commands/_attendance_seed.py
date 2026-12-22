"""The attendance history `seed_demo` writes behind every figure in the app.

Kept beside the command for the same reason as the student intake and the
timetable: the command stays readable as it grows.

Nothing here is a magic number masquerading as data. The spread is drawn from
one seeded `random.Random` per (course, student), so the same database comes
out on every machine and a failing test is reproducible. The late window is
read from `SystemPolicy`, never assumed (AGENTS.md section 10.4), and the
derived status goes through `core.services.register` rather than being decided
a second time here.

Two shapes the demo needs on a fresh database:

* **A handful of students below the at-risk threshold.** Build-order step 7
  warns about at-risk students; with a uniformly healthy intake it would have
  nothing to warn about and the screen could not be reviewed. A small share of
  the intake carries a weak pattern on every course they take, and the first
  name on each roster struggles, so the threshold is genuinely crossed by real
  rows rather than by a fabricated percentage.
* **A register save with an audit row behind it.** The audit screen would
  otherwise be empty on a fresh database, and "empty" is indistinguishable
  from "broken".
"""

from __future__ import annotations

import datetime as dt
import random
from dataclasses import dataclass

from apps.academics.models import ClassSession, Course
from apps.attendance.models import CHANGE_DETAIL_LIMIT, AttendanceRecord, RegisterSaveAudit
from apps.policy.models import SystemPolicy
from apps.students.models import Student
from core.services.register import derive_status

#: Seeded once, so the demo history is identical on every machine.
ATTENDANCE_SEED = 20266

Status = AttendanceRecord.Status


@dataclass(frozen=True)
class Profile:
    """How one student behaves on one course, as shares of their sessions."""

    name: str
    present: float
    late: float
    excused: float

    @property
    def absent(self) -> float:
        return max(0.0, 1.0 - self.present - self.late - self.excused)


#: Four believable patterns. `STRUGGLING` lands well below the default 75 %
#: at-risk threshold, which is the point of including it.
RELIABLE = Profile("reliable", present=0.92, late=0.04, excused=0.02)
STEADY = Profile("steady", present=0.80, late=0.10, excused=0.04)
PATCHY = Profile("patchy", present=0.62, late=0.14, excused=0.06)
#: Lands just under the default 75 % threshold but above the second stage, so
#: the warnings screen shows a first-warning case as well as a final one.
SLIPPING = Profile("slipping", present=0.58, late=0.10, excused=0.04)
STRUGGLING = Profile("struggling", present=0.38, late=0.10, excused=0.04)

PROFILES: tuple[Profile, ...] = (RELIABLE, RELIABLE, STEADY, STEADY, PATCHY)

#: Share of the intake that carries the same weak pattern on *every* course
#: they take. Without it a student who struggles on one course is rescued by
#: the others and nobody crosses the threshold, which would leave build-order
#: step 7's warnings screen with nothing real to say.
SLIPPING_SHARE = 0.12
STRUGGLING_SHARE = 0.08

#: Minutes before the bell a punctual student arrives, at the earliest.
EARLY_MINUTES = 6
#: Minutes past the policy's late window a late arrival actually lands.
LATE_SPREAD = 14


def cohort_profile(student_id: str) -> Profile | None:
    """The pattern a student carries on every course, when they carry one.

    Drawn from the student id alone, so it does not change course by course:
    a student who is in trouble is in trouble everywhere, which is what makes
    them cross the threshold once their courses are averaged together.
    """
    chooser = random.Random(f"{ATTENDANCE_SEED}-cohort-{student_id}")
    roll = chooser.random()
    if roll < STRUGGLING_SHARE:
        return STRUGGLING
    if roll < STRUGGLING_SHARE + SLIPPING_SHARE:
        return SLIPPING
    return None


def profile_for(course_code: str, student_id: str, index: int) -> Profile:
    """One student's pattern on one course, the same on every machine.

    The first name on each roster struggles whatever else is true, so every
    seeded course carries a student the warnings screen can speak about.
    """
    if index == 0:
        return STRUGGLING
    cohort = cohort_profile(student_id)
    if cohort is not None:
        return cohort
    chooser = random.Random(f"{ATTENDANCE_SEED}-profile-{course_code}-{student_id}")
    return chooser.choice(PROFILES)


def elapsed_sessions(course: Course, today: dt.date) -> list[ClassSession]:
    """The course's sessions that have already happened and were not cancelled."""
    return list(
        course.sessions.filter(session_date__lte=today)
        .exclude(status=ClassSession.Status.CANCELLED)
        .order_by("session_date")
    )


def _draw(profile: Profile, roll: float) -> str:
    """Turn one uniform draw into one of the four statuses."""
    if roll < profile.present:
        return Status.PRESENT
    if roll < profile.present + profile.late:
        return Status.LATE
    if roll < profile.present + profile.late + profile.excused:
        return Status.EXCUSED
    return Status.ABSENT


def _arrival_for(
    status: str,
    session: ClassSession,
    policy: SystemPolicy,
    chooser: random.Random,
) -> dt.time | None:
    """A believable arrival for a status, or None when nobody turned up.

    A Late arrival is placed past `policy.late_after_minutes` and then checked
    against `derive_status`, so the stored status and the stored time can
    never disagree about what the policy says.
    """
    if status in (Status.ABSENT, Status.EXCUSED):
        return None

    start = dt.datetime.combine(session.session_date, session.start_time)
    if status == Status.PRESENT:
        offset = chooser.randint(-EARLY_MINUTES, max(0, policy.late_after_minutes - 1))
    else:
        offset = policy.late_after_minutes + chooser.randint(1, LATE_SPREAD)
    return (start + dt.timedelta(minutes=offset)).time()


def _departure_for(status: str, session: ClassSession, chooser: random.Random) -> dt.time | None:
    """Most attendees stay to the end; a few leave a little early."""
    if status in (Status.ABSENT, Status.EXCUSED):
        return None
    end = dt.datetime.combine(session.session_date, session.end_time)
    early = chooser.choice([0, 0, 0, 5, 12])
    return (end - dt.timedelta(minutes=early)).time()


def records_for_session(
    session: ClassSession,
    students: list[Student],
    policy: SystemPolicy,
    marked_by: object,
) -> list[AttendanceRecord]:
    """One record per enrolled student for one elapsed session."""
    course_code = session.course.code
    records: list[AttendanceRecord] = []

    for index, student in enumerate(students):
        profile = profile_for(course_code, student.student_id, index)
        chooser = random.Random(
            f"{ATTENDANCE_SEED}-{course_code}-{session.session_date.isoformat()}-{student.student_id}"
        )
        status = _draw(profile, chooser.random())
        arrival = _arrival_for(status, session, policy, chooser)
        departure = _departure_for(status, session, chooser)

        # The stored status is whatever the policy says about the stored time,
        # so a changed late window cannot leave the seed self-contradictory.
        if arrival is not None:
            status = derive_status(arrival, session, policy)

        records.append(
            AttendanceRecord(
                session=session,
                student=student,
                status=status,
                arrival_time=arrival,
                departure_time=departure,
                method=AttendanceRecord.Method.MANUAL,
                marked_by=marked_by,
            )
        )
    return records


def audit_for(
    session: ClassSession,
    records: list[AttendanceRecord],
    saved_by: object,
) -> RegisterSaveAudit:
    """The audit row the save of this register would have written.

    Every row is new, so every row changed — which is exactly what the first
    save of a register does (AGENTS.md section 10.5).
    """
    detail = [
        {
            "student_id": record.student.student_id,
            "student": record.student.full_name,
            "field": "status",
            "from": None,
            "to": record.get_status_display(),
        }
        for record in records
    ]
    return RegisterSaveAudit(
        session=session,
        saved_by=saved_by,
        rows_changed=len(records),
        change_detail=detail[:CHANGE_DETAIL_LIMIT],
    )
