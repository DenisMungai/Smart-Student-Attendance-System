"""The 19 surfaces, built once and shared by the structural passes.

The 18 screenshots in `UI_Design/`, plus the face enrollment capture screen
that AGENTS.md section 9.8 lists as an added surface. Build-order step 10's
accessibility and responsive passes check every one of them, so the list is
written out here rather than in each test module -- a surface that is not in
this tuple is a surface neither pass sees.

`build_surfaces` returns `(name, screenshot, url)` for each, with just enough
seeded data behind each URL for the screen to render its real content rather
than an empty state.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from django.urls import reverse
from django.utils import timezone

from apps.academics.models import ClassSession
from apps.attendance.models import AttendanceRecord
from apps.faces.models import FaceConsent
from apps.reports.models import GeneratedReport


@dataclass(frozen=True)
class Surface:
    """One screen the two passes check."""

    name: str
    screenshot: str
    url: str
    #: False for the sign-in screen, which is reached signed out and renders
    #: the login composition rather than the shell.
    in_shell: bool = True


def build_surfaces(client, admin, student, course, roster) -> tuple[Surface, ...]:
    """Seed what each screen needs, then address all 19 of them.

    `client` is signed in as `admin`: the report is generated through the
    reports screen rather than written straight into the table, because a
    row whose payload no real generation produced would give the preview a
    document the application cannot actually make.
    """
    session = _session_with_records(course, roster, admin)
    _record_consent(student, admin)
    report = _generated_report(client)

    return (
        Surface("Sign in", "login.png", reverse("login"), in_shell=False),
        Surface("Overview", "dashboard.png", reverse("overview")),
        Surface("Students directory", "students.png", reverse("students")),
        Surface("Register student", "register.png", reverse("student_register")),
        Surface(
            "Student profile",
            "studentProfile.png",
            reverse("student_profile", args=[student.student_id]),
        ),
        Surface("Lecturers directory", "lecturers.png", reverse("lecturers")),
        Surface("Add lecturer", "lecturerRegister.png", reverse("lecturer_add")),
        Surface(
            "Lecturer profile",
            "lecturerProfile.png",
            reverse("lecturer_profile", args=[course.lecturer.staff_id]),
        ),
        Surface("Courses & classes", "courses.png", reverse("courses")),
        Surface("Create course", "courseCreate.png", reverse("course_add")),
        Surface(
            "Attendance register",
            "attendance.png",
            f"{reverse('attendance')}?session={session.pk}",
        ),
        Surface("Attendance analysis", "analytics.png", reverse("analysis")),
        Surface("Attendance warnings", "warnings.png", reverse("warnings")),
        Surface("Reports centre", "reports.png", reverse("reports")),
        Surface(
            "Report preview",
            "reportPreview.png",
            reverse("report_preview", args=[report.pk]),
        ),
        Surface("Face verification desk", "facial.png", reverse("faces")),
        Surface(
            "Face consent",
            "faceConsent.png",
            reverse("face_consent", args=[student.student_id]),
        ),
        Surface(
            "Face enrollment capture",
            "(added surface, AGENTS.md 9.8)",
            reverse("face_capture", args=[student.student_id]),
        ),
        Surface("Settings", "settings.png", reverse("settings")),
    )


def _session_with_records(course, roster, admin) -> ClassSession:
    """Yesterday's session, fully marked, so the register has rows to show."""
    session = ClassSession.objects.create(
        course=course,
        session_date=timezone.localdate() - dt.timedelta(days=1),
        start_time=dt.time(10, 0),
        end_time=dt.time(12, 0),
        venue=course.venue,
    )
    statuses = (
        AttendanceRecord.Status.PRESENT,
        AttendanceRecord.Status.LATE,
        AttendanceRecord.Status.EXCUSED,
        AttendanceRecord.Status.ABSENT,
    )
    for student, status in zip(roster, statuses, strict=False):
        AttendanceRecord.objects.create(
            session=session, student=student, status=status, marked_by=admin
        )
    return session


def _record_consent(student, admin) -> FaceConsent:
    """Capture refuses itself without consent, and refusing is correct."""
    return FaceConsent.objects.create(student=student, granted_by=admin, explained_confirmed=True)


def _generated_report(client) -> GeneratedReport:
    """Generate one through the screen, then drain its success banner.

    A Django message survives until it is rendered, so leaving it would put
    the generation banner on whichever surface happened to be fetched next.
    """
    response = client.post(
        reverse("reports"),
        {
            "report_type": GeneratedReport.Type.MONTHLY,
            "period": "MONTH",
            "format": GeneratedReport.Format.PDF,
        },
    )
    assert response.status_code == 302, response.content.decode()[:2000]
    client.get(response.headers["Location"])
    report = GeneratedReport.objects.order_by("-pk").first()
    assert report is not None
    return report
