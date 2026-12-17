"""Which academic period the application is currently operating in.

Every screen's figures are scoped to a semester, so "which semester is current"
is asked constantly and must have exactly one answer. The database enforces
that there is at most one current row (see `academics.models`); this module is
how the rest of the application asks.

Services never touch request objects (AGENTS.md section 6), so nothing here
imports from `django.http`.
"""

from __future__ import annotations

from dataclasses import dataclass

from django.db import transaction

from apps.academics.models import AcademicYear, Semester
from apps.policy.models import SystemPolicy

#: Shown where a label is expected but no period has been set up yet.
UNSET_LABEL = "—"


@dataclass(frozen=True)
class AcademicContext:
    """The identity and period strings the shell renders on every page."""

    institution_name: str
    institution_short_name: str
    registry_label: str
    academic_year_label: str
    semester_label: str


def current_academic_year() -> AcademicYear | None:
    """The year flagged current, or None on a database that has no reference data."""
    return AcademicYear.objects.filter(is_current=True).first()


def current_semester() -> Semester | None:
    """The semester flagged current, or None before any has been set up."""
    return Semester.objects.select_related("academic_year").filter(is_current=True).first()


@transaction.atomic
def set_current_semester(semester: Semester) -> None:
    """Make `semester` the current one, and its year the current year.

    Clearing the old flags first matters: the partial unique index refuses a
    second current row, so setting the new flag before clearing the old one
    would fail. Both happen in one transaction so the application is never
    briefly without a current period.
    """
    Semester.objects.filter(is_current=True).exclude(pk=semester.pk).update(is_current=False)
    AcademicYear.objects.filter(is_current=True).exclude(pk=semester.academic_year_id).update(
        is_current=False
    )

    Semester.objects.filter(pk=semester.pk).update(is_current=True)
    AcademicYear.objects.filter(pk=semester.academic_year_id).update(is_current=True)

    semester.is_current = True
    semester.academic_year.is_current = True


def academic_context() -> AcademicContext:
    """Identity and period for the shell.

    Called on every authenticated page render, including on a migrated but
    unseeded database, so a missing year or semester yields a dash rather than
    an exception. The shell must render before reference data exists.
    """
    policy = SystemPolicy.load()
    year = current_academic_year()
    semester = current_semester()

    return AcademicContext(
        institution_name=policy.institution_name,
        institution_short_name=policy.short_name,
        registry_label=policy.registry_label,
        academic_year_label=year.display_label if year else UNSET_LABEL,
        semester_label=f"{semester.label} · Registrar's Office" if semester else UNSET_LABEL,
    )
