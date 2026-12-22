"""Searching, filtering and counting (core.services.lecturer_directory)."""

from __future__ import annotations

import pytest
from django.utils import timezone

from apps.academics.models import Department, Enrollment
from core.services import lecturer_directory as directory


def rows_for(queryset=None):
    queryset = directory.visible_lecturers() if queryset is None else queryset
    return directory.build_rows(directory.with_course_counts(queryset))


# --- Which accounts are lecturers -------------------------------------------


@pytest.mark.django_db
def test_only_the_lecturer_role_appears(staff_factory, lecturer):
    staff_factory(role="ADMIN")
    staff_factory(role="FACULTY_COORDINATOR")
    staff_factory(role="TIMETABLE_OFFICER")

    assert list(directory.visible_lecturers()) == [lecturer]


@pytest.mark.django_db
def test_a_deactivated_lecturer_still_appears(lecturer):
    """Deactivation is a state the directory shows, not a disappearance."""
    lecturer.is_active = False
    lecturer.save(update_fields=["is_active"])

    assert list(directory.visible_lecturers()) == [lecturer]
    assert rows_for()[0].state.label == "Inactive"


# --- The assigned-course count ----------------------------------------------


@pytest.mark.django_db
def test_the_count_is_pluralised(lecturer, course_factory):
    course_factory(lecturer=lecturer)
    assert rows_for()[0].course_count_label == "1 course"

    course_factory(lecturer=lecturer)
    assert rows_for()[0].course_count_label == "2 courses"


@pytest.mark.django_db
def test_a_lecturer_with_no_courses_reads_zero(lecturer):
    row = rows_for()[0]
    assert row.course_count == 0
    assert row.course_count_label == "0 courses"


@pytest.mark.django_db
def test_a_deactivated_course_is_not_counted(lecturer, course_factory):
    """The course directory hides it, so this count must hide it too."""
    course_factory(lecturer=lecturer)
    dormant = course_factory(lecturer=lecturer)
    dormant.is_active = False
    dormant.save(update_fields=["is_active"])

    assert rows_for()[0].course_count == 1


@pytest.mark.django_db
def test_counting_is_bounded_regardless_of_lecturer_count(
    django_assert_num_queries, staff_factory, course_factory, lecturer, reference_data
):
    """No N+1: ten lecturers cost the same as one (AGENTS.md section 18)."""
    course_factory(lecturer=lecturer)
    for _ in range(9):
        other = staff_factory(role="LECTURER", department=reference_data["department"])
        course_factory(lecturer=other)

    with django_assert_num_queries(1):
        rows = rows_for()
        assert [row.course_count for row in rows] == [1] * 10
        # Rendering reads the department off each row; `select_related` means
        # that costs nothing further.
        assert all(row.lecturer.department.name for row in rows)


# --- Searching and filtering ------------------------------------------------


@pytest.mark.django_db
def test_search_matches_name_and_staff_id(staff_factory, lecturer, reference_data):
    staff_factory(
        role="LECTURER",
        full_name="Wanjiku Njoroge",
        staff_id="LEC-0112",
        department=reference_data["department"],
    )

    found = directory.apply_filters(directory.visible_lecturers(), search="njoroge")
    assert [person.staff_id for person in found] == ["LEC-0112"]

    found = directory.apply_filters(directory.visible_lecturers(), search="LEC-0112")
    assert [person.staff_id for person in found] == ["LEC-0112"]

    assert directory.apply_filters(directory.visible_lecturers(), search="mwangi").count() == 1


@pytest.mark.django_db
def test_search_does_not_match_the_email(lecturer):
    """The toolbar says "staff name or ID"; matching more would surprise."""
    assert (
        directory.apply_filters(directory.visible_lecturers(), search=lecturer.email).count() == 0
    )


@pytest.mark.django_db
def test_the_department_filter_narrows(staff_factory, lecturer):
    education = Department.objects.create(name="Education", code="EDU")
    staff_factory(role="LECTURER", full_name="Wanjiku Njoroge", department=education)

    found = directory.apply_filters(directory.visible_lecturers(), department=str(education.pk))
    assert [person.full_name for person in found] == ["Wanjiku Njoroge"]


