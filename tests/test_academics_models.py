"""Reference-data constraints and the academic-calendar service.

The constraints here are the kind that only ever fail in production, so they
are asserted against the database rather than trusted to convention.
"""

from __future__ import annotations

from datetime import date

import pytest
from django.db import IntegrityError, transaction

from apps.academics.models import AcademicYear, Department, Programme, Semester
from core.services.academic_calendar import (
    UNSET_LABEL,
    academic_context,
    current_academic_year,
    current_semester,
    set_current_semester,
)


@pytest.fixture
def year(db):
    return AcademicYear.objects.create(
        label="2026/27", start_date=date(2026, 9, 1), end_date=date(2027, 8, 31)
    )


@pytest.fixture
def semester(year):
    return Semester.objects.create(
        academic_year=year,
        label="Semester I",
        start_date=date(2026, 9, 7),
        end_date=date(2026, 12, 18),
    )


class TestDepartmentAndProgramme:
    def test_department_name_is_unique(self, db):
        Department.objects.create(name="Law", code="LAW")
        with pytest.raises(IntegrityError):
            Department.objects.create(name="Law", code="LAW2")

    def test_programme_name_is_unique_within_a_department(self, db):
        law = Department.objects.create(name="Law", code="LAW")
        Programme.objects.create(name="LLB Law", code="LLB", department=law)
        with pytest.raises(IntegrityError):
            Programme.objects.create(name="LLB Law", code="LLB-2", department=law)

    def test_same_programme_name_allowed_in_another_department(self, db):
        law = Department.objects.create(name="Law", code="LAW")
        education = Department.objects.create(name="Education", code="EDU")
        Programme.objects.create(name="Foundation Year", code="FY-LAW", department=law)
        Programme.objects.create(name="Foundation Year", code="FY-EDU", department=education)
        assert Programme.objects.count() == 2

    def test_department_with_staff_or_programmes_is_protected(self, db):
        from django.db.models import ProtectedError

        law = Department.objects.create(name="Law", code="LAW")
        Programme.objects.create(name="LLB Law", code="LLB", department=law)
        with pytest.raises(ProtectedError):
            law.delete()


class TestCurrentPeriod:
    def test_a_second_current_year_is_refused(self, year):
        year.is_current = True
        year.save()
        with pytest.raises(IntegrityError), transaction.atomic():
            AcademicYear.objects.create(
                label="2027/28",
                start_date=date(2027, 9, 1),
                end_date=date(2028, 8, 31),
                is_current=True,
            )

    def test_a_second_current_semester_is_refused(self, semester):
        semester.is_current = True
        semester.save()
        with pytest.raises(IntegrityError), transaction.atomic():
            Semester.objects.create(
                academic_year=semester.academic_year,
                label="Semester II",
                start_date=date(2027, 1, 11),
                end_date=date(2027, 4, 23),
                is_current=True,
            )

    def test_many_non_current_rows_are_fine(self, year):
        AcademicYear.objects.create(
            label="2027/28", start_date=date(2027, 9, 1), end_date=date(2028, 8, 31)
        )
        assert AcademicYear.objects.filter(is_current=False).count() == 2

    def test_a_year_must_end_after_it_starts(self, db):
        with pytest.raises(IntegrityError):
            AcademicYear.objects.create(
                label="broken", start_date=date(2027, 9, 1), end_date=date(2026, 9, 1)
            )

    def test_a_semester_must_end_after_it_starts(self, year):
        with pytest.raises(IntegrityError):
            Semester.objects.create(
                academic_year=year,
                label="broken",
                start_date=date(2026, 12, 18),
                end_date=date(2026, 9, 7),
            )

    def test_semester_label_is_unique_within_a_year(self, semester):
        with pytest.raises(IntegrityError):
            Semester.objects.create(
                academic_year=semester.academic_year,
                label="Semester I",
                start_date=date(2027, 1, 11),
                end_date=date(2027, 4, 23),
            )


class TestAcademicCalendarService:
    def test_no_current_period_on_an_unseeded_database(self, db):
        assert current_academic_year() is None
        assert current_semester() is None

    def test_set_current_semester_flags_it_and_its_year(self, semester):
        set_current_semester(semester)
        assert current_semester() == semester
        assert current_academic_year() == semester.academic_year

    def test_switching_clears_the_previous_current_semester(self, semester):
        set_current_semester(semester)
        second = Semester.objects.create(
            academic_year=semester.academic_year,
            label="Semester II",
            start_date=date(2027, 1, 11),
            end_date=date(2027, 4, 23),
        )

        set_current_semester(second)

        semester.refresh_from_db()
        assert semester.is_current is False
        assert current_semester() == second

    def test_switching_year_clears_the_previous_current_year(self, semester):
        set_current_semester(semester)
        next_year = AcademicYear.objects.create(
            label="2027/28", start_date=date(2027, 9, 1), end_date=date(2028, 8, 31)
        )
        next_semester = Semester.objects.create(
            academic_year=next_year,
            label="Semester I",
            start_date=date(2027, 9, 6),
            end_date=date(2027, 12, 17),
        )

        set_current_semester(next_semester)

        semester.academic_year.refresh_from_db()
        assert semester.academic_year.is_current is False
        assert current_academic_year() == next_year

    def test_set_current_semester_is_idempotent(self, semester):
        set_current_semester(semester)
        set_current_semester(semester)
        assert Semester.objects.filter(is_current=True).count() == 1


class TestAcademicContext:
    def test_labels_match_the_screenshot_on_seeded_data(self, semester):
        set_current_semester(semester)
        context = academic_context()
        assert context.academic_year_label == "Academic Year 2026/27"
        assert context.semester_label == "Semester I · Registrar's Office"

    def test_identity_comes_from_the_policy(self, db):
        context = academic_context()
        assert context.institution_name == "Northbridge University"
        # Stored in real case; the wordmark's capitals come from CSS.
        assert context.institution_short_name == "Northbridge"
        assert context.registry_label == "University Registry"

    def test_unseeded_database_yields_a_dash_not_an_error(self, db):
        context = academic_context()
        assert context.academic_year_label == UNSET_LABEL
        assert context.semester_label == UNSET_LABEL
