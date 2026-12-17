"""The seed command.

Idempotence is the property worth testing: a reviewer runs `seed_demo` more
than once, and a command that quietly doubled its rows each time would make
every later figure wrong.
"""

from __future__ import annotations

from io import StringIO

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command

from apps.academics.models import AcademicYear, Department, Programme, Semester
from apps.policy.models import SystemPolicy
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
