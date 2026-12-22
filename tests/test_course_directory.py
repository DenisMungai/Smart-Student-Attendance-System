"""Scoping, searching, filtering and counting (core.services.course_directory)."""

from __future__ import annotations

import datetime as dt

import pytest
from django.utils import timezone

from apps.academics.models import ClassSession, Department, Enrollment
from core.services import course_directory as directory
from core.services import session_planner


def rows_for(queryset, now=None):
    today = (now or timezone.localtime()).date()
    return directory.build_rows(
        directory.with_directory_data(queryset, today), now or timezone.localtime()
    )


# --- Scoping ----------------------------------------------------------------


@pytest.mark.django_db
def test_an_unscoped_role_sees_every_course(course_factory, admin_staff):
    course_factory()
    course_factory()
    assert directory.visible_courses(admin_staff, own_scoped=False).count() == 2


@pytest.mark.django_db
def test_a_lecturer_sees_only_their_own_courses(course_factory, lecturer, staff_factory):
    mine = course_factory(lecturer=lecturer)
    other = staff_factory(role="LECTURER", department=lecturer.department)
    course_factory(lecturer=other)

    assert list(directory.visible_courses(lecturer, own_scoped=True)) == [mine]


@pytest.mark.django_db
def test_a_deactivated_course_leaves_the_active_directory(course_factory, admin_staff):
    course_factory()
    retired = course_factory()
    retired.is_active = False
    retired.save(update_fields=["is_active"])

    visible = directory.visible_courses(admin_staff, own_scoped=False)
    assert directory.active_courses(visible).count() == 1
    # The record itself is still there; only the directory filters it out.
    assert visible.count() == 2


# --- Search and filters -----------------------------------------------------


@pytest.mark.django_db
def test_search_matches_code_and_title(course_factory, admin_staff):
    structures = course_factory(code="CSC 214", title="Data Structures")
    course_factory(code="LAW 201", title="Constitutional Law")

    base = directory.visible_courses(admin_staff, own_scoped=False)
    assert list(directory.apply_filters(base, search="CSC")) == [structures]
    assert list(directory.apply_filters(base, search="structures")) == [structures]
    assert directory.apply_filters(base, search="Nothing At All").count() == 0


@pytest.mark.django_db
def test_department_and_semester_filters_narrow_the_table(
    course_factory, admin_staff, staff_factory, teaching_period
):
    law_department = Department.objects.create(name="Law", code="LAW")
    law_lecturer = staff_factory(role="LECTURER", department=law_department)
    law = course_factory(lecturer=law_lecturer)
    course_factory()

    base = directory.visible_courses(admin_staff, own_scoped=False)
    assert list(directory.apply_filters(base, department=str(law_department.id))) == [law]
    assert directory.apply_filters(base, semester=str(teaching_period.id)).count() == 2


@pytest.mark.django_db
def test_filters_compose(course_factory, admin_staff, teaching_period):
    wanted = course_factory(code="CSC 214", title="Data Structures")
    course_factory(code="CSC 301", title="Compilers")

    base = directory.visible_courses(admin_staff, own_scoped=False)
    rows = directory.apply_filters(base, search="Structures", semester=str(teaching_period.id))
    assert list(rows) == [wanted]


@pytest.mark.django_db
def test_a_non_numeric_filter_narrows_nothing_rather_than_erroring(course_factory, admin_staff):
    course_factory()
    base = directory.visible_courses(admin_staff, own_scoped=False)
    assert directory.apply_filters(base, department="all", semester="any").count() == 1


# --- Rows -------------------------------------------------------------------


@pytest.mark.django_db
def test_the_enrolled_column_counts_real_enrolment_rows(course, student_factory, admin_staff):
    for _ in range(3):
        Enrollment.objects.create(course=course, student=student_factory())
    course.expected_enrollment = 92
    course.save(update_fields=["expected_enrollment"])

    row = rows_for(directory.visible_courses(admin_staff, own_scoped=False))[0]
    # Never the planning figure the create form collected.
    assert row.enrolled == 3


@pytest.mark.django_db
def test_a_course_with_no_enrolment_counts_zero(course, admin_staff):
    assert rows_for(directory.visible_courses(admin_staff, own_scoped=False))[0].enrolled == 0


@pytest.mark.django_db
def test_the_status_column_is_driven_by_the_clock(course, admin_staff):
    """Criterion 6: a stored flag never decides this."""
    today = timezone.localdate()
    ClassSession.objects.create(
        course=course,
        session_date=today,
        start_time=dt.time(0, 1),
        end_time=dt.time(23, 59),
        venue=course.venue,
    )
    row = rows_for(directory.visible_courses(admin_staff, own_scoped=False))[0]
    assert row.state == session_planner.LIVE_NOW


@pytest.mark.django_db
def test_a_course_whose_next_class_is_ahead_reads_upcoming(course, admin_staff):
    ClassSession.objects.create(
        course=course,
        session_date=timezone.localdate() + dt.timedelta(days=7),
        start_time=dt.time(10, 0),
        end_time=dt.time(12, 0),
        venue=course.venue,
    )
    assert rows_for(directory.visible_courses(admin_staff, own_scoped=False))[0].state == (
        session_planner.UPCOMING
    )


@pytest.mark.django_db
def test_a_course_whose_series_has_run_out_reads_completed(course, admin_staff):
    ClassSession.objects.create(
        course=course,
        session_date=timezone.localdate() - dt.timedelta(days=7),
        start_time=dt.time(10, 0),
        end_time=dt.time(12, 0),
        venue=course.venue,
    )
    assert rows_for(directory.visible_courses(admin_staff, own_scoped=False))[0].state == (
        session_planner.COMPLETED
    )


@pytest.mark.django_db
def test_the_header_sentence_names_the_period_and_the_count(teaching_period):
    sentence = directory.unit_count_sentence(teaching_period, 6)
    assert sentence == f"{teaching_period} · 6 active course units"
    assert directory.unit_count_sentence(teaching_period, 1).endswith("1 active course unit")


@pytest.mark.django_db
def test_the_directory_queryset_does_not_n_plus_one(
    course_factory, student_factory, django_assert_num_queries, admin_staff
):
    for _ in range(5):
        course = course_factory()
        session_planner.generate_sessions(course)
        Enrollment.objects.create(course=course, student=student_factory())

    today = timezone.localdate()
    queryset = directory.with_directory_data(
        directory.visible_courses(admin_staff, own_scoped=False), today
    )
    # One for the courses and their annotated counts, one per prefetch. The
    # number does not grow with the number of courses.
    with django_assert_num_queries(3):
        rows = directory.build_rows(queryset, timezone.localtime())
        [
            (
                row.course.lecturer_display,
                row.course.department.name,
                row.course.schedule_display,
                row.enrolled,
                row.state.label,
            )
            for row in rows
        ]
