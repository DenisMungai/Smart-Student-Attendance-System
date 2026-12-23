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


@pytest.fixture
def lecturer(staff_factory, reference_data):
    """A lecturer with a department, which `Course.save()` derives from."""
    return staff_factory(
        role="LECTURER",
        full_name="Elias Mwangi",
        title="Dr.",
        department=reference_data["department"],
    )


@pytest.fixture
def teaching_period(db, current_period):
    """A semester window around today, so sessions can be past and future.

    `current_period` is fixed in 2026 on purpose -- the shell footer asserts
    its labels. Course tests need a window the clock is actually inside, so
    this moves the same semester to straddle today.
    """
    from datetime import timedelta

    from django.utils import timezone

    today = timezone.localdate()
    current_period.start_date = today - timedelta(days=today.weekday() + 70)
    current_period.end_date = today + timedelta(days=(4 - today.weekday()) + 42)
    current_period.save(update_fields=["start_date", "end_date"])
    return current_period


@pytest.fixture
def course_factory(db, teaching_period, lecturer):
    """Creates a course, defaulting every field the form requires."""
    from datetime import time

    from apps.academics.models import Course

    counter = {"n": 0}

    def _make(**kwargs):
        counter["n"] += 1
        n = counter["n"]
        defaults = {
            "code": f"CSC {200 + n}",
            "title": f"Course Number {n}",
            "lecturer": lecturer,
            "semester": teaching_period,
            "venue": "LT 3",
            "weekday": 0,
            "start_time": time(10, 0),
            "end_time": time(12, 0),
        }
        defaults.update(kwargs)
        return Course.objects.create(**defaults)

    return _make


@pytest.fixture
def course(course_factory):
    return course_factory(code="CSC 214", title="Data Structures")


@pytest.fixture
def class_session(db, course):
    """Today's CSC 214 session, with the clock inside its window.

    The window is computed around "now" rather than fixed at 10:00–12:00 so
    that the live-session path -- the one the register's checkbox stamp and
    the `N live` chip depend on -- is exercised whatever time the suite runs.
    """
    from datetime import time, timedelta

    from django.utils import timezone

    from apps.academics.models import ClassSession

    now = timezone.localtime()
    # Five minutes in, so the clock is inside the window *and* inside the
    # default ten-minute late threshold: ticking a row reads Present, which
    # is the ordinary case. The late case is tested by moving the clock.
    opens, closes = now - timedelta(minutes=5), now + timedelta(minutes=60)
    if opens.date() != now.date() or closes.date() != now.date():
        # A suite run either side of midnight would otherwise build a window
        # that does not contain the clock it was built around.
        start, end = time(0, 0), time(23, 59)
    else:
        start = opens.time().replace(second=0, microsecond=0)
        end = closes.time().replace(second=0, microsecond=0)

    return ClassSession.objects.create(
        course=course,
        session_date=now.date(),
        start_time=start,
        end_time=end,
        venue=course.venue,
    )


#: The four students attendance.png names, in the order the roster shows them.
ROSTER_NAMES: tuple[tuple[str, str], ...] = (
    ("Anne Njeri", "STU-2022-0031"),
    ("Daniel Kiptoo", "STU-2024-0286"),
    ("Joyce Muthoni", "STU-2023-0148"),
    ("Owen Maina", "STU-2025-0452"),
)


@pytest.fixture
def roster(db, course, student_factory):
    """The four students UI_Design/attendance.png shows, enrolled on CSC 214."""
    from apps.academics.models import Enrollment

    students = [
        student_factory(full_name=name, student_id=student_id) for name, student_id in ROSTER_NAMES
    ]
    for student in students:
        Enrollment.objects.create(course=course, student=student)
    return students


@pytest.fixture
def policy_row(db):
    from apps.policy.models import SystemPolicy

    return SystemPolicy.load()


@pytest.fixture(autouse=True)
def report_storage_root(settings, tmp_path):
    """Keep generated report files out of the working tree.

    `GeneratedReport.file` is stored under `REPORT_STORAGE_ROOT`, which is a
    real directory inside the project. Without this, every test that
    generates a report would leave a PDF naming students on disk, and the
    suite's output would accumulate across runs. `ReportStorage` reads the
    setting lazily, so pointing it at pytest's per-test temporary directory
    is enough -- no test needs to know about it.
    """
    settings.REPORT_STORAGE_ROOT = tmp_path / "reports"
    return settings.REPORT_STORAGE_ROOT


@pytest.fixture(autouse=True)
def fast_password_hashing(settings):
    """Hash test passwords cheaply, so the suite runs in minutes not hours.

    Django's default PBKDF2 hasher is deliberately slow -- 1,200,000
    iterations in 5.1 -- and almost every test here creates at least one
    staff user, so the suite spent the bulk of its runtime stretching
    passwords that no attacker will ever see. MD5 is unfit for storing a real
    password and is used here for exactly that reason: it is confined to the
    test settings, where the cost buys nothing. `config/settings.py` sets no
    `PASSWORD_HASHERS`, so production keeps Django's secure default.
    """
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
