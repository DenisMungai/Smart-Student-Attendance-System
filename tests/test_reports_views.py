"""The three reports screens, every matrix cell, and the flows they drive.

Design doc decision 6 gives `reports` to ADMIN, FACULTY_COORDINATOR and
LECTURER (own-scoped), and withholds it from TIMETABLE_OFFICER. Every one of
those four cells is asserted below, on every route, and so is the second
layer: a lecturer's report covers only their own courses, and another
lecturer's archived report is a 404 rather than a 403, because it does not
exist inside their queryset at all.
"""

from __future__ import annotations

import datetime as dt
import io

import pytest
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from apps.academics.models import ClassSession, Enrollment
from apps.attendance.models import AttendanceRecord
from apps.reports.models import GeneratedReport
from core.services import report_builder

Status = AttendanceRecord.Status
Format = GeneratedReport.Format

#: Every route the reports app answers on that takes no primary key.
LIST_ROUTES = ("reports", "report_archive")


def body_of(response) -> str:
    return response.content.decode()


def document_of(response) -> str:
    """Just the report document out of the preview page.

    The surrounding page carries a fresh CSRF token on every render, so
    comparing two whole pages would compare the token. What this step is
    about is whether the *document* moved.
    """
    body = body_of(response)
    opening = body.index('<article class="report-document">')
    return body[opening : body.index("</article>", opening)]


def session_on(course, day: dt.date) -> ClassSession:
    return ClassSession.objects.create(
        course=course,
        session_date=day,
        start_time=dt.time(10, 0),
        end_time=dt.time(12, 0),
        venue=course.venue,
    )


@pytest.fixture
def history(course, roster, admin_staff):
    """Sessions inside the current month, with every status represented.

    The days are the month's first and today, de-duplicated: on the first of
    a month those are the same day, and a session is unique per course and
    date. The tests below assert on what the report says, never on how many
    sessions produced it, so one day or two makes no difference to them.
    """
    today = timezone.localdate()
    days = sorted({today.replace(day=1), today})
    sessions = [session_on(course, day) for day in days]
    statuses = (Status.PRESENT, Status.LATE, Status.EXCUSED, Status.ABSENT)
    for student, status in zip(roster, statuses, strict=True):
        for session in sessions:
            AttendanceRecord.objects.create(
                session=session, student=student, status=status, marked_by=admin_staff
            )
    return sessions


def post_generate(client, **overrides):
    """Post a Generate exactly as a report card's form does."""
    payload = {
        "report_type": GeneratedReport.Type.MONTHLY,
        "period": "MONTH",
        "format": Format.PDF,
    }
    payload.update(overrides)
    return client.post(reverse("reports"), payload)


def generate(client, **overrides) -> GeneratedReport:
    """Generate, then read the preview so the success banner is consumed.

    Draining matters: a Django message survives until it is rendered, so a
    test that generated twice and then looked at a list screen would find
    both report names in the banners rather than in the table.
    """
    response = post_generate(client, **overrides)
    assert response.status_code == 302, body_of(response)[:2000]
    client.get(response.headers["Location"])
    return GeneratedReport.objects.order_by("-pk").first()


# --- The permission matrix, cell by cell ------------------------------------


@pytest.mark.parametrize("role", ["ADMIN", "FACULTY_COORDINATOR"])
@pytest.mark.parametrize("route", LIST_ROUTES)
@pytest.mark.django_db
def test_the_two_unscoped_roles_reach_both_screens(
    client, staff_factory, current_period, role, route
):
    client.force_login(staff_factory(role=role))

    assert client.get(reverse(route)).status_code == 200


@pytest.mark.parametrize("route", LIST_ROUTES)
@pytest.mark.django_db
def test_a_lecturer_reaches_both_screens(client, lecturer, course, roster, route):
    client.force_login(lecturer)

    assert client.get(reverse(route)).status_code == 200


@pytest.mark.parametrize("route", LIST_ROUTES)
@pytest.mark.django_db
def test_a_timetable_officer_is_refused(client, staff_factory, current_period, route):
    client.force_login(staff_factory(role="TIMETABLE_OFFICER"))

    assert client.get(reverse(route)).status_code == 403


@pytest.mark.django_db
def test_the_refusal_explains_itself(client, staff_factory, current_period):
    client.force_login(staff_factory(role="TIMETABLE_OFFICER"))

    body = body_of(client.get(reverse("reports")))

    assert "Reports" in body
    assert "Registry Administrator" in body
    assert "Timetable Officer" in body


@pytest.mark.django_db
def test_a_timetable_officer_cannot_generate_by_posting(
    client, staff_factory, course, roster, history
):
    client.force_login(staff_factory(role="TIMETABLE_OFFICER"))

    response = client.post(
        reverse("reports"),
        {"report_type": GeneratedReport.Type.MONTHLY, "period": "MONTH", "format": Format.PDF},
    )

    assert response.status_code == 403
    assert GeneratedReport.objects.count() == 0


