"""The step-7 figures: stages, cohort metrics, risk, the donut and the trend.

Everything asserted here is pure or queryset-level, so none of it needs HTTP.
The rate formula itself is tested in `test_attendance_stats.py`; these tests
check what step 7 builds on top of it, including the excused-absence edge
case the design doc's acceptance list names explicitly.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

import pytest
from django.utils import timezone

from apps.academics.models import ClassSession, Enrollment
from apps.attendance.models import AttendanceRecord, AttendanceWarning
from apps.policy.models import SystemPolicy
from core.services import attendance_stats

Status = AttendanceRecord.Status
Stage = AttendanceWarning.Stage


@dataclass(frozen=True)
class Counts:
    """A stand-in for one student's counted semester."""

    present: int = 0
    late: int = 0
    excused: int = 0
    total: int = 0


@pytest.fixture
def policy(db) -> SystemPolicy:
    return SystemPolicy.load()


# --- Stage derivation -------------------------------------------------------


@pytest.mark.parametrize(
    ("percentage", "expected"),
    [
        (100.0, None),
        (80.0, None),
        (75.0, None),  # at the threshold, not below it
        (74.9, Stage.FIRST),
        (71.0, Stage.FIRST),
        (65.0, Stage.FIRST),
        (64.9, Stage.SECOND),
        (62.0, Stage.SECOND),
        (50.0, Stage.SECOND),
        (49.9, Stage.FINAL),
        (0.0, Stage.FINAL),
    ],
)
@pytest.mark.django_db
def test_stage_for_picks_the_lowest_stage_the_rate_falls_below(policy, percentage, expected):
    assert attendance_stats.stage_for(percentage, policy) == expected


@pytest.mark.django_db
def test_a_student_with_no_rate_has_no_stage(policy):
    """Every session excused: there is no opinion to have, not a 0% student."""
    assert attendance_stats.stage_for(None, policy) is None


@pytest.mark.django_db
def test_stage_derivation_follows_the_policy_rather_than_a_constant(policy):
    policy.warning_stages = [
        {"stage": "FIRST", "threshold": 90},
        {"stage": "SECOND", "threshold": 80},
        {"stage": "FINAL", "threshold": 70},
    ]
    policy.save()

    assert attendance_stats.stage_for(85.0, policy) == Stage.FIRST
    assert attendance_stats.stage_for(95.0, policy) is None
    assert attendance_stats.stage_threshold(Stage.FINAL, policy) == 70


# --- Cohort metrics ---------------------------------------------------------


def test_cohort_metrics_sum_the_counts_and_derive_the_rate():
    cohort = attendance_stats.cohort_metrics(
        [
            Counts(present=8, late=1, excused=1, total=10),
            Counts(present=6, late=0, excused=0, total=10),
        ]
    )

    assert cohort.students == 2
    # (8 + 1 + 6 + 0) / ((10 + 10) - 1)
    assert cohort.percentage == pytest.approx(15 / 19 * 100)


def test_absenteeism_is_the_complement_of_the_rate():
    cohort = attendance_stats.cohort_metrics([Counts(present=7, late=1, excused=0, total=10)])

    assert cohort.percentage == pytest.approx(80.0)
    assert cohort.absenteeism == pytest.approx(20.0)


def test_excused_share_is_measured_against_every_session_held():
    cohort = attendance_stats.cohort_metrics([Counts(present=8, late=0, excused=2, total=20)])

    assert cohort.excused_share == pytest.approx(10.0)


def test_a_cohort_with_nothing_recorded_has_no_opinion():
    cohort = attendance_stats.cohort_metrics([Counts(), Counts()])

    assert cohort.percentage is None
    assert cohort.absenteeism is None
    assert cohort.excused_share is None


# --- At risk ----------------------------------------------------------------


@pytest.mark.django_db
def test_at_risk_counts_only_students_below_the_threshold(policy):
    assert attendance_stats.at_risk_count([90.0, 74.9, 75.0, 40.0], policy) == 2


@pytest.mark.django_db
def test_a_wholly_excused_student_is_not_at_risk(policy):
    """The excused edge case (design doc acceptance, section 13).

    Every session excused leaves the denominator at zero, so the student has
    no rate. They must not be counted as a 0% at-risk student.
    """
    counts = Counts(present=0, late=0, excused=6, total=6)
    values = attendance_stats.percentages([counts])

    assert values == [None]
    assert attendance_stats.at_risk_count(values, policy) == 0
    assert attendance_stats.stage_for(values[0], policy) is None


@pytest.mark.django_db
def test_moving_the_threshold_moves_the_at_risk_count(policy):
    values = [90.0, 80.0, 70.0]
    assert attendance_stats.at_risk_count(values, policy) == 1

    policy.at_risk_threshold = 85
    policy.save()
    assert attendance_stats.at_risk_count(values, policy) == 2


# --- The participation donut ------------------------------------------------


@pytest.mark.django_db
def test_the_split_divides_rated_students_at_the_threshold(policy):
    split = attendance_stats.participation_split([90.0, 80.0, 60.0, 40.0, None], policy)

    assert (split.good, split.needs_support) == (2, 2)
    assert split.good_percentage == pytest.approx(50.0)
    assert split.needs_percentage == pytest.approx(50.0)
    assert split.centre_label == "50%"


