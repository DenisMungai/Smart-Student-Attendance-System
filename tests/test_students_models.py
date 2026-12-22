"""The `Student` model: identifiers, derived properties and retention."""

from __future__ import annotations

import pytest
from django.db.models import ProtectedError
from django.db.utils import IntegrityError

from apps.students.models import Student


@pytest.mark.django_db
def test_a_student_is_active_on_creation(student):
    assert student.status == Student.Status.ACTIVE
    assert not student.is_archived


@pytest.mark.django_db
def test_student_id_is_unique(student_factory, student):
    with pytest.raises(IntegrityError):
        student_factory(student_id=student.student_id)


@pytest.mark.django_db
def test_registration_number_is_unique(student_factory, student):
    with pytest.raises(IntegrityError):
        student_factory(registration_number=student.registration_number)


@pytest.mark.django_db
def test_initials_match_the_avatar_in_the_screenshots(student_factory):
    assert student_factory(full_name="Joyce Muthoni").initials == "JM"
    assert student_factory(full_name="Daniel Kiptoo").initials == "DK"
    assert student_factory(full_name="Owen Maina").initials == "OM"


@pytest.mark.django_db
def test_initials_handle_one_word_and_three_word_names(student_factory):
    assert student_factory(full_name="Madonna").initials == "MA"
    assert student_factory(full_name="John Mwangi Kamau").initials == "JK"


@pytest.mark.django_db
def test_student_and_staff_initials_share_one_implementation(student_factory, staff_factory):
    student = student_factory(full_name="Amina Mwangi")
    staff = staff_factory(full_name="Amina Mwangi")
    assert student.initials == staff.initials == "AM"


@pytest.mark.django_db
def test_year_label_reads_as_the_profile_card_shows_it(student_factory):
    assert student_factory(year_of_study=3).year_label == "Year 3"


@pytest.mark.django_db
def test_record_descriptor_is_the_profile_supporting_line(student):
    assert student.record_descriptor == "STU-2023-0148 · active student record"

    student.status = Student.Status.ARCHIVED
    assert student.record_descriptor == "STU-2023-0148 · archived student record"


@pytest.mark.django_db
def test_photo_url_is_blank_rather_than_raising_when_no_photograph(student):
    assert student.photo_url == ""


@pytest.mark.django_db
def test_a_programme_with_students_cannot_be_deleted(student, reference_data):
    """PROTECT: attendance history must survive reference-data housekeeping."""
    with pytest.raises(ProtectedError):
        reference_data["programme"].delete()


@pytest.mark.django_db
def test_a_department_with_students_cannot_be_deleted(student, reference_data):
    with pytest.raises(ProtectedError):
        reference_data["department"].delete()


@pytest.mark.django_db
def test_archiving_keeps_every_field(student):
    student.status = Student.Status.ARCHIVED
    student.save(update_fields=["status"])

    stored = Student.objects.get(pk=student.pk)
    assert stored.full_name == "Joyce Muthoni"
    assert stored.registration_number == student.registration_number
    assert stored.is_archived


@pytest.mark.django_db
def test_students_are_ordered_by_name(student_factory):
    student_factory(full_name="Zara Yegon")
    student_factory(full_name="Anne Njeri")
    assert [s.full_name for s in Student.objects.all()] == ["Anne Njeri", "Zara Yegon"]


@pytest.mark.django_db
def test_absolute_url_addresses_a_student_by_student_id(student):
    assert student.get_absolute_url() == "/students/STU-2023-0148/"
