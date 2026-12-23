"""Demo data matching the screenshots.

Seed data lives in a management command, never in a migration (AGENTS.md
section 8), so a reviewer can re-run it, read it, and change it without
rewriting history.

The command is idempotent: every row goes through `get_or_create` (or, for
the session series, a generator whose unique constraint makes a second run a
no-op), and the summary distinguishes what it created from what was already
there. Later build-order steps extend this same command rather than adding
parallel ones.

The semester window is anchored to today rather than hard-coded. A fixed
Sep–Dec 2026 window has already elapsed, so every seeded session would read
"Completed" and the screenshot's "Upcoming" chip would be unreachable on a
fresh database. Nothing is faked by anchoring it: the chips become reachable
because the sessions genuinely are past, current and future.

Scale is demo-sized on purpose (design doc decision 9). Named records match the
screenshots exactly; headline magnitudes do not, and that is an accepted
deviation, not a defect to fix by inventing rows.

Build-order step 6 added the attendance history. Every rate, chip and meter in
the application is counted from those rows, so a seeded database shows the
real screens rather than a page of em dashes.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from typing import Any

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.academics.models import (
    AcademicYear,
    Course,
    Department,
    Enrollment,
    Programme,
    Semester,
)
from apps.attendance.models import AttendanceRecord, AttendanceWarning, RegisterSaveAudit
from apps.faces.models import FaceConsent
from apps.policy.models import SystemPolicy
from apps.reports.models import GeneratedReport
from apps.students.models import Student
from core.services import exports, report_builder
from core.services import warnings as warning_service
from core.services.academic_calendar import set_current_semester
from core.services.session_planner import generate_sessions

from ._attendance_seed import audit_for, elapsed_sessions, records_for_session
from ._course_seed import COURSES, roster_for
from ._student_seed import student_intake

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

#: The labels are fixed -- tests and the shell footer assert them. The dates
#: are computed in `semester_window()` so the demo always has past, current
#: and future sessions.
SEMESTER_LABEL = "Semester I"
WEEKS_ALREADY_TAUGHT = 10
WEEKS_STILL_TO_TEACH = 6

#: How many of the worst candidates get a seeded warning. Enough that the
#: warnings screen shows issued stages, few enough that it also shows the
#: amber Monitor rows nobody has acted on yet.
SEEDED_WARNINGS = 4

#: The student whose face consent is seeded as recorded, so the profile
#: tab's green chip is reachable on a fresh database. Joyce Muthoni is the
#: student `faceConsent.png` itself shows. No template is seeded with it --
#: see `_seed_face_consent`.
CONSENTED_STUDENT_ID = "STU-2023-0148"

#: The two rows UI_Design/reports.png shows in the Recent panel: one
#: university-wide monthly PDF, one single-course XLSX.
SEEDED_REPORTS: tuple[tuple[str, str, str], ...] = (
    ("MONTH", "PDF", ""),
    ("MONTH", "XLSX", "CSC 214"),
)


def semester_window(today: date) -> tuple[date, date]:
    """The semester runs from a Monday ten weeks back to a Friday six ahead."""
    monday = today - timedelta(days=today.weekday() + WEEKS_ALREADY_TAUGHT * 7)
    friday = today + timedelta(days=(4 - today.weekday()) + WEEKS_STILL_TO_TEACH * 7)
    return monday, friday


#: Staff IDs and emails are transcribed from lecturers.png and settings.png.
#: `must_change_password` defaults to False; one lecturer sets it so every
#: account chip the directory can show has a row behind it.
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
        "phone": "+254 712 987 654",
        "role": "LECTURER",
        "department_code": "CI",
    },
    {
        "email": "w.njoroge@northbridge.ac.ke",
        "full_name": "Wanjiku Njoroge",
        "staff_id": "LEC-0112",
        "phone": "+254 713 220 884",
        "role": "LECTURER",
        "department_code": "EDU",
    },
    {
        "email": "p.achieng@northbridge.ac.ke",
        "full_name": "Peter Achieng",
        "title": "Prof.",
        "staff_id": "LEC-0034",
        "phone": "+254 714 551 307",
        "role": "LECTURER",
        "department_code": "BUS",
    },
    {
        # The one seeded account that has not chosen its own password, so the
        # directory's amber "Pending reset" chip is reachable on a fresh
        # database rather than being a state nothing can reach.
        "email": "g.otieno@northbridge.ac.ke",
        "full_name": "Grace Otieno",
        "staff_id": "LEC-0145",
        "phone": "+254 715 609 142",
        "role": "LECTURER",
        "department_code": "LAW",
        "must_change_password": True,
    },
    {
        "email": "s.kamau@northbridge.ac.ke",
        "full_name": "Sarah Kamau",
        "staff_id": "FAC-0007",
        "phone": "+254 716 884 210",
        "role": "FACULTY_COORDINATOR",
        "department_code": "CI",
    },
    {
        "email": "j.barasa@northbridge.ac.ke",
        "full_name": "Joseph Barasa",
        "staff_id": "TTO-0003",
        "phone": "+254 717 338 095",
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
        programmes = self._seed_programmes(tally, departments)
        semester = self._seed_calendar(tally)
        self._seed_policy(tally)
        self._seed_staff(tally, departments, password)
        self._seed_students(tally, programmes)
        self._seed_courses(tally, semester)
        self._seed_attendance(tally)
        self._seed_warnings(tally)
        self._seed_reports(tally)
        self._seed_face_consent(tally)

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

    def _seed_programmes(
        self, tally: SeedTally, departments: dict[str, Department]
    ) -> dict[str, Programme]:
        programmes: dict[str, Programme] = {}
        for name, code, department_code in PROGRAMMES:
            programme, created = Programme.objects.get_or_create(
                code=code,
                defaults={"name": name, "department": departments[department_code]},
            )
            tally.record("programmes", created)
            programmes[code] = programme
        return programmes

    def _seed_calendar(self, tally: SeedTally) -> Semester:
        label, start, end = ACADEMIC_YEAR
        year, created = AcademicYear.objects.get_or_create(
            label=label, defaults={"start_date": start, "end_date": end}
        )
        tally.record("academic years", created)

        today = timezone.localdate()
        semester_start, semester_end = semester_window(today)
        semester, created = Semester.objects.get_or_create(
            academic_year=year,
            label=SEMESTER_LABEL,
            defaults={"start_date": semester_start, "end_date": semester_end},
        )
        tally.record("semesters", created)

        # A semester seeded earlier can have elapsed since. Re-anchoring it
        # once keeps the demo honest -- "Upcoming" is unreachable in a window
        # that is wholly in the past -- and is still idempotent, because the
        # re-anchored window has not elapsed when the command next runs.
        if not created and semester.end_date < today:
            semester.start_date = min(semester.start_date, semester_start)
            semester.end_date = semester_end
            semester.save(update_fields=["start_date", "end_date"])
            logger.info("Semester window re-anchored to %s - %s", semester.start_date, semester_end)
            self.stdout.write(
                f"Semester window re-anchored to {semester.start_date} - {semester_end}; "
                "the previous window had already elapsed."
            )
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

    def _seed_students(self, tally: SeedTally, programmes: dict[str, Programme]) -> None:
        """Load the demo intake (build-order step 3).

        `created_at` is `auto_now_add`, so the registration date the profile
        screenshot shows cannot be passed to `create()`. It is written with a
        queryset update straight afterwards, which bypasses the field's
        auto-stamping without touching the model definition.
        """
        for spec in student_intake():
            programme = programmes[spec.programme_code]
            student, created = Student.objects.get_or_create(
                student_id=spec.student_id,
                defaults={
                    "registration_number": spec.registration_number,
                    "full_name": spec.full_name,
                    "programme": programme,
                    "department": programme.department,
                    "year_of_study": spec.year_of_study,
                    "phone": spec.phone,
                    "email": spec.email,
                },
            )
            if created and spec.registered_on is not None:
                Student.objects.filter(pk=student.pk).update(
                    created_at=timezone.make_aware(datetime.combine(spec.registered_on, time(9, 0)))
                )
            tally.record("students", created)

    def _seed_courses(self, tally: SeedTally, semester: Semester) -> None:
        """The six demo course units, their session series and their rosters.

        `department` is not passed: `Course.save()` derives it from the
        assigned lecturer, exactly as the create form does.
        """
        User = get_user_model()
        lecturers = {staff.staff_id: staff for staff in User.objects.filter(role="LECTURER")}
        student_ids = list(Student.objects.values_list("student_id", flat=True))
        students = {student.student_id: student for student in Student.objects.all()}

        for spec in COURSES:
            lecturer = lecturers[spec.lecturer_staff_id]
            course, created = Course.objects.get_or_create(
                code=spec.code,
                defaults={
                    "title": spec.title,
                    "lecturer": lecturer,
                    "department": lecturer.department,
                    "semester": semester,
                    "venue": spec.venue,
                    "weekday": spec.weekday,
                    "start_time": spec.start_time,
                    "end_time": spec.end_time,
                    "expected_enrollment": spec.expected_enrollment,
                },
            )
            tally.record("courses", created)
            self._seed_sessions(tally, course)
            self._seed_enrolment(tally, course, spec, student_ids, students)

    def _seed_sessions(self, tally: SeedTally, course: Course) -> None:
        """One session a week to the semester end. A second run adds none."""
        before = course.sessions.count()
        created = generate_sessions(course)
        for _ in range(created):
            tally.record("class sessions", True)
        for _ in range(before):
            tally.record("class sessions", False)

    def _seed_enrolment(
        self,
        tally: SeedTally,
        course: Course,
        spec: Any,
        student_ids: list[str],
        students: dict[str, Student],
    ) -> None:
        for student_id in roster_for(spec, student_ids):
            _, created = Enrollment.objects.get_or_create(
                course=course,
                student=students[student_id],
            )
            tally.record("enrolments", created)

    def _seed_attendance(self, tally: SeedTally) -> None:
        """A term's attendance behind every rate, chip and meter (step 6).

        Idempotent by session: a session that already has records is left
        exactly as it is, so a second run neither duplicates a register nor
        rewrites one a reviewer has edited by hand.

        Each seeded register also writes the `RegisterSaveAudit` row its save
        would have written, so the audit screen is not empty on a fresh
        database.
        """
        policy = SystemPolicy.load()
        today = timezone.localdate()
        audits: list[RegisterSaveAudit] = []

        for course in Course.objects.select_related("lecturer").filter(is_active=True):
            roster = list(
                Student.objects.filter(enrollments__course=course)
                .distinct()
                .order_by("full_name", "student_id")
            )
            if not roster:
                continue

            already = set(
                AttendanceRecord.objects.filter(session__course=course)
                .values_list("session_id", flat=True)
                .distinct()
            )

            for session in elapsed_sessions(course, today):
                if session.pk in already:
                    tally.record("attendance", False)
                    continue
                records = records_for_session(session, roster, policy, course.lecturer)
                AttendanceRecord.objects.bulk_create(records)
                audits.append(audit_for(session, records, course.lecturer))
                tally.record("attendance", True)

        if audits:
            RegisterSaveAudit.objects.bulk_create(audits)
            for _ in audits:
                tally.record("register saves", True)

    def _seed_face_consent(self, tally: SeedTally) -> None:
        """One consented student and one without, so both chips are reachable.

        **No face data is seeded, and none can be.** A `FaceTemplate` is a
        derived patch of a real person's face; there is no honest way to
        invent one, and committing a portrait to produce one would be the
        exact thing AGENTS.md section 12.3 forbids. What is seeded is the
        consent row alone, so the profile tab shows a recorded consent
        awaiting enrolment beside a student with nothing recorded at all.
        Capturing samples needs a camera and a real person, which is what
        the manual test steps are for.
        """
        actor = get_user_model().objects.filter(role="ADMIN").order_by("staff_id").first()
        if actor is None:
            return

        consented = Student.objects.filter(student_id=CONSENTED_STUDENT_ID).first()
        if consented is None:
            consented = (
                Student.objects.filter(status=Student.Status.ACTIVE).order_by("student_id").first()
            )
        if consented is None:
            return

        _, created = FaceConsent.objects.get_or_create(
            student=consented,
            defaults={
                "explained_confirmed": True,
                "granted_at": timezone.now(),
                "granted_by": actor,
            },
        )
        tally.record("face consents", created)

    def _seed_warnings(self, tally: SeedTally) -> None:
        """A few open warnings, so the warnings screen is not empty (step 7).

        Deliberately partial: only the worst few candidates get a warning, so
        the screen shows both states the screenshot shows — rows with an
        issued stage, and amber Monitor rows that have not been acted on yet.
        Each row goes through `issue_warning`, the same service the screen
        calls, so the seeded snapshot is produced exactly as a real one is.
        """
        if AttendanceWarning.objects.exists():
            tally.record("warnings", False)
            return

        issuer = get_user_model().objects.filter(role="ADMIN").order_by("staff_id").first()
        if issuer is None:
            return

        policy = SystemPolicy.load()
        candidates = warning_service.candidate_rows(
            Student.objects.filter(status=Student.Status.ACTIVE).select_related(
                "programme", "department"
            ),
            policy,
        )
        for row in candidates[:SEEDED_WARNINGS]:
            try:
                warning_service.issue_warning(row.student, issuer, policy)
            except warning_service.WarningNotWarranted:
                continue
            tally.record("warnings", True)

    def _seed_reports(self, tally: SeedTally) -> None:
        """Two generated reports, so the Recent panel and the archive are not empty.

        Generated through the real builder and the real renderers, not faked:
        a seeded row whose file did not exist would make the archive claim
        something the download view could not deliver. The two match the
        shapes `UI_Design/reports.png` lists -- a university-wide monthly PDF
        and a single-course XLSX.
        """
        if GeneratedReport.objects.exists():
            tally.record("reports", False)
            return

        actor = get_user_model().objects.filter(role="ADMIN").order_by("staff_id").first()
        if actor is None:
            return

        policy = SystemPolicy.load()
        period = report_builder.resolve_period("MONTH", timezone.localdate())
        students = Student.objects.filter(status=Student.Status.ACTIVE)

        for period_key, file_format, course_code in SEEDED_REPORTS:
            course = Course.objects.filter(code=course_code).first() if course_code else None
            courses, scoped_students = report_builder.narrow(
                Course.objects.filter(is_active=True),
                students,
                department=None,
                course=course,
            )
            scope = report_builder.scope_for(
                period=period,
                department=None,
                course=course,
                student=None,
                own_scoped=False,
                actor=actor,
            )
            data = report_builder.build(
                report_type=report_builder.COURSE if course else period.report_type,
                period=report_builder.resolve_period(period_key, timezone.localdate()),
                courses=courses,
                students=scoped_students,
                scope_label=scope["label"],
                scope=scope,
                institution=policy.institution_name,
                generated_by=exports.generated_by_label(actor),
                generated_at=timezone.localtime(),
                policy=policy,
            )
            GeneratedReport.objects.record(data=data, actor=actor, file_format=file_format)
            tally.record("reports", True)
