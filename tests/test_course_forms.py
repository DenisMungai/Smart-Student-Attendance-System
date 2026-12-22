"""`CourseForm`, `ClassSessionForm` and `EnrolmentForm`."""

from __future__ import annotations

import datetime as dt

import pytest

from apps.academics.forms import ClassSessionForm, CourseForm, EnrolmentForm
from apps.academics.models import Course, Enrollment
from core.services import session_planner


def payload(semester, lecturer, **overrides) -> dict[str, object]:
    """A complete, valid submission of the create form."""
    class_date = session_planner.align_to_weekday(semester.start_date, 0)
    data = {
        "code": "CSC 214",
        "title": "Data Structures",
        "lecturer": lecturer.pk,
        "venue": "LT 3",
        "class_date": class_date.isoformat(),
        "semester": semester.pk,
        "start_time": "10:00",
        "end_time": "12:00",
        "academic_year": semester.academic_year_id,
        "expected_enrollment": "92",
    }
    data.update(overrides)
    return data


# --- A valid submission -----------------------------------------------------


@pytest.mark.django_db
def test_a_valid_submission_creates_the_course_and_its_series(teaching_period, lecturer):
    form = CourseForm(data=payload(teaching_period, lecturer))
    assert form.is_valid(), form.errors

    course = form.save()
    assert course.code == "CSC 214"
    assert course.slug == "csc-214"
    # Derived, never asked for.
    assert course.department == lecturer.department
    assert course.weekday == 0
    assert form.sessions_created == course.sessions.count() > 0


@pytest.mark.django_db
def test_the_weekday_comes_from_the_class_date(teaching_period, lecturer):
    wednesday = session_planner.align_to_weekday(teaching_period.start_date, 2)
    form = CourseForm(data=payload(teaching_period, lecturer, class_date=wednesday.isoformat()))
    assert form.is_valid(), form.errors
    assert form.save().weekday == 2


@pytest.mark.django_db
def test_expected_enrollment_is_optional(teaching_period, lecturer):
    """No asterisk on it in courseCreate.png."""
    form = CourseForm(data=payload(teaching_period, lecturer, expected_enrollment=""))
    assert form.is_valid(), form.errors
    assert form.save().expected_enrollment is None


@pytest.mark.django_db
def test_the_time_inputs_render_24_hour(teaching_period, lecturer):
    form = CourseForm(data=payload(teaching_period, lecturer))
    assert 'type="time"' in str(form["start_time"])
    assert 'type="time"' in str(form["end_time"])


@pytest.mark.django_db
def test_the_lecturer_select_offers_lecturers_only(teaching_period, lecturer, staff_factory):
    officer = staff_factory(role="TIMETABLE_OFFICER")
    form = CourseForm()
    choices = list(form.fields["lecturer"].queryset)
    assert lecturer in choices
    assert officer not in choices
    assert form.fields["lecturer"].empty_label == "Select a lecturer"


@pytest.mark.django_db
def test_the_lecturer_select_reads_as_a_name(teaching_period, lecturer):
    form = CourseForm()
    assert form.fields["lecturer"].label_from_instance(lecturer) == "Dr. Elias Mwangi"


@pytest.mark.django_db
def test_no_select_reads_as_dashes(teaching_period, lecturer):
    form = CourseForm()
    for name in ("lecturer", "semester", "academic_year"):
        assert form.fields[name].empty_label != "---------"


# --- Refusals ---------------------------------------------------------------


@pytest.mark.django_db
def test_a_duplicate_code_is_refused_under_the_field(teaching_period, lecturer, course_factory):
    course_factory(code="CSC 214")
    form = CourseForm(data=payload(teaching_period, lecturer))

    assert not form.is_valid()
    assert "code" in form.errors
    assert Course.objects.count() == 1


@pytest.mark.django_db
def test_a_code_that_collides_only_on_its_slug_is_refused(
    teaching_period, lecturer, course_factory
):
    """`CSC 214` and `CSC-214` differ, but share a URL."""
    course_factory(code="CSC 214")
    form = CourseForm(data=payload(teaching_period, lecturer, code="CSC-214"))
    assert not form.is_valid()
    assert "code" in form.errors


