"""LecturerForm and LecturerPasswordResetForm."""

from __future__ import annotations

import logging

import pytest

from apps.academics.models import Course
from apps.accounts.forms import (
    LECTURER_PLACEHOLDERS,
    LecturerForm,
    LecturerPasswordResetForm,
    assignable_courses,
)
from apps.accounts.models import StaffUser


def payload(department, **overrides) -> dict:
    """A complete, valid submission; override one key to test one rule."""
    data = {
        "staff_id": "LEC-0142",
        "full_name": "Miriam Wambui",
        "department": department.pk,
        "phone": "+254 711 443 229",
        "email": "m.wambui@northbridge.ac.ke",
        "role": "LECTURER",
    }
    data.update(overrides)
    return data


# --- The fields the screenshot shows ----------------------------------------


@pytest.mark.django_db
def test_the_fields_follow_the_screenshots_order(teaching_period):
    form = LecturerForm()
    assert list(form.fields) == [
        "staff_id",
        "full_name",
        "department",
        "phone",
        "email",
        "role",
        "assigned_courses",
    ]


@pytest.mark.django_db
def test_the_labels_are_the_screenshots(teaching_period):
    form = LecturerForm()
    assert form.fields["staff_id"].label == "Lecturer ID"
    assert form.fields["full_name"].label == "Lecturer name"
    assert form.fields["phone"].label == "Telephone number"
    assert form.fields["role"].label == "Account role"
    assert form.fields["assigned_courses"].label == "Assigned courses"


@pytest.mark.django_db
def test_the_placeholders_are_transcribed_from_the_screenshot(teaching_period):
    form = LecturerForm()
    for name, placeholder in LECTURER_PLACEHOLDERS.items():
        assert form.fields[name].widget.attrs["placeholder"] == placeholder


@pytest.mark.django_db
def test_telephone_is_required_even_though_the_model_allows_blank(teaching_period):
    """lecturerRegister.png marks it with an asterisk."""
    assert StaffUser._meta.get_field("phone").blank is True
    assert LecturerForm().fields["phone"].required is True


@pytest.mark.django_db
def test_assigned_courses_is_optional(teaching_period):
    assert LecturerForm().fields["assigned_courses"].required is False


@pytest.mark.django_db
def test_the_role_select_offers_all_four_and_defaults_to_lecturer(teaching_period):
    form = LecturerForm()
    offered = {value for value, _ in form.fields["role"].choices if value}
    assert offered == {"ADMIN", "FACULTY_COORDINATOR", "TIMETABLE_OFFICER", "LECTURER"}
    assert form.fields["role"].initial == StaffUser.Role.LECTURER


# --- The assigned-courses queryset ------------------------------------------


@pytest.mark.django_db
def test_only_active_courses_in_the_current_semester_are_offered(course_factory, teaching_period):
    live = course_factory()
    dormant = course_factory()
    dormant.is_active = False
    dormant.save(update_fields=["is_active"])

    assert list(assignable_courses()) == [live]


@pytest.mark.django_db
def test_the_course_label_reads_code_then_title(course, teaching_period):
    form = LecturerForm()
    assert (
        form.fields["assigned_courses"].label_from_instance(course) == "CSC 214 · Data Structures"
    )


# --- Creating ---------------------------------------------------------------


@pytest.mark.django_db
def test_creating_makes_a_lecturer_with_no_usable_password(reference_data, teaching_period):
    form = LecturerForm(data=payload(reference_data["department"]))
    assert form.is_valid(), form.errors

    lecturer = form.save()
    assert lecturer.role == StaffUser.Role.LECTURER
    assert lecturer.has_usable_password() is False
    assert lecturer.must_change_password is True
    assert lecturer.account_state.label == "Pending reset"


@pytest.mark.django_db
def test_creating_assigns_the_chosen_courses(reference_data, course, teaching_period):
    form = LecturerForm(data=payload(reference_data["department"], assigned_courses=[course.pk]))
    assert form.is_valid(), form.errors

    lecturer = form.save()
    course.refresh_from_db()
    assert course.lecturer == lecturer
    assert list(lecturer.courses.values_list("code", flat=True)) == ["CSC 214"]


@pytest.mark.django_db
def test_a_transferred_course_takes_its_new_lecturers_department(
    reference_data, course, teaching_period
):
    """`Course.save()` re-derives the department, so the filter stays honest."""
    from apps.academics.models import Department

    education = Department.objects.create(name="Education", code="EDU")
    form = LecturerForm(data=payload(education, assigned_courses=[course.pk]))
    assert form.is_valid(), form.errors
    form.save()

    course.refresh_from_db()
    assert course.department == education


@pytest.mark.django_db
def test_the_invitation_is_logged_and_never_carries_a_password(
    reference_data, teaching_period, caplog
):
    with caplog.at_level(logging.INFO, logger="apps.accounts.forms"):
        form = LecturerForm(data=payload(reference_data["department"]))
        assert form.is_valid(), form.errors
        form.save()

    written = "\n".join(record.getMessage() for record in caplog.records)
    assert "invitation" in written
    assert "m.wambui@northbridge.ac.ke" in written
    assert "/login/" in written
    assert "password is recorded" in written


