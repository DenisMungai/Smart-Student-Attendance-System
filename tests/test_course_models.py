"""`Course`, `ClassSession` and `Enrollment`: derived fields and constraints."""

from __future__ import annotations

from datetime import date, time

import pytest
from django.db import IntegrityError, transaction

from apps.academics.models import ClassSession, Course, Enrollment

# --- Course -----------------------------------------------------------------


@pytest.mark.django_db
def test_the_slug_is_derived_from_the_code(course_factory):
    """`CSC 214` → `csc-214`: the code keeps its space, the URL does not."""
    course = course_factory(code="CSC 214")
    assert course.slug == "csc-214"
    assert course.get_absolute_url() == "/courses/csc-214/"


@pytest.mark.django_db
def test_a_renamed_course_keeps_its_slug_in_step_with_its_code(course):
    course.code = "CSC 215"
    course.save()
    course.refresh_from_db()
    assert course.slug == "csc-215"


@pytest.mark.django_db
def test_the_department_is_derived_from_the_lecturer(course, reference_data):
    """courseCreate.png has no department field (assumption 4)."""
    assert course.department == reference_data["department"]


@pytest.mark.django_db
def test_reassigning_the_lecturer_moves_the_course_to_their_department(course, staff_factory):
    from apps.academics.models import Department

    law = Department.objects.create(name="Law", code="LAW")
    course.lecturer = staff_factory(role="LECTURER", department=law)
    course.save()
    assert course.department == law


@pytest.mark.django_db
def test_schedule_display_is_the_string_the_screenshot_shows(course_factory):
    course = course_factory(weekday=0, start_time=time(10, 0), end_time=time(12, 0))
    assert course.schedule_display == "Mon · 10:00–12:00"


@pytest.mark.django_db
def test_schedule_display_is_24_hour_not_12(course_factory):
    """Design doc decision 3: 24-hour everywhere, against the form screenshot."""
    course = course_factory(weekday=1, start_time=time(14, 0), end_time=time(16, 30))
    assert course.schedule_display == "Tue · 14:00–16:30"


@pytest.mark.django_db
def test_lecturer_display_carries_the_title(course):
    assert course.lecturer_display == "Dr. Elias Mwangi"


@pytest.mark.django_db
def test_a_duplicate_code_is_refused(course_factory):
    course_factory(code="CSC 214")
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            course_factory(code="CSC 214")


@pytest.mark.django_db
def test_a_course_cannot_end_before_it_starts(course_factory):
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            course_factory(start_time=time(12, 0), end_time=time(10, 0))


@pytest.mark.django_db
def test_courses_are_ordered_by_code(course_factory):
    course_factory(code="LAW 201")
    course_factory(code="ACC 102")
    assert [course.code for course in Course.objects.all()] == ["ACC 102", "LAW 201"]


# --- ClassSession -----------------------------------------------------------


@pytest.mark.django_db
def test_a_course_cannot_hold_two_sessions_on_one_day(course):
    ClassSession.objects.create(
        course=course,
        session_date=date(2026, 10, 12),
        start_time=time(10, 0),
        end_time=time(12, 0),
        venue=course.venue,
    )
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            ClassSession.objects.create(
                course=course,
                session_date=date(2026, 10, 12),
                start_time=time(14, 0),
                end_time=time(16, 0),
                venue=course.venue,
            )


@pytest.mark.django_db
def test_a_session_cannot_end_before_it_starts(course):
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            ClassSession.objects.create(
                course=course,
                session_date=date(2026, 10, 12),
                start_time=time(12, 0),
                end_time=time(10, 0),
                venue=course.venue,
            )


@pytest.mark.django_db
def test_a_session_defaults_to_scheduled(course):
    session = ClassSession.objects.create(
        course=course,
        session_date=date(2026, 10, 12),
        start_time=time(10, 0),
        end_time=time(12, 0),
        venue=course.venue,
    )
    assert session.status == ClassSession.Status.SCHEDULED
    assert session.time_display == "10:00–12:00"


# --- Enrollment -------------------------------------------------------------


@pytest.mark.django_db
def test_a_student_cannot_be_enrolled_twice_on_one_course(course, student):
    Enrollment.objects.create(course=course, student=student)
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Enrollment.objects.create(course=course, student=student)


@pytest.mark.django_db
def test_a_student_may_be_enrolled_on_several_courses(course_factory, student):
    first = course_factory()
    second = course_factory()
    Enrollment.objects.create(course=first, student=student)
    Enrollment.objects.create(course=second, student=student)
    assert student.enrollments.count() == 2
