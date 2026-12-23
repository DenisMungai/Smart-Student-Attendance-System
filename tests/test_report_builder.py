"""The report builder, tested without rendering a single file.

AGENTS.md section 13 asks for exactly this: "Report building lives in
`core/services/report_builder.py`, returns a data structure, and is unit
tested without rendering a file." Nothing in this module imports ReportLab or
openpyxl, and nothing here opens a response.

The figures are checked against `attendance_stats` rather than against
hand-written expectations wherever a rate is involved, because the point of
the rule is that a report cannot hold a second opinion about what a rate is.
"""

from __future__ import annotations

import datetime as dt

import pytest
from django.utils import timezone

from apps.academics.models import ClassSession
from apps.attendance.models import AttendanceRecord
from apps.policy.models import SystemPolicy
from core.services import attendance_stats, report_builder

Status = AttendanceRecord.Status

ACTOR = "Amina Mwangi (NU-STAFF-0001)"


def session_on(course, day: dt.date) -> ClassSession:
    return ClassSession.objects.create(
        course=course,
        session_date=day,
        start_time=dt.time(10, 0),
        end_time=dt.time(12, 0),
        venue=course.venue,
    )


def build(report_type, *, courses, students, student=None, policy=None, today=None):
    """Build one report with the defaults every test here shares.

    `today` is both the date the period resolves from and the date the report
    is generated on, so the counting window closes where the test says it
    does rather than wherever the clock happens to be.
    """
    today = today or AS_OF
    policy = policy or SystemPolicy.load()
    period = report_builder.resolve_period("MONTH", today)
    scope = report_builder.scope_for(
        period=period,
        department=None,
        course=None,
        student=student,
        own_scoped=False,
        actor=None,
    )
    return report_builder.build(
        report_type=report_type,
        period=period,
        courses=courses,
        students=students,
        student=student,
        scope_label=scope["label"],
        scope=scope,
        institution="Northbridge University",
        generated_by=ACTOR,
        generated_at=dt.datetime.combine(today, dt.time(9, 30)),
        policy=policy,
    )


#: A month that is entirely in the past, so no test here depends on which
#: day of which month the suite happens to run on. `resolve_period` is given
#: the same month explicitly, through `build(today=...)`.
REPORT_MONTH = dt.date(2026, 10, 1)
AS_OF = dt.date(2026, 10, 31)


@pytest.fixture
def month_sessions(course, roster, admin_staff):
    """Two sessions in October 2026, with a known mix of statuses.

    Four students, two sessions: eight attendable slots. The first student is
    present at both, the second late then absent, the third excused twice and
    the fourth absent twice.
    """
    first = session_on(course, REPORT_MONTH.replace(day=5))
    second = session_on(course, REPORT_MONTH.replace(day=12))
    plan = {
        0: (Status.PRESENT, Status.PRESENT),
        1: (Status.LATE, Status.ABSENT),
        2: (Status.EXCUSED, Status.EXCUSED),
        3: (Status.ABSENT, Status.ABSENT),
    }
    for index, student in enumerate(roster):
        for session, status in zip((first, second), plan[index], strict=True):
            AttendanceRecord.objects.create(
                session=session, student=student, status=status, marked_by=admin_staff
            )
    return [first, second]


# --- The period selector ----------------------------------------------------


def test_today_resolves_to_a_single_day_daily_report():
    period = report_builder.resolve_period("TODAY", dt.date(2026, 11, 3))

    assert period.report_type == report_builder.DAILY
    assert period.start == period.end == dt.date(2026, 11, 3)
    assert period.name == "Daily attendance \u00b7 03 November 2026"


def test_this_week_resolves_to_monday_through_sunday():
    period = report_builder.resolve_period("WEEK", dt.date(2026, 11, 5))

    assert period.report_type == report_builder.WEEKLY
    assert period.start == dt.date(2026, 11, 2)
    assert period.end == dt.date(2026, 11, 8)


def test_this_month_resolves_to_the_whole_calendar_month():
    period = report_builder.resolve_period("MONTH", dt.date(2026, 10, 14))

    assert period.report_type == report_builder.MONTHLY
    assert period.start == dt.date(2026, 10, 1)
    assert period.end == dt.date(2026, 10, 31)
    assert period.label == "01 October 2026 \u2013 31 October 2026"
    assert period.name == "Monthly attendance \u00b7 October 2026"


