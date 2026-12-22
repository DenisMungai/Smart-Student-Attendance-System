"""Shared fixtures."""

from __future__ import annotations

from datetime import date

import pytest
from django.contrib.auth import get_user_model

PASSWORD = "Reg1stry-Str0ng-Pass"


@pytest.fixture
def staff_factory(db):
    """Creates a staff user of any role."""

    User = get_user_model()
    counter = {"n": 0}

    def _make(role: str = "ADMIN", **kwargs):
        counter["n"] += 1
        n = counter["n"]
        defaults = {
            "email": f"staff{n}@northbridge.ac.ke",
            "full_name": f"Staff Member {n}",
            "staff_id": f"NU-STAFF-{n:04d}",
            "password": PASSWORD,
            "role": role,
        }
        defaults.update(kwargs)
        password = defaults.pop("password")
        return User.objects.create_user(password=password, **defaults)

    return _make


@pytest.fixture
def admin_staff(staff_factory):
    return staff_factory(role="ADMIN")


@pytest.fixture
def current_period(db):
    """The current academic year and semester, matching what `seed_demo` sets.

    Anything asserting the shell's academic footer needs this: since
    build-order step 2 those labels come from the database, and a test database
    has no reference data unless it asks for it.
    """
    from apps.academics.models import AcademicYear, Semester
    from core.services.academic_calendar import set_current_semester

    year = AcademicYear.objects.create(
        label="2026/27", start_date=date(2026, 9, 1), end_date=date(2027, 8, 31)
    )
    semester = Semester.objects.create(
        academic_year=year,
        label="Semester I",
        start_date=date(2026, 9, 7),
        end_date=date(2026, 12, 18),
    )
    set_current_semester(semester)
    return semester


@pytest.fixture
def reference_data(db):
    """One department and one programme, the minimum a student needs."""
    from apps.academics.models import Department, Programme

    department = Department.objects.create(name="Computing & Informatics", code="CI")
    programme = Programme.objects.create(
        name="BSc Computer Science", code="BSC-CS", department=department
    )
    return {"department": department, "programme": programme}


@pytest.fixture
def student_factory(db, reference_data):
    """Creates a student, defaulting every field the form requires."""
    from apps.students.models import Student

    counter = {"n": 0}

    def _make(**kwargs):
        counter["n"] += 1
        n = counter["n"]
        defaults = {
            "student_id": f"STU-2026-{n:04d}",
            "registration_number": f"REG/CSC/26/{n:04d}",
            "full_name": f"Student Number{n}",
            "programme": reference_data["programme"],
            "department": reference_data["department"],
            "year_of_study": 1,
            "phone": "+254 700 000 000",
            "email": f"student{n}@northbridge.ac.ke",
        }
        defaults.update(kwargs)
        return Student.objects.create(**defaults)

    return _make


@pytest.fixture
def student(student_factory):
    return student_factory(full_name="Joyce Muthoni", student_id="STU-2023-0148")