@pytest.mark.django_db
def test_search_and_department_compose(staff_factory, lecturer, reference_data):
    """Applying both narrows by both, rather than the later replacing the earlier."""
    education = Department.objects.create(name="Education", code="EDU")
    staff_factory(role="LECTURER", full_name="Elias Otieno", department=education)

    found = directory.apply_filters(
        directory.visible_lecturers(),
        search="elias",
        department=str(reference_data["department"].pk),
    )
    assert [person.full_name for person in found] == ["Elias Mwangi"]


@pytest.mark.django_db
def test_an_unknown_filter_value_narrows_nothing(lecturer):
    everyone = directory.visible_lecturers()
    assert directory.apply_filters(everyone, search="", department="").count() == 1
    assert directory.apply_filters(everyone, department="not-a-number").count() == 1


# --- The header's supporting sentence ---------------------------------------


@pytest.mark.django_db
def test_the_supporting_sentence_counts_real_rows(staff_factory, lecturer):
    education = Department.objects.create(name="Education", code="EDU")
    staff_factory(role="LECTURER", department=education)

    everyone = directory.visible_lecturers()
    sentence = directory.directory_supporting(
        everyone.count(), directory.department_count(everyone)
    )
    assert sentence == "2 lecturer accounts · 2 departments"


def test_the_supporting_sentence_is_singular_for_one():
    assert directory.directory_supporting(1, 1) == "1 lecturer account · 1 department"


@pytest.mark.django_db
def test_a_lecturer_without_a_department_is_not_counted_as_one(staff_factory):
    staff_factory(role="LECTURER", department=None)
    everyone = directory.visible_lecturers()
    assert directory.department_count(everyone) == 0


# --- The profile's record descriptor ----------------------------------------


@pytest.mark.django_db
def test_the_record_descriptor_names_id_department_and_standing(lecturer):
    assert directory.record_descriptor(lecturer) == (
        f"{lecturer.staff_id} · Computing & Informatics · active lecturer account"
    )


@pytest.mark.django_db
def test_the_record_descriptor_says_when_an_account_is_deactivated(lecturer):
    lecturer.is_active = False
    assert "deactivated lecturer account" in directory.record_descriptor(lecturer)


# --- Assigned courses on the profile ----------------------------------------


@pytest.mark.django_db
def test_assigned_courses_carry_their_enrolment_count(lecturer, course, student_factory):
    Enrollment.objects.create(course=course, student=student_factory())
    Enrollment.objects.create(course=course, student=student_factory())

    row = directory.assigned_courses(lecturer).get()
    assert row.student_count == 2


@pytest.mark.django_db
def test_assigned_courses_include_deactivated_units(lecturer, course_factory):
    """The profile is the record of what this person holds, in full."""
    dormant = course_factory(lecturer=lecturer)
    dormant.is_active = False
    dormant.save(update_fields=["is_active"])

    assert directory.assigned_courses(lecturer).count() == 1


@pytest.mark.django_db
def test_the_assigned_course_table_is_bounded(django_assert_num_queries, lecturer, course_factory):
    for _ in range(5):
        course_factory(lecturer=lecturer)

    today = timezone.localdate()
    with django_assert_num_queries(3):
        courses = list(directory.with_session_windows(directory.assigned_courses(lecturer), today))
        assert len(courses) == 5
        assert all(hasattr(course, "forward_sessions") for course in courses)


# --- The export -------------------------------------------------------------


@pytest.mark.django_db
def test_the_export_leads_with_its_header(lecturer):
    rows = list(directory.csv_rows(directory.with_course_counts(directory.visible_lecturers())))
    assert rows[0] == directory.CSV_HEADER


@pytest.mark.django_db
def test_the_export_writes_iso_dates_and_the_account_label(lecturer, course_factory):
    course_factory(lecturer=lecturer)
    lecturer.must_change_password = True
    lecturer.save(update_fields=["must_change_password"])

    rows = list(directory.csv_rows(directory.with_course_counts(directory.visible_lecturers())))
    staff_id, full_name, title, department, count, phone, email, state, joined = rows[1]

    assert (staff_id, full_name, title) == (lecturer.staff_id, "Elias Mwangi", "Dr.")
    assert (department, count, email) == ("Computing & Informatics", "1", lecturer.email)
    assert state == "Pending reset"
    assert joined == lecturer.date_joined.date().isoformat()
