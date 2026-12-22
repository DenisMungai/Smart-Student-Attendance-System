"""Counting a semester (core.services.attendance_history).

The denominator is the question this module answers, and it is the one most
easily got wrong: it comes from `ClassSession`, never from the number of
records, so a student is scored on the classes that ran rather than on the
registers somebody happened to save.
"""

from __future__ import annotations

import datetime as dt

import pytest
from django.utils import timezone

from apps.academics.models import ClassSession, Enrollment
from apps.attendance.models import AttendanceRecord
from core.services import attendance_history
from core.services import student_directory as directory

Status = AttendanceRecord.Status


def session_on(course, days_ago: int) -> ClassSession:
    return ClassSession.objects.create(
        course=course,
        session_date=timezone.localdate() - dt.timedelta(days=days_ago),
        start_time=dt.time(10, 0),
        end_time=dt.time(12, 0),
        venue=course.venue,
    )


def mark(session, student, staff, status) -> AttendanceRecord:
    return AttendanceRecord.objects.create(
        session=session, student=student, status=status, marked_by=staff
    )


# --- The denominator --------------------------------------------------------


@pytest.mark.django_db
def test_the_total_counts_elapsed_sessions_not_records(
    course, roster, admin_staff, teaching_period
):
    """Three classes have run; only one register was saved."""
    for days in (21, 14, 7):
        session_on(course, days)
    mark(ClassSession.objects.first(), roster[0], admin_staff, Status.PRESENT)

    counts = attendance_history.summary_for(roster[0], teaching_period)

    assert counts.total == 3
    assert counts.present == 1


@pytest.mark.django_db
def test_a_future_session_is_not_an_absence(course, roster, admin_staff, teaching_period):
    session_on(course, 7)
    session_on(course, -7)

    assert attendance_history.summary_for(roster[0], teaching_period).total == 1


@pytest.mark.django_db
def test_a_cancelled_session_leaves_the_denominator(course, roster, admin_staff, teaching_period):
    session_on(course, 7)
    cancelled = session_on(course, 14)
    cancelled.status = ClassSession.Status.CANCELLED
    cancelled.save(update_fields=["status"])

    assert attendance_history.summary_for(roster[0], teaching_period).total == 1


@pytest.mark.django_db
def test_a_student_on_two_courses_counts_both(
    course, course_factory, student_factory, teaching_period
):
    second = course_factory(code="CSC 301")
    student = student_factory()
    Enrollment.objects.create(course=course, student=student)
    Enrollment.objects.create(course=second, student=student)
    session_on(course, 7)
    session_on(second, 7)

    assert attendance_history.summary_for(student, teaching_period).total == 2


@pytest.mark.django_db
def test_with_no_current_semester_every_count_is_zero(course, roster, admin_staff):
    session_on(course, 7)

    assert attendance_history.summary_for(roster[0], None).total == 0


# --- The rate ---------------------------------------------------------------


@pytest.mark.django_db
def test_the_rate_excludes_excused_sessions_from_the_denominator(
    course, roster, admin_staff, teaching_period
):
    """rate = (present + late) / (total − excused), and nowhere else."""
    sessions = [session_on(course, days) for days in (28, 21, 14, 7)]
    mark(sessions[0], roster[0], admin_staff, Status.PRESENT)
    mark(sessions[1], roster[0], admin_staff, Status.LATE)
    mark(sessions[2], roster[0], admin_staff, Status.EXCUSED)
    mark(sessions[3], roster[0], admin_staff, Status.ABSENT)

    counts = attendance_history.summary_for(roster[0], teaching_period)

    assert counts.as_dict() == {"present": 1, "late": 1, "excused": 1, "total": 4}
    # Two of three attendable sessions attended.
    assert counts.percentage == pytest.approx(200 / 3)


@pytest.mark.django_db
def test_absent_is_whatever_is_left_over(course, roster, admin_staff, teaching_period):
    sessions = [session_on(course, days) for days in (14, 7)]
    mark(sessions[0], roster[0], admin_staff, Status.PRESENT)

    counts = attendance_history.summary_for(roster[0], teaching_period)

    assert counts.absent == 1


@pytest.mark.django_db
def test_a_student_with_no_elapsed_sessions_has_no_rate(roster, teaching_period):
    """None means "no opinion yet", never zero."""
    assert attendance_history.summary_for(roster[0], teaching_period).percentage is None


# --- Batching ---------------------------------------------------------------


@pytest.mark.django_db
def test_counting_many_students_costs_two_queries(
    course, roster, admin_staff, teaching_period, django_assert_num_queries
):
    session_on(course, 7)

    with django_assert_num_queries(2):
        summaries = attendance_history.summaries_for(roster, teaching_period)

    assert len(summaries) == 4
    assert all(counts.total == 1 for counts in summaries.values())


# --- What the directory and the profile read --------------------------------


@pytest.mark.django_db
def test_the_directory_reads_the_same_counts(course, roster, admin_staff, teaching_period):
    """Acceptance criterion 15: one rate implementation, one source of counts."""
    sessions = [session_on(course, days) for days in (14, 7)]
    mark(sessions[0], roster[0], admin_staff, Status.PRESENT)
    mark(sessions[1], roster[0], admin_staff, Status.PRESENT)

    assert directory.attendance_summary(roster[0]) == {
        "present": 2,
        "late": 0,
        "excused": 0,
        "total": 2,
    }
    assert directory.percentage_for(roster[0]) == 100.0


@pytest.mark.django_db
def test_a_poor_rate_moves_the_standing_chip(
    course, roster, admin_staff, teaching_period, policy_row
):
    sessions = [session_on(course, days) for days in (28, 21, 14, 7)]
    mark(sessions[0], roster[0], admin_staff, Status.PRESENT)

    rows = directory.build_rows([roster[0]], policy_row)

    assert rows[0].rate_display == "25%"
    assert rows[0].standing == directory.WARNING_ISSUED


# --- The profile's record list ----------------------------------------------


@pytest.mark.django_db
def test_the_record_list_is_newest_first(course, roster, admin_staff, teaching_period):
    older = session_on(course, 14)
    newer = session_on(course, 7)
    mark(older, roster[0], admin_staff, Status.PRESENT)
    mark(newer, roster[0], admin_staff, Status.LATE)

    records = list(attendance_history.records_for(roster[0], teaching_period))

    assert [record.session for record in records] == [newer, older]


@pytest.mark.django_db
def test_the_record_list_does_not_n_plus_one(
    course, roster, admin_staff, teaching_period, django_assert_num_queries
):
    for days in (28, 21, 14, 7):
        mark(session_on(course, days), roster[0], admin_staff, Status.PRESENT)

    with django_assert_num_queries(1):
        rows = list(attendance_history.records_for(roster[0], teaching_period))
        [(row.session.course.code, row.session.session_date) for row in rows]


@pytest.mark.django_db
def test_a_session_tally_counts_each_status_once(course, roster, admin_staff):
    session = session_on(course, 7)
    mark(session, roster[0], admin_staff, Status.PRESENT)
    mark(session, roster[1], admin_staff, Status.PRESENT)
    mark(session, roster[2], admin_staff, Status.LATE)

    assert attendance_history.session_tally(session) == {
        Status.PRESENT: 2,
        Status.LATE: 1,
        Status.ABSENT: 0,
        Status.EXCUSED: 0,
    }