@pytest.mark.django_db
def test_the_donut_caption_reads_the_threshold_out_of_policy(policy):
    policy.at_risk_threshold = 85
    policy.save()
    split = attendance_stats.participation_split([90.0, 60.0], policy)

    assert "85% threshold" in split.caption
    assert "1 student above" in split.caption


@pytest.mark.django_db
def test_the_arc_is_sized_from_the_good_standing_share(policy):
    split = attendance_stats.participation_split([90.0, 90.0, 40.0, 40.0], policy)
    arc, gap = (float(part) for part in split.dash.split())

    assert arc == pytest.approx(attendance_stats.DONUT_CIRCUMFERENCE / 2, abs=0.05)
    assert arc + gap == pytest.approx(attendance_stats.DONUT_CIRCUMFERENCE, abs=0.05)


@pytest.mark.django_db
def test_an_unrated_cohort_draws_no_arc(policy):
    split = attendance_stats.participation_split([None, None], policy)

    assert split.centre_label == "—"
    assert split.dash.startswith("0.00")


# --- Trend buckets ----------------------------------------------------------


@pytest.mark.parametrize(
    ("moment", "expected"),
    [
        (dt.time(8, 0), 8),
        (dt.time(9, 59), 8),
        (dt.time(10, 0), 10),
        (dt.time(13, 30), 12),
        (dt.time(18, 45), 18),
        (dt.time(23, 0), 18),
        (dt.time(6, 0), 8),
    ],
)
def test_a_time_falls_in_its_two_hour_teaching_period(moment, expected):
    assert attendance_stats.period_for(moment) == expected


@pytest.mark.django_db
def test_trend_bars_are_one_per_period_that_has_a_session(course, roster, admin_staff):
    today = timezone.localdate()
    morning = ClassSession.objects.create(
        course=course,
        session_date=today,
        start_time=dt.time(8, 0),
        end_time=dt.time(10, 0),
        venue=course.venue,
    )
    for index, student in enumerate(roster):
        AttendanceRecord.objects.create(
            session=morning,
            student=student,
            status=Status.PRESENT if index < 3 else Status.ABSENT,
            marked_by=admin_staff,
        )

    now = timezone.localtime().replace(hour=9, minute=0)
    bars = attendance_stats.trend_bars([morning], now)

    assert [bar.label for bar in bars] == ["08:00"]
    assert bars[0].percentage == pytest.approx(75.0)
    assert bars[0].value_label == "75%"
    assert bars[0].is_current is True
    assert bars[0].tone == "current"


@pytest.mark.django_db
def test_a_period_with_no_session_is_omitted_rather_than_drawn_at_zero(course, roster, admin_staff):
    today = timezone.localdate()
    session = ClassSession.objects.create(
        course=course,
        session_date=today,
        start_time=dt.time(14, 0),
        end_time=dt.time(16, 0),
        venue=course.venue,
    )
    now = timezone.localtime().replace(hour=9, minute=0)

    bars = attendance_stats.trend_bars([session], now)

    assert [bar.label for bar in bars] == ["14:00"]
    assert bars[0].is_current is False
    assert bars[0].tone == "completed"


@pytest.mark.django_db
def test_a_cancelled_session_is_not_a_bar(course, admin_staff):
    session = ClassSession.objects.create(
        course=course,
        session_date=timezone.localdate(),
        start_time=dt.time(10, 0),
        end_time=dt.time(12, 0),
        venue=course.venue,
        status=ClassSession.Status.CANCELLED,
    )

    assert attendance_stats.trend_bars([session], timezone.localtime()) == []


# --- Per-course comparison --------------------------------------------------


@pytest.mark.django_db
def test_course_rates_measure_every_enrolled_student_against_every_session(
    course, roster, admin_staff, policy
):
    today = timezone.localdate()
    session = ClassSession.objects.create(
        course=course,
        session_date=today - dt.timedelta(days=7),
        start_time=dt.time(10, 0),
        end_time=dt.time(12, 0),
        venue=course.venue,
    )
    for index, student in enumerate(roster):
        AttendanceRecord.objects.create(
            session=session,
            student=student,
            status=Status.LATE if index == 0 else Status.ABSENT,
            marked_by=admin_staff,
        )

    rates = attendance_stats.course_rates([course], today)

    assert len(rates) == 1
    # A late arrival still attended: one of four students, no excuses.
    assert rates[0].percentage == pytest.approx(25.0)
    assert rates[0].value_label == "25%"
    assert rates[0].tone(policy) == "warning"


@pytest.mark.django_db
def test_a_course_with_no_elapsed_session_has_no_rate(course, roster, policy):
    rates = attendance_stats.course_rates([course], timezone.localdate())

    assert rates[0].percentage is None
    assert rates[0].value_label == "—"


@pytest.mark.django_db
def test_course_rates_cost_a_fixed_number_of_queries(
    django_assert_num_queries, course_factory, student_factory, admin_staff
):
    courses = [course_factory() for _ in range(4)]
    student = student_factory()
    for item in courses:
        Enrollment.objects.create(course=item, student=student)

    with django_assert_num_queries(2):
        attendance_stats.course_rates(courses, timezone.localdate())