@pytest.mark.parametrize("route", LIST_ROUTES)
@pytest.mark.django_db
def test_signing_in_is_required(client, current_period, route):
    response = client.get(reverse(route))

    assert response.status_code == 302
    assert reverse("login") in response.headers["Location"]


# --- The reports centre -----------------------------------------------------


@pytest.mark.django_db
def test_the_screen_matches_the_screenshots_header_and_cards(
    client, admin_staff, course, roster, history
):
    client.force_login(admin_staff)

    body = body_of(client.get(reverse("reports")))

    assert "REPORTING CENTRE" in body
    assert "Attendance reports" in body
    assert "Generate official records for review, faculty meetings and student support" in body
    assert "Course attendance report" in body
    assert "Individual student record" in body
    assert "Recent generated reports" in body
    assert "View archive" in body


@pytest.mark.django_db
def test_the_removed_controls_are_absent(client, admin_staff, course, roster):
    """AGENTS.md section 9.8: neither has behaviour, so neither is drawn."""
    client.force_login(admin_staff)

    body = body_of(client.get(reverse("reports")))

    assert "Create custom report" not in body
    assert "Schedule report" not in body


@pytest.mark.parametrize(
    "period,expected",
    [
        ("TODAY", "Daily attendance report"),
        ("WEEK", "Weekly attendance report"),
        ("MONTH", "Monthly attendance report"),
    ],
)
@pytest.mark.django_db
def test_the_first_card_follows_the_period_filter(
    client, admin_staff, course, roster, period, expected
):
    """Decision D1: the period selector resolves the first card's identity."""
    client.force_login(admin_staff)

    body = body_of(client.get(reverse("reports"), {"period": period}))

    assert expected in body


@pytest.mark.django_db
def test_each_card_offers_all_three_formats(client, admin_staff, course, roster):
    """Decision 15: a real selector, not a button that says PDF and means it."""
    client.force_login(admin_staff)

    body = body_of(client.get(reverse("reports")))

    assert body.count('value="PDF"') >= 3
    assert body.count('value="XLSX"') >= 3
    assert body.count('value="CSV"') >= 3


@pytest.mark.django_db
def test_the_recent_panel_is_empty_before_anything_is_generated(
    client, admin_staff, course, roster
):
    client.force_login(admin_staff)

    body = body_of(client.get(reverse("reports")))

    assert "No report has been generated yet" in body


# --- Generation -------------------------------------------------------------


@pytest.mark.parametrize("file_format", [Format.PDF, Format.XLSX, Format.CSV])
@pytest.mark.django_db
def test_generating_writes_exactly_one_row_with_its_file(
    client, admin_staff, course, roster, history, file_format
):
    client.force_login(admin_staff)

    report = generate(client, format=file_format)

    assert GeneratedReport.objects.count() == 1
    assert report.format == file_format
    assert report.file.name.endswith(file_format.lower())
    assert report.file.size > 0
    assert report.scope["label"] == report_builder.WHOLE_INSTITUTION
    assert report.payload["rows"], "the payload must hold the builder's output"
    assert report.generated_by == admin_staff


@pytest.mark.django_db
def test_the_generated_file_is_not_under_media_root(
    client, admin_staff, course, roster, history, settings
):
    """Decision D5: a report names students, so it is never served as media."""
    client.force_login(admin_staff)

    report = generate(client)
    stored = report.file.storage.path(report.file.name)

    assert str(settings.MEDIA_ROOT) not in stored
    assert str(settings.REPORT_STORAGE_ROOT) in stored


@pytest.mark.django_db
def test_generation_redirects_to_the_preview_with_a_banner(
    client, admin_staff, course, roster, history
):
    client.force_login(admin_staff)

    response = post_generate(client)
    report = GeneratedReport.objects.get()
    body = body_of(client.get(response.headers["Location"]))

    assert response.headers["Location"] == report.get_absolute_url()
    assert "generated as PDF" in body
    assert report.name in body
    assert "ready to download" in body


@pytest.mark.django_db
def test_generation_is_refused_without_a_csrf_token(
    client, admin_staff, course, roster, history, settings
):
    client.force_login(admin_staff)
    enforcing = client.__class__(enforce_csrf_checks=True)
    enforcing.force_login(admin_staff)

    response = enforcing.post(
        reverse("reports"),
        {"report_type": GeneratedReport.Type.MONTHLY, "period": "MONTH", "format": Format.PDF},
    )

    assert response.status_code == 403
    assert GeneratedReport.objects.count() == 0


