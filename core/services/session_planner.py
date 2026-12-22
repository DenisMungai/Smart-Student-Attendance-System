"""Laying down a course's weekly session series, and stating its chip.

Two rules live here, and nowhere else.

* **Generation is idempotent.** `ClassSession` is unique per
  (course, session_date), so the generator builds the whole series in memory
  and inserts it in one `bulk_create(ignore_conflicts=True)`. Running it twice
  changes nothing, which is exactly what "+ Create class" needs: it must
  *extend* a series, not duplicate it. A `get_or_create` per week would be a
  query per week per course.

* **Session state is read from the clock, not from a stored flag.** A stored
  `LIVE` that nothing ever clears would be a lie within the hour, and sweeping
  it would need a cron job this project does not have (AGENTS.md section 7).
  `CANCELLED` and a manually completed session still persist, because those
  are decisions a human made rather than facts the clock knows.

Services never touch request objects (AGENTS.md section 6): `now` is injected,
so the test does not sleep.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from django.utils import timezone

from apps.academics.models import ClassSession, Course

#: One class a week. No holiday calendar is modelled (design doc decision 10).
WEEK = dt.timedelta(days=7)


@dataclass(frozen=True)
class SessionState:
    """The chip a session shows: key for CSS, label for people."""

    key: str
    label: str


LIVE_NOW = SessionState("blue", "Live now")
UPCOMING = SessionState("neutral", "Upcoming")
COMPLETED = SessionState("good", "Completed")
CANCELLED = SessionState("warning", "Cancelled")
NO_SESSIONS = SessionState("neutral", "No sessions")


def first_session_date(course: Course) -> dt.date | None:
    """The earliest session already laid down for this course, if any."""
    row = course.sessions.order_by("session_date").values_list("session_date", flat=True).first()
    return row


def align_to_weekday(day: dt.date, weekday: int) -> dt.date:
    """The first date on or after `day` that falls on `weekday` (0 = Monday)."""
    return day + dt.timedelta(days=(weekday - day.weekday()) % 7)


def generate_sessions(course: Course, *, starting: dt.date | None = None) -> int:
    """Lay down one session a week to the semester end. Returns rows created.

    `starting` defaults to the course's first existing session, and failing
    that to the first occurrence of the course's weekday inside the semester.
    Whatever the caller passes is moved forward to the course's weekday, so a
    date typed into "+ Create class" cannot shift the recurrence.
    """
    semester = course.semester
    anchor = starting or first_session_date(course) or semester.start_date
    anchor = max(anchor, semester.start_date)
    day = align_to_weekday(anchor, course.weekday)

    existing = set(course.sessions.values_list("session_date", flat=True))
    pending: list[ClassSession] = []
    while day <= semester.end_date:
        if day not in existing:
            pending.append(
                ClassSession(
                    course=course,
                    session_date=day,
                    start_time=course.start_time,
                    end_time=course.end_time,
                    venue=course.venue,
                )
            )
        day += WEEK

    if not pending:
        return 0

    # ignore_conflicts covers the race between the read above and this insert;
    # the count returned is the number this call intended to add, since
    # bulk_create returns every object it was handed, conflict or not.
    ClassSession.objects.bulk_create(pending, ignore_conflicts=True)
    return len(pending)


def session_window(session: ClassSession) -> tuple[dt.datetime, dt.datetime]:
    """The session's start and end as aware datetimes in the current zone."""
    zone = timezone.get_current_timezone()
    start = dt.datetime.combine(session.session_date, session.start_time)
    end = dt.datetime.combine(session.session_date, session.end_time)
    return (
        timezone.make_aware(start, zone),
        timezone.make_aware(end, zone),
    )


def session_state(session: ClassSession | None, now: dt.datetime) -> SessionState:
    """The chip for one session: cancelled, live, completed or upcoming.

    A human decision outranks the clock -- a cancelled session never reads
    "Live now", and a session a lecturer marked completed stays completed.
    Everything else is derived from the window, so nothing has to be swept.
    """
    if session is None:
        return NO_SESSIONS
    if session.status == ClassSession.Status.CANCELLED:
        return CANCELLED
    if session.status == ClassSession.Status.COMPLETED:
        return COMPLETED

    start, end = session_window(session)
    if start <= now <= end:
        return LIVE_NOW
    if now > end:
        return COMPLETED
    return UPCOMING