def test_an_unrecognised_period_falls_back_to_the_default():
    """The key arrives from a query string, so junk must not raise."""
    period = report_builder.resolve_period("whenever", dt.date(2026, 10, 14))

    assert period.key == report_builder.DEFAULT_PERIOD


def test_every_period_option_resolves_to_a_distinct_report_type():
    today = dt.date(2026, 10, 14)
    types = {
        report_builder.resolve_period(key, today).report_type
        for key, _ in report_builder.PERIOD_CHOICES
    }

    assert types == {report_builder.DAILY, report_builder.WEEKLY, report_builder.MONTHLY}


# --- The figures ------------------------------------------------------------


@pytest.mark.django_db
def test_the_period_report_rate_is_the_stats_modules_rate(
    course, roster, month_sessions, policy_row
):
    """Six attendable slots after two excusals; three of them attended.

    Two present, one late and two excused out of eight slots. The late
    arrival counts as attendance and the two excusals leave the denominator,
    so the rate is 3/6 -- which is what `attendance_percentage` says, and the
    only reason this test asserts against the function rather than a number.
    """
    data = build(
        report_builder.MONTHLY,
        courses=[course],
        students=roster,
    )
    expected = attendance_stats.attendance_percentage(present=2, late=1, excused=2, total=8)

    assert data.rows, "the department that taught this month must have a row"
    assert data.rows[0][3].text == f"{expected:.0f}%"


@pytest.mark.django_db
def test_an_excused_absence_leaves_the_denominator(course, roster, month_sessions, policy_row):
    """The edge case the rate formula exists for, checked end to end.

    Two of the eight slots are excused, so the denominator is six, not eight.
    Counting an excusal as an absence would read 3/8, which rounds to 38%;
    leaving it out of the denominator reads 3/6, which is 50%.
    """
    data = build(report_builder.MONTHLY, courses=[course], students=roster)

    assert data.rows[0][3].text == "50%"


@pytest.mark.django_db
def test_absenteeism_is_the_complement_of_the_rate(course, roster, month_sessions, policy_row):
    data = build(report_builder.MONTHLY, courses=[course], students=roster)
    rate = float(data.rows[0][3].text.rstrip("%"))
    absenteeism = float(data.rows[0][4].text.rstrip("%"))

    assert round(rate + absenteeism) == 100


@pytest.mark.django_db
def test_an_empty_period_builds_a_report_with_no_rows(course, roster, policy_row):
    """A month in which nothing was taught is a valid report, not a crash."""
    data = build(
        report_builder.MONTHLY,
        courses=[course],
        students=roster,
        today=AS_OF + dt.timedelta(days=400),
    )

    assert data.rows == ()
    assert data.is_empty is True
    assert len(data.summary) == 3
    assert data.summary[0].value == "\u2014"
    assert data.summary[1].value == "0"


@pytest.mark.django_db
def test_a_department_that_taught_nothing_is_omitted_rather_than_scored_at_zero(
    course, course_factory, roster, month_sessions, policy_row
):
    """A course with no session in the window must not drag the table down."""
    quiet = course_factory(code="LAW 201", title="Public Law")
    data = build(report_builder.MONTHLY, courses=[course, quiet], students=roster)

    assert [row[0].text for row in data.rows] == [course.department.name]


@pytest.mark.django_db
def test_a_session_still_to_come_is_not_counted_as_an_absence(
    course, roster, month_sessions, policy_row
):
    """A report run mid-period counts what has happened, not what is booked.

    The period it covers is unchanged -- it still says 01-31 October -- but
    a session scheduled for the 26th is nobody's absence on the 20th.
    """
    session_on(course, REPORT_MONTH.replace(day=26))

    mid = build(
        report_builder.MONTHLY,
        courses=[course],
        students=roster,
        today=REPORT_MONTH.replace(day=20),
    )
    complete = build(report_builder.MONTHLY, courses=[course], students=roster, today=AS_OF)

    assert mid.summary[1].value == "2"
    assert complete.summary[1].value == "3"
    assert mid.period_label == complete.period_label


# --- Policy, not constants --------------------------------------------------