@pytest.mark.django_db
def test_a_student_report_without_a_student_shows_an_inline_error(
    client, admin_staff, course, roster, history
):
    client.force_login(admin_staff)

    response = client.post(
        reverse("reports"),
        {"report_type": GeneratedReport.Type.STUDENT, "period": "MONTH", "format": Format.PDF},
    )

    assert response.status_code == 200
    assert "Choose the student this record is about" in body_of(response)
    assert GeneratedReport.objects.count() == 0


@pytest.mark.django_db
def test_a_student_report_names_the_student_it_is_about(
    client, admin_staff, course, roster, history
):
    client.force_login(admin_staff)

    report = generate(
        client,
        report_type=GeneratedReport.Type.STUDENT,
        student=str(roster[0].pk),
    )

    assert report.report_type == GeneratedReport.Type.STUDENT
    assert roster[0].full_name in report.name
    assert roster[0].student_id in report.scope["label"]


@pytest.mark.django_db
def test_a_course_report_is_scoped_to_the_chosen_course(
    client, admin_staff, course, course_factory, roster, history
):
    other = course_factory(code="EDU 306", title="Curriculum Studies")
    session_on(other, timezone.localdate())
    client.force_login(admin_staff)

    report = generate(client, report_type=GeneratedReport.Type.COURSE, course=str(course.pk))
    labels = [row[0]["text"] for row in report.payload["rows"]]

    assert report.scope["course"] == course.code
    assert all(label.startswith(course.code) for label in labels)
    assert other.code not in " ".join(labels)


# --- The preview is a snapshot ---------------------------------------------


@pytest.mark.django_db
def test_the_preview_renders_the_stored_payload(client, admin_staff, course, roster, history):
    client.force_login(admin_staff)
    report = generate(client)

    body = body_of(client.get(report.get_absolute_url()))

    assert "GENERATED REPORT" in body
    assert "Official registry report" in body
    assert "PDF preview" in body
    assert report.payload["summary"][0]["value"] in body


@pytest.mark.django_db
def test_saving_a_later_register_does_not_change_an_issued_report(
    client, admin_staff, course, roster, history
):
    """Decision D6: an official record is a snapshot, not a live view."""
    client.force_login(admin_staff)
    report = generate(client)
    before = document_of(client.get(report.get_absolute_url()))

    # Every student in the period is re-marked absent: if the preview were a
    # live view rather than a snapshot, its rate could not survive this.
    AttendanceRecord.objects.filter(session__in=history).update(status=Status.ABSENT)

    after = document_of(client.get(report.get_absolute_url()))

    assert GeneratedReport.objects.get(pk=report.pk).payload == report.payload
    assert before == after
    assert "0%" not in before, "the fixture must not already read as a total absence"


# --- Download and re-export -------------------------------------------------


@pytest.mark.django_db
def test_the_download_streams_the_stored_file(client, admin_staff, course, roster, history):
    client.force_login(admin_staff)
    report = generate(client)

    response = client.get(report.download_url)
    blob = b"".join(response.streaming_content)

    assert response.status_code == 200
    assert response["Content-Type"] == "application/pdf"
    assert "attachment" in response["Content-Disposition"]
    assert blob.startswith(b"%PDF")


@pytest.mark.django_db
def test_a_report_file_is_not_reachable_without_signing_in(
    client, admin_staff, course, roster, history
):
    client.force_login(admin_staff)
    report = generate(client)
    client.logout()

    response = client.get(report.download_url)

    assert response.status_code == 302
    assert reverse("login") in response.headers["Location"]


@pytest.mark.django_db
def test_the_alternate_format_re_renders_from_the_same_payload(
    client, admin_staff, course, roster, history
):
    """Decision D4: an exported XLSX cannot disagree with the PDF beside it."""
    client.force_login(admin_staff)
    report = generate(client)

    response = client.get(reverse("report_export", args=[report.pk, Format.XLSX]))
    sheet = load_workbook(io.BytesIO(response.content)).active
    printed = {str(cell) for row in sheet.values for cell in row if cell is not None}

    assert response.status_code == 200
    assert GeneratedReport.objects.count() == 1, "re-exporting is not a second generation"
    assert report.payload["summary"][0]["value"] in printed or any(
        report.payload["rows"][0][0]["text"] == value for value in printed
    )


@pytest.mark.django_db
def test_an_unknown_export_format_is_a_404(client, admin_staff, course, roster, history):
    client.force_login(admin_staff)
    report = generate(client)

    assert client.get(reverse("report_export", args=[report.pk, "DOCX"])).status_code == 404


# --- The second layer: lecturer scoping -------------------------------------


