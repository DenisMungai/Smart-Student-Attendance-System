"""The registration form: validation, errors and photograph handling."""

from __future__ import annotations

import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from apps.students.forms import StudentForm
from core.forms import focus_first_error


def form_data(reference_data, **overrides) -> dict[str, str]:
    data = {
        "student_id": "STU2025001",
        "year_of_study": "2",
        "registration_number": "REG/2025/1045",
        "phone": "0712 345 678",
        "full_name": "John Mwangi Kamau",
        "email": "john.mwangi@students.ac.ke",
        "programme": str(reference_data["programme"].id),
        "department": str(reference_data["department"].id),
    }
    data.update(overrides)
    return data


def image_upload(name: str = "photo.jpg", size: tuple[int, int] = (800, 800)):
    buffer = io.BytesIO()
    Image.new("RGB", size, (10, 60, 120)).save(buffer, format="JPEG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/jpeg")


@pytest.mark.django_db
def test_the_screenshot_field_set_is_enough_to_register(reference_data):
    form = StudentForm(data=form_data(reference_data))
    assert form.is_valid(), form.errors
    student = form.save()
    assert student.student_id == "STU2025001"
    assert student.status == student.Status.ACTIVE


@pytest.mark.django_db
def test_the_eight_asterisked_fields_are_all_required(reference_data):
    form = StudentForm(data={})
    assert not form.is_valid()
    assert set(form.errors) == {
        "student_id",
        "year_of_study",
        "registration_number",
        "phone",
        "full_name",
        "email",
        "programme",
        "department",
    }


@pytest.mark.django_db
def test_the_photograph_is_optional(reference_data):
    form = StudentForm(data=form_data(reference_data))
    assert form.is_valid(), form.errors
    assert not form.save().photograph


@pytest.mark.django_db
def test_a_duplicate_student_id_is_a_field_error(reference_data, student_factory):
    existing = student_factory()
    form = StudentForm(data=form_data(reference_data, student_id=existing.student_id))
    assert not form.is_valid()
    assert "already registered" in form.errors["student_id"][0]


@pytest.mark.django_db
def test_a_duplicate_registration_number_is_a_field_error(reference_data, student_factory):
    existing = student_factory()
    form = StudentForm(
        data=form_data(reference_data, registration_number=existing.registration_number)
    )
    assert not form.is_valid()
    assert "already registered" in form.errors["registration_number"][0]


@pytest.mark.django_db
def test_a_malformed_email_is_a_field_error(reference_data):
    form = StudentForm(data=form_data(reference_data, email="not-an-email"))
    assert not form.is_valid()
    assert "email" in form.errors


@pytest.mark.django_db
def test_a_year_outside_the_four_groups_is_refused(reference_data):
    form = StudentForm(data=form_data(reference_data, year_of_study="7"))
    assert not form.is_valid()
    assert "year_of_study" in form.errors


@pytest.mark.django_db
def test_whitespace_is_trimmed_from_identifiers(reference_data):
    form = StudentForm(
        data=form_data(
            reference_data,
            student_id="  STU2025001  ",
            full_name="  John   Mwangi  Kamau ",
        )
    )
    assert form.is_valid(), form.errors
    student = form.save()
    assert student.student_id == "STU2025001"
    assert student.full_name == "John Mwangi Kamau"


@pytest.mark.django_db
def test_a_photograph_is_re_encoded_before_storage(reference_data):
    upload = image_upload()
    original = upload.read()
    upload.seek(0)

    form = StudentForm(data=form_data(reference_data), files={"photograph": upload})
    assert form.is_valid(), form.errors
    student = form.save()

    student.photograph.open("rb")
    stored = student.photograph.read()
    student.photograph.close()
    assert stored != original
    assert Image.open(io.BytesIO(stored)).size == (512, 512)

    student.photograph.delete(save=False)


@pytest.mark.django_db
def test_a_renamed_non_image_is_a_field_error_not_a_crash(reference_data):
    disguised = SimpleUploadedFile("payload.jpg", b"plain text", content_type="image/jpeg")
    form = StudentForm(data=form_data(reference_data), files={"photograph": disguised})
    assert not form.is_valid()
    assert "readable image" in form.errors["photograph"][0]


@pytest.mark.django_db
def test_an_oversized_photograph_is_a_field_error(reference_data):
    too_big = SimpleUploadedFile("big.jpg", b"x" * (5 * 1024 * 1024 + 1), "image/jpeg")
    form = StudentForm(data=form_data(reference_data), files={"photograph": too_big})
    assert not form.is_valid()
    assert "5 MB" in form.errors["photograph"][0]


@pytest.mark.django_db
def test_focus_moves_to_the_first_invalid_field(reference_data):
    form = StudentForm(data=form_data(reference_data, student_id=""))
    assert not form.is_valid()
    focus_first_error(form)

    assert form.fields["student_id"].widget.attrs.get("autofocus")
    assert not form.fields["full_name"].widget.attrs.get("autofocus")


@pytest.mark.django_db
def test_editing_without_touching_the_photograph_keeps_the_record(reference_data, student):
    form = StudentForm(
        data=form_data(reference_data, student_id=student.student_id, full_name="Joyce M Muthoni"),
        instance=student,
    )
    assert form.is_valid(), form.errors
    assert form.save().full_name == "Joyce M Muthoni"
