"""Demo data matching the screenshots.

Seed data lives in a management command, never in a migration (AGENTS.md
section 8), so a reviewer can re-run it, read it, and change it without
rewriting history.

The command is idempotent: every row goes through `get_or_create`, and the
summary distinguishes what it created from what was already there. Later
build-order steps extend this same command — students at step 3, courses and
sessions at step 5 — rather than adding parallel ones.

Scale is demo-sized on purpose (design doc decision 9). Named records match the
screenshots exactly; headline magnitudes do not, and that is an accepted
deviation, not a defect to fix by inventing rows.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.academics.models import AcademicYear, Department, Programme, Semester
from apps.policy.models import SystemPolicy
from core.services.academic_calendar import set_current_semester

logger = logging.getLogger(__name__)

#: Overridable so a reviewer can pick their own; never a committed secret.
DEV_PASSWORD_ENV_VAR = "SEED_DEMO_PASSWORD"
DEFAULT_DEV_PASSWORD = "Reg1stry-Demo-2026"

DEPARTMENTS: list[tuple[str, str]] = [
    ("Computing & Informatics", "CI"),
    ("Education", "EDU"),
    ("Business Studies", "BUS"),
    ("Law", "LAW"),
]

PROGRAMMES: list[tuple[str, str, str]] = [
    ("BSc Computer Science", "BSC-CS", "CI"),
    ("BSc Information Technology", "BSC-IT", "CI"),
    ("BA Education", "BA-EDU", "EDU"),
    ("BCom Accounting", "BCOM-ACC", "BUS"),
    ("LLB Law", "LLB", "LAW"),
]

ACADEMIC_YEAR = ("2026/27", date(2026, 9, 1), date(2027, 8, 31))
SEMESTER = ("Semester I", date(2026, 9, 7), date(2026, 12, 18))

#: Staff IDs and emails are transcribed from lecturers.png and settings.png.
STAFF: list[dict[str, Any]] = [
    {
        "email": "amina.mwangi@northbridge.ac.ke",
        "full_name": "Amina Mwangi",
        "staff_id": "ADM-0012",
        "role": "ADMIN",
        "phone": "+254 700 123 456",
        "department_code": None,
    },
    {
        "email": "e.mwangi@northbridge.ac.ke",
        "full_name": "Elias Mwangi",
        "title": "Dr.",
        "staff_id": "LEC-0086",
        "role": "LECTURER",
        "department_code": "CI",
    },
    {
        "email": "w.njoroge@northbridge.ac.ke",
        "full_name": "Wanjiku Njoroge",
        "staff_id": "LEC-0112",
        "role": "LECTURER",
        "department_code": "EDU",
    },
    {
        "email": "p.achieng@northbridge.ac.ke",
        "full_name": "Peter Achieng",
        "title": "Prof.",
        "staff_id": "LEC-0034",
        "role": "LECTURER",
        "department_code": "BUS",
    },
    {
        "email": "g.otieno@northbridge.ac.ke",
        "full_name": "Grace Otieno",
        "staff_id": "LEC-0145",
        "role": "LECTURER",
        "department_code": "LAW",
    },
    {
        "email": "s.kamau@northbridge.ac.ke",
        "full_name": "Sarah Kamau",
        "staff_id": "FAC-0007",
        "role": "FACULTY_COORDINATOR",
        "department_code": "CI",
    },
    {
        "email": "j.barasa@northbridge.ac.ke",
        "full_name": "Joseph Barasa",
        "staff_id": "TTO-0003",
        "role": "TIMETABLE_OFFICER",
        "department_code": None,
    },
]


@dataclass
class SeedTally:
    """What the run created versus found, so a second run is visibly a no-op."""

    created: dict[str, int] = field(default_factory=dict)
    found: dict[str, int] = field(default_factory=dict)

    def record(self, label: str, was_created: bool) -> None:
        bucket = self.created if was_created else self.found
        bucket[label] = bucket.get(label, 0) + 1

    def lines(self) -> list[str]:
        labels = sorted(set(self.created) | set(self.found))
        return [
            f"  {label:<16} created {self.created.get(label, 0):>3}"
            f"   found {self.found.get(label, 0):>3}"
            for label in labels
        ]


class Command(BaseCommand):
    help = "Load demo reference data and staff accounts matching the screenshots."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument(
            "--password",
            dest="password",
            default=None,
            help=(
                "Password for the seeded staff accounts. Defaults to the "
                f"{DEV_PASSWORD_ENV_VAR} environment variable."
            ),
        )

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        password = (
            options.get("password") or os.environ.get(DEV_PASSWORD_ENV_VAR) or DEFAULT_DEV_PASSWORD
        )
        tally = SeedTally()

        self.stdout.write("Seeding demo data...")

        departments = self._seed_departments(tally)
        self._seed_programmes(tally, departments)
        semester = self._seed_calendar(tally)
        self._seed_policy(tally)
        self._seed_staff(tally, departments, password)

        set_current_semester(semester)

        self.stdout.write("")
        for line in tally.lines():
            self.stdout.write(line)
        self.stdout.write("")
        # Plain hyphen, not the UI's middot: the Windows console codepage
        # mangles it and this line is meant to be read in the terminal.
        self.stdout.write(
            self.style.SUCCESS(f"Current period: {semester.label} - {semester.academic_year.label}")
        )
        self.stdout.write(f"Sign in with any seeded email. Password: {password}")
        logger.info("seed_demo completed: %s created, %s found", tally.created, tally.found)

    def _seed_departments(self, tally: SeedTally) -> dict[str, Department]:
        departments: dict[str, Department] = {}
        for name, code in DEPARTMENTS:
            department, created = Department.objects.get_or_create(
                code=code, defaults={"name": name}
            )
            tally.record("departments", created)
            departments[code] = department
        return departments

    def _seed_programmes(self, tally: SeedTally, departments: dict[str, Department]) -> None:
        for name, code, department_code in PROGRAMMES:
            _, created = Programme.objects.get_or_create(
                code=code,
                defaults={"name": name, "department": departments[department_code]},
            )
            tally.record("programmes", created)

    def _seed_calendar(self, tally: SeedTally) -> Semester:
        label, start, end = ACADEMIC_YEAR
        year, created = AcademicYear.objects.get_or_create(
            label=label, defaults={"start_date": start, "end_date": end}
        )
        tally.record("academic years", created)

        semester_label, semester_start, semester_end = SEMESTER
        semester, created = Semester.objects.get_or_create(
            academic_year=year,
            label=semester_label,
            defaults={"start_date": semester_start, "end_date": semester_end},
        )
        tally.record("semesters", created)
        return semester

    def _seed_policy(self, tally: SeedTally) -> None:
        existed = SystemPolicy.objects.exists()
        SystemPolicy.load()
        tally.record("system policy", not existed)

    def _seed_staff(
        self,
        tally: SeedTally,
        departments: dict[str, Department],
        password: str,
    ) -> None:
        User = get_user_model()
        for entry in STAFF:
            spec = dict(entry)
            department_code = spec.pop("department_code")
            email = spec.pop("email")

            staff, created = User.objects.get_or_create(
                email=email,
                defaults={
                    **spec,
                    "department": departments[department_code] if department_code else None,
                },
            )
            if created:
                staff.set_password(password)
                if staff.role == "ADMIN":
                    staff.is_staff = True
                    staff.is_superuser = True
                staff.save()
            tally.record("staff", created)