# --- Refusals ---------------------------------------------------------------


@pytest.mark.django_db
def test_a_duplicate_staff_id_is_refused(reference_data, lecturer, teaching_period):
    form = LecturerForm(data=payload(reference_data["department"], staff_id=lecturer.staff_id))
    assert not form.is_valid()
    assert "staff_id" in form.errors


@pytest.mark.django_db
def test_a_duplicate_email_is_refused(reference_data, lecturer, teaching_period):
    form = LecturerForm(data=payload(reference_data["department"], email=lecturer.email))
    assert not form.is_valid()
    assert "email" in form.errors


@pytest.mark.django_db
def test_the_email_is_lowercased_and_the_name_squeezed(reference_data, teaching_period):
    form = LecturerForm(
        data=payload(
            reference_data["department"],
            email="M.Wambui@Northbridge.AC.KE",
            full_name="  Miriam   Wambui ",
        )
    )
    assert form.is_valid(), form.errors
    lecturer = form.save()
    assert lecturer.email == "m.wambui@northbridge.ac.ke"
    assert lecturer.full_name == "Miriam Wambui"


@pytest.mark.django_db
def test_removing_a_course_is_refused_because_the_fk_is_not_nullable(
    lecturer, course, teaching_period
):
    """A course must always name a lecturer, so releasing one is reassignment."""
    assert Course._meta.get_field("lecturer").null is False

    form = LecturerForm(
        instance=lecturer,
        data={
            "staff_id": lecturer.staff_id,
            "full_name": lecturer.full_name,
            "department": lecturer.department_id,
            "phone": "+254 700 000 000",
            "email": lecturer.email,
            "role": "LECTURER",
            "assigned_courses": [],
        },
    )
    assert not form.is_valid()
    message = form.errors["assigned_courses"][0]
    assert "CSC 214" in message
    assert "reassign it from the course record" in message

    course.refresh_from_db()
    assert course.lecturer == lecturer


# --- Editing ----------------------------------------------------------------


@pytest.mark.django_db
def test_editing_preselects_the_courses_already_held(lecturer, course, teaching_period):
    form = LecturerForm(instance=lecturer)
    assert list(form.fields["assigned_courses"].initial) == [course.pk]


@pytest.mark.django_db
def test_editing_does_not_reset_the_password(lecturer, course, teaching_period):
    lecturer.set_password("Reg1stry-Str0ng-Pass")
    lecturer.save(update_fields=["password"])

    form = LecturerForm(
        instance=lecturer,
        data={
            "staff_id": lecturer.staff_id,
            "full_name": "Elias M Mwangi",
            "department": lecturer.department_id,
            "phone": "+254 700 000 000",
            "email": lecturer.email,
            "role": "LECTURER",
            "assigned_courses": [course.pk],
        },
    )
    assert form.is_valid(), form.errors
    saved = form.save()

    assert saved.check_password("Reg1stry-Str0ng-Pass")
    assert saved.must_change_password is False
    assert saved.full_name == "Elias M Mwangi"


# --- The password reset form ------------------------------------------------


@pytest.mark.django_db
def test_setting_a_password_flags_a_pending_change(lecturer):
    form = LecturerPasswordResetForm(
        data={
            "new_password": "Reg1stry-Str0ng-Pass",
            "confirm_password": "Reg1stry-Str0ng-Pass",
        },
        lecturer=lecturer,
    )
    assert form.is_valid(), form.errors
    saved = form.save()

    assert saved.check_password("Reg1stry-Str0ng-Pass")
    assert saved.must_change_password is True
    assert saved.account_state.key == "monitor"


@pytest.mark.django_db
def test_a_weak_password_is_refused_by_the_projects_validators(lecturer):
    form = LecturerPasswordResetForm(
        data={"new_password": "password", "confirm_password": "password"},
        lecturer=lecturer,
    )
    assert not form.is_valid()
    assert "new_password" in form.errors


@pytest.mark.django_db
def test_a_mismatched_confirmation_is_refused(lecturer):
    form = LecturerPasswordResetForm(
        data={
            "new_password": "Reg1stry-Str0ng-Pass",
            "confirm_password": "Reg1stry-Other-Pass",
        },
        lecturer=lecturer,
    )
    assert not form.is_valid()
    assert form.errors["confirm_password"] == ["The two passwords do not match."]


@pytest.mark.django_db
def test_the_reset_is_logged_without_the_password(lecturer, caplog):
    with caplog.at_level(logging.INFO, logger="apps.accounts.forms"):
        form = LecturerPasswordResetForm(
            data={
                "new_password": "Reg1stry-Str0ng-Pass",
                "confirm_password": "Reg1stry-Str0ng-Pass",
            },
            lecturer=lecturer,
        )
        assert form.is_valid(), form.errors
        form.save()

    written = "\n".join(record.getMessage() for record in caplog.records)
    assert "RESET" in written
    assert "Reg1stry-Str0ng-Pass" not in written
