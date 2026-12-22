"""Searching, filtering, scoping and standing (core.services.student_directory)."""

from __future__ import annotations

import pytest

from apps.academics.models import Department, Programme
from apps.policy.models import SystemPolicy
from apps.students.models import Student
from core.services import student_directory as directory


@pytest.fixture
def policy(db):
    return SystemPolicy.load()


# --- Scoping ---------------------------------------------------------------


@pytest.mark.django_db
def test_an_unscoped_role_sees_every_student(student_factory):
    student_factory()
    student_factory()
    assert directory.visible_students(own_scoped=False).count() == 2


@pytest.mark.django_db
def test_a_scoped_role_sees_the_students_enrolled_on_their_courses(
    student_factory, course, lecturer
):
    """Step 5 made the lecturer scope real: it is no longer an empty queryset."""
    from apps.academics.models import Enrollment

    mine = student_factory()
    student_factory()
    Enrollment.objects.create(course=course, student=mine)

    assert list(directory.visible_students(lecturer, own_scoped=True)) == [mine]


@pytest.mark.django_db
def test_a_scoped_role_with_no_enrolled_students_sees_nothing(student_factory, lecturer):
    student_factory()
    assert directory.visible_students(lecturer, own_scoped=True).count() == 0


@pytest.mark.django_db
def test_a_student_on_two_of_a_lecturers_courses_is_one_row(
    student_factory, course_factory, lecturer
):
    from apps.academics.models import Enrollment

    student = student_factory()
    for _ in range(2):
        Enrollment.objects.create(course=course_factory(lecturer=lecturer), student=student)

    assert directory.visible_students(lecturer, own_scoped=True).count() == 1


@pytest.mark.django_db
def test_a_scope_with_no_user_still_defaults_to_empty(student_factory):
    """The insecure default would be to show everything."""
    student_factory()
    assert directory.visible_students(own_scoped=True).count() == 0


@pytest.mark.django_db
def test_archived_students_leave_the_active_directory(student_factory):
    student_factory()
    archived = student_factory()
    archived.status = Student.Status.ARCHIVED
    archived.save(update_fields=["status"])

    queryset = directory.active_students(directory.visible_students(own_scoped=False))
    assert queryset.count() == 1
    # The record itself is still there; only the directory filters it out.
    assert Student.objects.count() == 2


# --- Search and filters ----------------------------------------------------


@pytest.mark.django_db
def test_search_matches_name_id_registration_and_programme(student_factory):
    joyce = student_factory(
        full_name="Joyce Muthoni",
        student_id="STU-2023-0148",
        registration_number="REG/CSC/23/0148",
    )
    student_factory(full_name="Owen Maina", student_id="STU-2025-0452")

    base = directory.visible_students(own_scoped=False)
    assert list(directory.apply_filters(base, search="Joyce")) == [joyce]
    assert list(directory.apply_filters(base, search="2023-0148")) == [joyce]
    assert list(directory.apply_filters(base, search="CSC/23")) == [joyce]
    # Both students are on BSc Computer Science, so the programme term matches
    # them both: search looks at the programme name, not only at the person.
    assert directory.apply_filters(base, search="Computer Science").count() == 2


@pytest.mark.django_db
def test_search_is_case_insensitive(student_factory):
    student_factory(full_name="Anne Njeri")
    base = directory.visible_students(own_scoped=False)
    assert directory.apply_filters(base, search="anne").count() == 1


@pytest.mark.django_db
def test_search_matching_nothing_returns_nothing(student_factory):
    student_factory(full_name="Anne Njeri")
    base = directory.visible_students(own_scoped=False)
    assert directory.apply_filters(base, search="Nobody At All").count() == 0


@pytest.mark.django_db
def test_department_filter_narrows_the_table(student_factory, reference_data):
    law = Department.objects.create(name="Law", code="LAW")
    llb = Programme.objects.create(name="LLB Law", code="LLB", department=law)
    lawyer = student_factory(programme=llb, department=law)
    student_factory()

    base = directory.visible_students(own_scoped=False)
    assert list(directory.apply_filters(base, department=str(law.id))) == [lawyer]


@pytest.mark.django_db
def test_year_filter_narrows_the_table(student_factory):
    third_year = student_factory(year_of_study=3)
    student_factory(year_of_study=1)

    base = directory.visible_students(own_scoped=False)
    assert list(directory.apply_filters(base, year="3")) == [third_year]