@pytest.mark.django_db
def test_an_end_time_before_the_start_is_refused(teaching_period, lecturer):
    form = CourseForm(data=payload(teaching_period, lecturer, start_time="12:00", end_time="10:00"))
    assert not form.is_valid()
    assert "end_time" in form.errors


@pytest.mark.django_db
def test_an_end_time_equal_to_the_start_is_refused(teaching_period, lecturer):
    form = CourseForm(data=payload(teaching_period, lecturer, start_time="10:00", end_time="10:00"))
    assert not form.is_valid()
    assert "end_time" in form.errors


@pytest.mark.django_db
def test_a_class_date_outside_the_semester_names_its_dates(teaching_period, lecturer):
    outside = (teaching_period.end_date + dt.timedelta(days=14)).isoformat()
    form = CourseForm(data=payload(teaching_period, lecturer, class_date=outside))

    assert not form.is_valid()
    message = str(form.errors["class_date"])
    assert teaching_period.label in message
    assert str(teaching_period.start_date.year) in message


@pytest.mark.django_db
def test_a_semester_from_another_year_is_refused(teaching_period, lecturer):
    from apps.academics.models import AcademicYear

    other = AcademicYear.objects.create(
        label="2027/28", start_date=dt.date(2027, 9, 1), end_date=dt.date(2028, 8, 31)
    )
    form = CourseForm(data=payload(teaching_period, lecturer, academic_year=other.pk))

    assert not form.is_valid()
    assert "semester" in form.errors


@pytest.mark.django_db
def test_a_lecturer_without_a_department_is_refused_on_their_own_field(
    teaching_period, staff_factory
):
    """A course takes its department from its lecturer (assumption 4)."""
    unplaced = staff_factory(role="LECTURER", department=None)
    form = CourseForm(data=payload(teaching_period, unplaced))

    assert not form.is_valid()
    assert "lecturer" in form.errors


# --- Editing ----------------------------------------------------------------


@pytest.mark.django_db
def test_editing_a_course_does_not_trip_its_own_uniqueness(course, teaching_period, lecturer):
    form = CourseForm(instance=course, data=payload(teaching_period, lecturer, title="Renamed"))
    assert form.is_valid(), form.errors
    assert form.save().title == "Renamed"


@pytest.mark.django_db
def test_the_edit_form_opens_on_the_first_session_date(course):
    session_planner.generate_sessions(course)
    form = CourseForm(instance=course)
    assert form.fields["class_date"].initial == course.sessions.first().session_date
    assert form.fields["academic_year"].initial == course.semester.academic_year_id


# --- The two smaller forms --------------------------------------------------


@pytest.mark.django_db
def test_the_session_form_refuses_a_date_outside_the_semester(course):
    outside = course.semester.end_date + dt.timedelta(days=7)
    form = ClassSessionForm(data={"session_date": outside.isoformat()}, course=course)
    assert not form.is_valid()
    assert course.semester.label in str(form.errors["session_date"])


@pytest.mark.django_db
def test_the_session_form_accepts_a_date_inside_the_semester(course):
    inside = course.semester.start_date + dt.timedelta(days=7)
    form = ClassSessionForm(data={"session_date": inside.isoformat()}, course=course)
    assert form.is_valid(), form.errors


@pytest.mark.django_db
def test_the_enrolment_form_offers_only_students_not_already_enrolled(course, student_factory):
    enrolled = student_factory()
    free = student_factory()
    Enrollment.objects.create(course=course, student=enrolled)

    choices = list(EnrolmentForm(course=course).fields["students"].queryset)
    assert free in choices
    assert enrolled not in choices


@pytest.mark.django_db
def test_the_enrolment_form_skips_archived_students(course, student_factory):
    from apps.students.models import Student

    archived = student_factory()
    archived.status = Student.Status.ARCHIVED
    archived.save(update_fields=["status"])

    assert archived not in list(EnrolmentForm(course=course).fields["students"].queryset)