@pytest.mark.django_db
def test_a_lecturers_report_covers_only_their_own_courses(
    client, lecturer, course, roster, history, staff_factory, course_factory, admin_staff
):
    other_lecturer = staff_factory(role="LECTURER", department=course.department)
    other = course_factory(code="LAW 201", title="Public Law", lecturer=other_lecturer)
    outsider = session_on(other, timezone.localdate())
    AttendanceRecord.objects.create(
        session=outsider, student=roster[0], status=Status.PRESENT, marked_by=admin_staff
    )
    client.force_login(lecturer)

    report = generate(client, report_type=GeneratedReport.Type.COURSE)
    labels = " ".join(row[0]["text"] for row in report.payload["rows"])

    assert course.code in labels
    assert other.code not in labels
    assert report.scope["label"] == f"Courses taught by {lecturer.display_name}"


@pytest.mark.django_db
def test_another_lecturers_archived_report_is_a_404(
    client, lecturer, course, roster, history, staff_factory
):
    client.force_login(lecturer)
    mine = generate(client)
    client.logout()

    stranger = staff_factory(role="LECTURER", department=course.department)
    client.force_login(stranger)

    assert client.get(mine.get_absolute_url()).status_code == 404
    assert client.get(mine.download_url).status_code == 404
    assert client.get(reverse("report_export", args=[mine.pk, Format.CSV])).status_code == 404


@pytest.mark.django_db
def test_a_lecturer_sees_only_their_own_reports_in_the_archive(
    client, lecturer, course, roster, history, admin_staff
):
    client.force_login(admin_staff)
    registry_report = generate(client)
    client.logout()

    client.force_login(lecturer)
    body = body_of(client.get(reverse("report_archive")))

    assert registry_report.name not in body
    assert "You have not generated a report yet" in body_of(client.get(reverse("reports")))


@pytest.mark.django_db
def test_an_administrator_sees_every_report_in_the_archive(
    client, admin_staff, lecturer, course, roster, history
):
    client.force_login(lecturer)
    theirs = generate(client)
    client.logout()

    client.force_login(admin_staff)
    body = body_of(client.get(reverse("report_archive")))

    assert theirs.name in body
    assert lecturer.display_name in body


# --- The archive ------------------------------------------------------------


@pytest.mark.django_db
def test_the_archive_filters_by_format_and_by_type(client, admin_staff, course, roster, history):
    client.force_login(admin_staff)
    as_pdf = generate(client, format=Format.PDF)
    as_csv = generate(client, format=Format.CSV, report_type=GeneratedReport.Type.COURSE)

    only_csv = body_of(client.get(reverse("report_archive"), {"format": Format.CSV}))
    only_monthly = body_of(
        client.get(reverse("report_archive"), {"type": GeneratedReport.Type.MONTHLY})
    )

    assert as_csv.name in only_csv and as_pdf.name not in only_csv
    assert as_pdf.name in only_monthly and as_csv.name not in only_monthly


@pytest.mark.django_db
def test_the_archive_explains_an_empty_filter_result(client, admin_staff, course, roster, history):
    client.force_login(admin_staff)
    generate(client)

    body = body_of(client.get(reverse("report_archive"), {"q": "nothing matches this"}))

    assert "No report matches these filters" in body
    assert "Reset filters" in body


@pytest.mark.django_db
def test_the_archive_lists_a_generated_report_immediately(
    client, admin_staff, course, roster, history
):
    client.force_login(admin_staff)
    report = generate(client)

    body = body_of(client.get(reverse("report_archive")))

    assert report.name in body
    assert report.download_url in body
    assert admin_staff.display_name in body


# --- Scoping by enrolment, not by role, for a filtered report ---------------


@pytest.mark.django_db
def test_filtering_by_department_narrows_the_report(
    client, admin_staff, course, roster, history, course_factory
):
    from apps.academics.models import Department, Programme
    from apps.students.models import Student

    other_department = Department.objects.create(name="Business Studies", code="BS")
    programme = Programme.objects.create(name="BCom", code="BCOM", department=other_department)
    outsider = Student.objects.create(
        student_id="STU-2026-9001",
        registration_number="REG/BS/26/9001",
        full_name="Grace Wanjiru",
        programme=programme,
        department=other_department,
        year_of_study=1,
        phone="+254 700 000 001",
        email="grace@northbridge.ac.ke",
    )
    elsewhere = course_factory(code="ACC 102", title="Financial Accounting")
    elsewhere.department = other_department
    elsewhere.save(update_fields=["department"])
    Enrollment.objects.create(course=elsewhere, student=outsider)
    session_on(elsewhere, timezone.localdate())

    client.force_login(admin_staff)
    report = generate(client, department=str(course.department.pk))
    labels = [row[0]["text"] for row in report.payload["rows"]]

    assert labels == [course.department.name]
    assert report.scope["label"] == course.department.name