@pytest.mark.django_db
def test_filters_combine(student_factory, reference_data):
    wanted = student_factory(full_name="Anne Njeri", year_of_study=4)
    student_factory(full_name="Anne Other", year_of_study=1)

    base = directory.visible_students(own_scoped=False)
    rows = directory.apply_filters(
        base, search="Anne", year="4", department=str(reference_data["department"].id)
    )
    assert list(rows) == [wanted]


@pytest.mark.django_db
def test_a_non_numeric_filter_narrows_nothing_rather_than_erroring(student_factory):
    student_factory()
    base = directory.visible_students(own_scoped=False)
    assert directory.apply_filters(base, department="all", year="any").count() == 1


# --- Standing --------------------------------------------------------------


def test_standing_reads_its_boundaries_from_policy(policy):
    """Never a bare 75: moving the threshold moves the chip (section 10.4)."""
    assert directory.standing_for(94, policy) is directory.GOOD_STANDING
    assert directory.standing_for(71, policy) is directory.MONITOR
    assert directory.standing_for(62, policy) is directory.WARNING_ISSUED


def test_standing_follows_a_changed_threshold(policy):
    assert directory.standing_for(80, policy) is directory.GOOD_STANDING

    policy.at_risk_threshold = 85
    assert directory.standing_for(80, policy) is directory.MONITOR


def test_standing_follows_a_changed_warning_ladder(policy):
    assert directory.standing_for(70, policy) is directory.MONITOR

    policy.warning_stages = [
        {"stage": "FIRST", "threshold": 75},
        {"stage": "SECOND", "threshold": 72},
        {"stage": "FINAL", "threshold": 50},
    ]
    assert directory.standing_for(70, policy) is directory.WARNING_ISSUED


def test_a_student_on_the_threshold_is_in_good_standing(policy):
    assert directory.standing_for(policy.at_risk_threshold, policy) is directory.GOOD_STANDING


def test_no_rate_yet_is_its_own_standing(policy):
    """Decision 2: no attendance data means "Not yet recorded", not 0%."""
    assert directory.standing_for(None, policy) is directory.NOT_RECORDED


# --- Rows and export -------------------------------------------------------


@pytest.mark.django_db
def test_rows_show_an_em_dash_until_attendance_exists(student_factory, policy):
    student_factory()
    rows = directory.build_rows(directory.visible_students(own_scoped=False), policy)
    assert [row.rate_display for row in rows] == ["—"]
    assert [row.standing.label for row in rows] == ["Not yet recorded"]


def test_rate_display_rounds_a_real_percentage():
    row = directory.DirectoryRow(student=None, percentage=93.6, standing=directory.GOOD_STANDING)
    assert row.rate_display == "94%"


@pytest.mark.django_db
def test_csv_export_starts_with_a_header_and_lists_every_filtered_student(student_factory, policy):
    student_factory(full_name="Joyce Muthoni", student_id="STU-2023-0148")
    rows = list(directory.csv_rows(directory.visible_students(own_scoped=False), policy))

    assert rows[0] == directory.CSV_HEADER
    assert len(rows) == 2
    assert rows[1][0] == "STU-2023-0148"
    assert rows[1][2] == "Joyce Muthoni"
    assert rows[1][8] == "—"


@pytest.mark.django_db
def test_csv_export_dates_are_iso_8601(student_factory, policy):
    """Exports use ISO dates; views use DD Month YYYY (section 10.7)."""
    student = student_factory()
    rows = list(directory.csv_rows([student], policy))
    assert rows[1][-1] == student.created_at.date().isoformat()


@pytest.mark.django_db
def test_the_directory_queryset_does_not_n_plus_one(
    student_factory, django_assert_num_queries, policy, current_period
):
    """The query count is the same for five students as for twenty.

    Since build-order step 6 each row carries counted attendance, so the
    count is no longer one; what matters is that it does not grow with the
    number of rows (AGENTS.md section 18).
    """

    def render(expected: int) -> None:
        queryset = directory.visible_students(own_scoped=False)
        with django_assert_num_queries(expected):
            rows = directory.build_rows(queryset, policy)
            [(row.student.programme.name, row.student.department.name) for row in rows]

    for _ in range(5):
        student_factory()
    # One for the students, one for the current semester, two for the batched
    # attendance counts.
    render(4)

    for _ in range(15):
        student_factory()
    render(4)
