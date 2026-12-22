"""Session generation and the chip the clock decides.

`now` is injected into `session_state`, so none of these tests sleeps.
"""

from __future__ import annotations

import datetime as dt

import pytest
from django.utils import timezone

from apps.academics.models import ClassSession
from core.services import session_planner as planner


def at(day: dt.date, hour: int, minute: int = 0) -> dt.datetime:
    """An aware datetime in the project's zone, for `session_state`."""
    return timezone.make_aware(
        dt.datetime.combine(day, dt.time(hour, minute)), timezone.get_current_timezone()
    )


# --- Generation -------------------------------------------------------------


@pytest.mark.django_db
def test_one_session_is_laid_down_a_week_to_the_semester_end(course):
    created = planner.generate_sessions(course)

    sessions = list(course.sessions.all())
    assert created == len(sessions)
    assert all(session.session_date.weekday() == course.weekday for session in sessions)
    assert all(session.session_date <= course.semester.end_date for session in sessions)

    gaps = {
        later.session_date - earlier.session_date
        for earlier, later in zip(sessions, sessions[1:], strict=False)
    }
    assert gaps == {dt.timedelta(days=7)}


@pytest.mark.django_db
def test_generated_sessions_inherit_the_courses_time_and_venue(course):
    planner.generate_sessions(course)
    session = course.sessions.first()
    assert session.start_time == course.start_time
    assert session.end_time == course.end_time
    assert session.venue == course.venue


@pytest.mark.django_db
def test_running_it_twice_creates_nothing_the_second_time(course):
    first = planner.generate_sessions(course)
    before = list(course.sessions.values_list("session_date", flat=True))

    assert planner.generate_sessions(course) == 0
    assert list(course.sessions.values_list("session_date", flat=True)) == before
    assert course.sessions.count() == first


@pytest.mark.django_db
def test_a_later_start_date_extends_rather_than_duplicates(course):
    planner.generate_sessions(course)
    midpoint = list(course.sessions.values_list("session_date", flat=True))[2]

    assert planner.generate_sessions(course, starting=midpoint) == 0


@pytest.mark.django_db
def test_a_date_off_the_courses_weekday_is_moved_forward_to_it(course):
    """A typed date cannot shift a course's recurrence."""
    start = planner.align_to_weekday(course.semester.start_date, course.weekday)
    planner.generate_sessions(course, starting=start + dt.timedelta(days=3))

    assert all(s.session_date.weekday() == course.weekday for s in course.sessions.all())


@pytest.mark.django_db
def test_generation_never_starts_before_the_semester(course):
    planner.generate_sessions(course, starting=course.semester.start_date - dt.timedelta(days=60))
    earliest = course.sessions.order_by("session_date").first()
    assert earliest.session_date >= course.semester.start_date


@pytest.mark.django_db
def test_generation_costs_a_bounded_number_of_queries(course, django_assert_num_queries):
    # One lookup for the anchor date, one read of the dates already laid
    # down, one bulk insert. Never one query per week.
    with django_assert_num_queries(3):
        planner.generate_sessions(course)


# --- State ------------------------------------------------------------------


@pytest.fixture
def one_session(course):
    return ClassSession.objects.create(
        course=course,
        session_date=dt.date(2026, 10, 12),
        start_time=dt.time(10, 0),
        end_time=dt.time(12, 0),
        venue=course.venue,
    )


@pytest.mark.django_db
def test_a_session_in_its_window_is_live_now(one_session):
    state = planner.session_state(one_session, at(one_session.session_date, 11))
    assert state == planner.LIVE_NOW
    assert state.key == "blue"


@pytest.mark.django_db
def test_a_session_that_has_ended_is_completed(one_session):
    assert planner.session_state(one_session, at(one_session.session_date, 13)) == planner.COMPLETED


@pytest.mark.django_db
def test_a_session_still_to_come_is_upcoming(one_session):
    assert planner.session_state(one_session, at(one_session.session_date, 9)) == planner.UPCOMING


@pytest.mark.django_db
def test_the_window_is_inclusive_at_both_ends(one_session):
    assert planner.session_state(one_session, at(one_session.session_date, 10)) == planner.LIVE_NOW
    assert planner.session_state(one_session, at(one_session.session_date, 12)) == planner.LIVE_NOW


@pytest.mark.django_db
def test_a_cancelled_session_is_never_live(one_session):
    one_session.status = ClassSession.Status.CANCELLED
    assert planner.session_state(one_session, at(one_session.session_date, 11)) == planner.CANCELLED


@pytest.mark.django_db
def test_a_manually_completed_session_stays_completed(one_session):
    """The clock decides `LIVE`; a human decision outranks it."""
    one_session.status = ClassSession.Status.COMPLETED
    assert planner.session_state(one_session, at(one_session.session_date, 11)) == planner.COMPLETED


@pytest.mark.django_db
def test_no_session_has_its_own_state(course):
    assert planner.session_state(None, timezone.localtime()) == planner.NO_SESSIONS


def test_align_to_weekday_leaves_a_matching_day_alone():
    monday = dt.date(2026, 10, 12)
    assert monday.weekday() == 0
    assert planner.align_to_weekday(monday, 0) == monday
    assert planner.align_to_weekday(monday, 3) == dt.date(2026, 10, 15)
