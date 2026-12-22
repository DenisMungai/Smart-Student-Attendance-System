"""The seed command.

Idempotence is the property worth testing: a reviewer runs `seed_demo` more
than once, and a command that quietly doubled its rows each time would make
every later figure wrong.
"""

from __future__ import annotations

from datetime import date
from io import StringIO

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command

from apps.academics.models import AcademicYear, Department, Programme, Semester
from apps.policy.models import SystemPolicy
from apps.students.models import Student
from core.services.academic_calendar import academic_context, current_semester


def seed(**kwargs) -> str:
    out = StringIO()
    call_command("seed_demo", stdout=out, **kwargs)
    return out.getvalue()


def row_counts() -> dict[str, int]:
    return {
        "departments": Department.objects.count(),
        "programmes": Programme.objects.count(),
        "years": AcademicYear.objects.count(),
        "semesters": Semester.objects.count(),
        "policy": SystemPolicy.objects.count(),
        "staff": get_user_model().objects.count(),
        "students": Student.objects.count(),
    }


@pytest.fixture
def seeded(db):
    seed()


class TestWhatItCreates:
    def test_counts_match_the_design_doc(self, seeded):
        counts = row_counts()
        assert counts["departments"] == 4
        assert counts["programmes"] == 5
        assert counts["years"] == 1
        assert counts["semesters"] == 1
        assert counts["policy"] == 1
        assert counts["staff"] == 7

    def test_named_records_match_the_screenshots(self, seeded):
        User = get_user_model()
        amina = User.objects.get(staff_id="ADM-0012")
        assert amina.full_name == "Amina Mwangi"
        assert amina.role == "ADMIN"
        assert amina.email == "amina.mwangi@northbridge.ac.ke"

        elias = User.objects.get(staff_id="LEC-0086")
        assert elias.full_name == "Elias Mwangi"
        assert elias.department.name == "Computing & Informatics"

        assert User.objects.filter(staff_id="LEC-0112").exists()
        assert User.objects.filter(staff_id="LEC-0034").exists()

    def test_every_role_is_represented(self, seeded):
        roles = set(get_user_model().objects.values_list("role", flat=True))
        assert roles == {"ADMIN", "FACULTY_COORDINATOR", "TIMETABLE_OFFICER", "LECTURER"}

    def test_the_administrator_can_reach_the_admin_site(self, seeded):
        amina = get_user_model().objects.get(staff_id="ADM-0012")
        assert amina.is_staff and amina.is_superuser

    def test_lecturers_have_a_department(self, seeded):
        lecturers = get_user_model().objects.filter(role="LECTURER")
        assert lecturers.count() == 4
        assert all(lecturer.department is not None for lecturer in lecturers)

    def test_the_current_period_is_set(self, seeded):
        semester = current_semester()
        assert semester is not None
        assert semester.label == "Semester I"
        assert semester.academic_year.label == "2026/27"

    def test_the_shell_labels_match_the_screenshot(self, seeded):
        context = academic_context()
        assert context.academic_year_label == "Academic Year 2026/27"
        assert context.semester_label == "Semester I · Registrar's Office"

    def test_the_seeded_password_signs_in(self, seeded, client):
        signed_in = client.login(
            email="amina.mwangi@northbridge.ac.ke", password="Reg1stry-Demo-2026"
        )
        assert signed_in

    def test_a_chosen_password_is_used(self, db):
        seed(password="An0ther-Dev-Pass")
        amina = get_user_model().objects.get(staff_id="ADM-0012")
        assert amina.check_password("An0ther-Dev-Pass")


class TestIdempotence:
    def test_a_second_run_changes_no_counts(self, seeded):
        before = row_counts()
        seed()
        assert row_counts() == before

    def test_a_second_run_reports_finding_not_creating(self, seeded):
        output = seed()
        assert "created   0" in output
        assert "found   4" in output

    def test_a_second_run_leaves_one_current_semester(self, seeded):
        seed()
        assert Semester.objects.filter(is_current=True).count() == 1

    def test_a_second_run_does_not_reset_an_edited_policy(self, seeded):
        policy = SystemPolicy.load()
        policy.at_risk_threshold = 80
        policy.save()

        seed()

        assert SystemPolicy.load().at_risk_threshold == 80


# --- The student intake (build-order step 3) --------------------------------


@pytest.mark.django_db
def test_the_intake_is_demo_sized(seeded):
    """Design doc decision 9: roughly sixty students, not 1,842."""
    assert Student.objects.count() == 60


@pytest.mark.django_db
def test_the_four_students_named_in_the_screenshots_are_exact(seeded):
    expected = {
        "STU-2023-0148": ("Joyce Muthoni", "BSc Computer Science", 3),
        "STU-2024-0286": ("Daniel Kiptoo", "BA Education", 2),
        "STU-2022-0031": ("Anne Njeri", "BSc Information Technology", 4),
        "STU-2025-0452": ("Owen Maina", "BCom Accounting", 1),
    }
    for student_id, (name, programme, year) in expected.items():
        student = Student.objects.get(student_id=student_id)
        assert student.full_name == name
        assert student.programme.name == programme
        assert student.year_of_study == year


@pytest.mark.django_db
def test_joyce_muthoni_matches_the_profile_screenshot(seeded):
    joyce = Student.objects.get(student_id="STU-2023-0148")
    assert joyce.registration_number == "REG/CSC/23/0148"
    assert joyce.department.name == "Computing & Informatics"
    assert joyce.phone == "+254 712 884 219"
    assert joyce.email == "j.muthoni@northbridge.ac.ke"
    assert joyce.created_at.date() == date(2023, 9, 11)


@pytest.mark.django_db
def test_the_intake_spans_every_programme_and_year_group(seeded):
    # order_by() clears Student.Meta.ordering. Without it the ordering field
    # joins the SELECT and every row counts as distinct.
    assert Student.objects.order_by().values("programme").distinct().count() == 5
    assert sorted(
        Student.objects.order_by().values_list("year_of_study", flat=True).distinct()
    ) == [
        1,
        2,
        3,
        4,
    ]


@pytest.mark.django_db
def test_every_student_is_active_and_identifiers_are_unique(seeded):
    students = list(Student.objects.all())
    assert all(student.status == Student.Status.ACTIVE for student in students)
    assert len({s.student_id for s in students}) == len(students)
    assert len({s.registration_number for s in students}) == len(students)


@pytest.mark.django_db
def test_no_photograph_is_seeded(seeded):
    """media/ is git-ignored; a student's likeness is not demo data."""
    assert not any(student.photograph for student in Student.objects.all())


@pytest.mark.django_db
def test_a_students_department_always_matches_its_programme(seeded):
    for student in Student.objects.select_related("programme__department", "department"):
        assert student.department_id == student.programme.department_id


@pytest.mark.django_db
def test_the_intake_is_the_same_on_every_machine(db):
    """Deterministic: a seeded Random, so a failure is reproducible."""
    from apps.academics.management.commands._student_seed import student_intake

    first = [student.student_id for student in student_intake()]
    second = [student.student_id for student in student_intake()]
    assert first == second