@pytest.mark.django_db
def test_the_students_below_cell_reads_its_threshold_from_policy(
    course, roster, month_sessions, policy_row
):
    """No literal 75 anywhere: moving the policy moves the cell."""
    default = build(report_builder.MONTHLY, courses=[course], students=roster)
    assert default.summary[2].label == "Students below 75%"

    policy_row.at_risk_threshold = 40
    policy_row.save(update_fields=["at_risk_threshold"])
    relaxed = build(
        report_builder.MONTHLY,
        courses=[course],
        students=roster,
        policy=SystemPolicy.objects.get(pk=policy_row.pk),
    )

    assert relaxed.summary[2].label == "Students below 40%"
    assert int(relaxed.summary[2].value) < int(default.summary[2].value)


# --- The other two report types --------------------------------------------


@pytest.mark.django_db
def test_the_course_report_names_the_course_and_its_lecturer(
    course, roster, month_sessions, policy_row
):
    data = build(report_builder.COURSE, courses=[course], students=roster)

    assert data.report_type == report_builder.COURSE
    assert data.name == "CSC 214 course summary"
    assert data.rows[0][0].text.startswith("CSC 214")
    assert data.rows[0][1].text == course.lecturer.display_name
    assert [column.label for column in data.columns][:2] == ["Course", "Lecturer"]


@pytest.mark.django_db
def test_the_student_report_lists_one_row_per_session_held(
    course, roster, month_sessions, policy_row
):
    data = build(
        report_builder.STUDENT,
        courses=[course],
        students=roster,
        student=roster[1],
    )

    assert data.report_type == report_builder.STUDENT
    assert len(data.rows) == len(month_sessions)
    assert [row[3].text for row in data.rows] == ["Late", "Absent"]
    assert data.summary[0].label == "Attendance rate"


@pytest.mark.django_db
def test_a_student_report_without_a_student_is_refused(course, roster, policy_row):
    with pytest.raises(ValueError):
        build(report_builder.STUDENT, courses=[course], students=roster)


# --- Scope ------------------------------------------------------------------


@pytest.mark.django_db
def test_the_most_specific_filter_names_the_scope(course, student, lecturer):
    period = report_builder.resolve_period("MONTH", timezone.localdate())
    common = {"period": period, "own_scoped": False, "actor": lecturer}

    assert (
        report_builder.scope_label(
            department=None,
            course=None,
            student=None,
            **{key: value for key, value in common.items() if key != "period"},
        )
        == report_builder.WHOLE_INSTITUTION
    )
    assert (
        report_builder.scope_label(
            department=course.department,
            course=None,
            student=None,
            own_scoped=False,
            actor=lecturer,
        )
        == course.department.name
    )
    assert report_builder.scope_label(
        department=course.department, course=course, student=None, own_scoped=False, actor=lecturer
    ).startswith("CSC 214")
    assert student.full_name in report_builder.scope_label(
        department=None, course=None, student=student, own_scoped=False, actor=lecturer
    )


@pytest.mark.django_db
def test_an_own_scoped_report_says_whose_courses_it_covers(lecturer):
    label = report_builder.scope_label(
        department=None, course=None, student=None, own_scoped=True, actor=lecturer
    )

    assert label == f"Courses taught by {lecturer.display_name}"


@pytest.mark.django_db
def test_narrowing_by_course_keeps_only_that_course(course, course_factory, roster):
    from apps.academics.models import Course
    from apps.students.models import Student

    course_factory(code="EDU 306", title="Curriculum Studies")
    courses, students = report_builder.narrow(
        Course.objects.all(), Student.objects.all(), department=None, course=course
    )

    assert list(courses) == [course]
    assert set(students) == set(roster)


# --- The snapshot -----------------------------------------------------------


@pytest.mark.django_db
def test_the_payload_round_trips_without_losing_anything(
    course, roster, month_sessions, policy_row
):
    """What is stored is what the preview and every later export read back."""
    data = build(report_builder.MONTHLY, courses=[course], students=roster)

    restored = report_builder.ReportData.from_payload(data.as_payload())

    assert restored.as_payload() == data.as_payload()
    assert restored.rows == data.rows
    assert restored.period_start == data.period_start
    assert restored.generated_at == data.generated_at


@pytest.mark.django_db
def test_the_supporting_line_reads_as_the_screenshot_does(
    course, roster, month_sessions, policy_row
):
    data = build(report_builder.MONTHLY, courses=[course], students=roster)

    assert data.supporting.startswith("University-wide \u00b7 generated ")
    assert data.supporting.endswith("4 students")
