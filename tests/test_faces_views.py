"""The four face screens: what they render, what they write, who may reach them.

The service tests next door prove the rules; these prove the screens reach
them, match the screenshots, and refuse the roles the matrix bars.
"""

from __future__ import annotations

import pytest
from cryptography.fernet import Fernet
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.attendance.models import AttendanceRecord
from apps.faces.models import FaceConsent, FaceTemplate, FaceVerificationLog
from core.services import face_engine, faces
from tests.test_face_consent import blank_frame, face_frame

Outcome = FaceVerificationLog.Outcome

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def encryption_key(settings):
    settings.FACE_ENCRYPTION_KEY = Fernet.generate_key().decode()
    return settings.FACE_ENCRYPTION_KEY


@pytest.fixture(autouse=True)
def clean_recogniser():
    face_engine.reset_engine()
    faces.invalidate_recogniser()
    yield
    face_engine.reset_engine()
    faces.invalidate_recogniser()


@pytest.fixture
def signed_in_admin(client, admin_staff, current_period):
    client.force_login(admin_staff)
    return admin_staff


def frame_upload(seed: int = 0) -> SimpleUploadedFile:
    return SimpleUploadedFile("frame.jpg", face_frame(seed), content_type="image/jpeg")


# --- The consent screen (acceptance criteria 1-3) ---------------------------


def test_the_consent_screen_matches_the_screenshot(client, signed_in_admin, student):
    response = client.get(reverse("face_consent", args=[student.student_id]))
    body = response.content.decode()

    assert response.status_code == 200
    assert "OPTIONAL BIOMETRIC FEATURE" in body
    assert "Register face consent" in body
    assert "Record permission and create a secure face template for verification" in body
    assert "Save consent" in body
    assert "Consent and privacy" in body
    assert "Required before capture" in body
    assert "Manual attendance remains available even after consent is recorded." in body
    assert "Continue to camera" in body
    assert "Cancel" in body


def test_the_consent_screen_prints_the_four_bordered_rows(client, signed_in_admin, student):
    body = client.get(reverse("face_consent", args=[student.student_id])).content.decode()

    for label, value in faces.CONSENT_TERMS:
        assert label.upper() in body.upper()
        assert value in body


def test_the_identity_card_shows_the_student_and_the_consent_chip(client, signed_in_admin, student):
    body = client.get(reverse("face_consent", args=[student.student_id])).content.decode()

    assert student.full_name in body
    assert student.student_id in body
    assert "Consent not recorded" in body


def test_the_placeholder_naming_step_nine_is_gone(client, signed_in_admin, student):
    """Acceptance criterion 1, second half."""
    profile = client.get(f"{student.get_absolute_url()}?tab=consent").content.decode()

    assert "build-order step 9" not in profile
    assert "Face consent" in profile
    assert "No face template is stored for this student" in profile


def test_submitting_with_the_checkbox_clear_is_a_field_error_and_writes_nothing(
    client, signed_in_admin, student
):
    """Acceptance criterion 2: an error, not a silent no-op."""
    response = client.post(reverse("face_consent", args=[student.student_id]), {})
    body = response.content.decode()

    assert response.status_code == 200
    assert "field__error" in body
    assert "explained and signed" in body
    assert FaceConsent.objects.count() == 0


def test_save_consent_returns_to_the_tab_and_writes_one_row(client, signed_in_admin, student):
    """Acceptance criterion 3, first half."""
    response = client.post(
        reverse("face_consent", args=[student.student_id]),
        {"explained_confirmed": "on", "action": "save"},
    )

    assert response.status_code == 302
    assert response.url == f"{student.get_absolute_url()}?tab=consent"
    assert FaceConsent.objects.get(student=student).is_active is True


def test_continue_to_camera_reaches_the_capture_screen(client, signed_in_admin, student):
    """Acceptance criterion 3, second half."""
    response = client.post(
        reverse("face_consent", args=[student.student_id]),
        {"explained_confirmed": "on", "action": "capture"},
    )

    assert response.status_code == 302
    assert response.url == reverse("face_capture", args=[student.student_id])
    assert FaceConsent.objects.count() == 1


# --- The capture screen (acceptance criterion 4) ----------------------------


def test_the_capture_screen_is_refused_before_consent_is_recorded(client, signed_in_admin, student):
    response = client.get(reverse("face_capture", args=[student.student_id]))

    assert response.status_code == 302
    assert response.url == reverse("face_consent", args=[student.student_id])


def test_the_capture_screen_renders_once_consent_exists(
    client, signed_in_admin, student, admin_staff
):
    faces.grant_consent(student, admin_staff, explained=True)
    body = client.get(reverse("face_capture", args=[student.student_id])).content.decode()

    assert "Enrollment camera" in body
    assert "LIVE CAMERA FEED" in body
    assert f"0 of {face_engine.ENROLLMENT_SAMPLES} samples stored" in body


def test_five_posted_frames_write_five_encrypted_templates(
    client, signed_in_admin, student, admin_staff
):
    """Acceptance criterion 4."""
    faces.grant_consent(student, admin_staff, explained=True)
    url = reverse("face_capture_frame", args=[student.student_id])

    for _ in range(face_engine.ENROLLMENT_SAMPLES):
        response = client.post(url, {"frame": frame_upload()})
        assert response.status_code == 200

    templates = FaceTemplate.objects.filter(student=student)
    assert templates.count() == face_engine.ENROLLMENT_SAMPLES
    for template in templates:
        assert not bytes(template.payload).startswith(b"\x89PNG")
        assert not bytes(template.payload).startswith(b"\xff\xd8\xff")


def test_no_file_is_written_under_media_by_a_capture(
    client, signed_in_admin, student, admin_staff, settings, tmp_path
):
    """Acceptance criterion 4, second half, and AGENTS.md 12.8."""
    settings.MEDIA_ROOT = tmp_path / "media"
    faces.grant_consent(student, admin_staff, explained=True)

    client.post(
        reverse("face_capture_frame", args=[student.student_id]),
        {"frame": frame_upload()},
    )

    assert not settings.MEDIA_ROOT.exists() or list(settings.MEDIA_ROOT.rglob("*")) == []


def test_posting_a_frame_without_consent_is_refused_and_logged(client, signed_in_admin, student):
    """Acceptance criterion 10: NO_CONSENT is logged like every other attempt."""
    response = client.post(
        reverse("face_capture_frame", args=[student.student_id]),
        {"frame": frame_upload()},
    )

    assert response.status_code == 403
    assert FaceTemplate.objects.count() == 0
    log = FaceVerificationLog.objects.get()
    assert log.outcome == Outcome.NO_CONSENT
    assert log.matched_student == student


def test_a_frame_with_no_face_says_so_without_storing_anything(
    client, signed_in_admin, student, admin_staff
):
    faces.grant_consent(student, admin_staff, explained=True)

    response = client.post(
        reverse("face_capture_frame", args=[student.student_id]),
        {"frame": SimpleUploadedFile("f.png", blank_frame(), content_type="image/png")},
    )

    assert response.status_code == 200
    assert "No face was found" in response.content.decode()
    assert FaceTemplate.objects.count() == 0


# --- The desk (acceptance criteria 6, 7) ------------------------------------


def test_the_desk_matches_the_screenshot(client, signed_in_admin):
    """Acceptance criterion 6."""
    response = client.get(reverse("faces"))
    body = response.content.decode()

    assert response.status_code == 200
    assert "OPTIONAL VERIFICATION" in body
    assert "Face verification desk" in body
    assert "Consent-based matching for faster attendance" in body
    assert "Open manual register" in body
    assert "Verification camera" in body
    assert "Verification result" in body
    assert "LIVE CAMERA FEED" in body
    assert "Standby" in body
    assert "Awaiting scan" in body
    assert "No student verified" in body
    assert "Last scan: none" in body


def test_the_desk_prints_the_three_assurance_rows(client, signed_in_admin):
    """AGENTS.md 12.7: consent, fallback and retention are stated visibly."""
    body = client.get(reverse("faces")).content.decode()

    for label, value in faces.DESK_ASSURANCES:
        assert label.upper() in body.upper()
        assert value in body


def test_with_no_session_scanning_is_unavailable_and_the_panel_says_why(client, signed_in_admin):
    """Acceptance criterion 7."""
    body = client.get(reverse("faces")).content.decode()

    assert "No class session is scheduled for today" in body
    assert "data-camera-start" in body
    assert "disabled" in body


def test_the_desk_offers_todays_sessions_and_preselects_the_one_arrived_from(
    client, signed_in_admin, class_session
):
    body = client.get(f"{reverse('faces')}?session={class_session.pk}").content.decode()

    assert class_session.course.code in body
    assert f'value="{class_session.pk}" selected' in body


def test_a_scan_without_a_session_is_refused_and_names_the_reason(
    client, signed_in_admin, class_session
):
    response = client.post(reverse("face_scan"), {"frame": frame_upload()})

    assert response.status_code == 400
    assert "Choose the class session" in response.content.decode()
    assert AttendanceRecord.objects.count() == 0


def test_a_matching_scan_marks_the_student_present_by_face(
    client, signed_in_admin, class_session, roster, policy_row, admin_staff
):
    target = roster[2]
    faces.grant_consent(target, admin_staff, explained=True)
    faces.enroll_student(target, face_frame(0), admin_staff)
    faces.enroll_student(target, face_frame(0), admin_staff)

    response = client.post(
        reverse("face_scan"),
        {"session": class_session.pk, "frame": frame_upload(0)},
    )
    body = response.content.decode()

    assert response.status_code == 200
    assert target.full_name in body
    assert "Student verified" in body

    record = AttendanceRecord.objects.get(session=class_session, student=target)
    assert record.method == AttendanceRecord.Method.FACE


def test_a_non_matching_scan_names_student_id_plus_manual_confirmation(
    client, signed_in_admin, class_session, policy_row
):
    """Acceptance criterion 9."""
    response = client.post(
        reverse("face_scan"),
        {"session": class_session.pk, "frame": frame_upload(0)},
    )
    body = response.content.decode()

    assert response.status_code == 200
    assert "Student ID + manual confirmation" in body
    assert "No student verified" in body
    assert FaceVerificationLog.objects.count() == 1


# --- Revocation (acceptance criterion 12) -----------------------------------


def test_the_revoke_screen_names_the_student_and_the_consequence(
    client, signed_in_admin, student, admin_staff
):
    faces.grant_consent(student, admin_staff, explained=True)
    faces.enroll_student(student, face_frame(), admin_staff)

    body = client.get(reverse("face_revoke", args=[student.student_id])).content.decode()

    assert student.full_name in body
    assert student.student_id in body
    assert "1 encrypted face template" in body
    assert "btn--danger" in body


def test_revoking_deletes_the_templates_and_keeps_the_stamped_consent_row(
    client, signed_in_admin, student, admin_staff
):
    faces.grant_consent(student, admin_staff, explained=True)
    faces.enroll_student(student, face_frame(), admin_staff)

    response = client.post(reverse("face_revoke", args=[student.student_id]))

    assert response.status_code == 302
    assert FaceTemplate.objects.filter(student=student).count() == 0

    consent = FaceConsent.objects.get(student=student)
    assert consent.revoked_at is not None
    assert consent.revoked_by == admin_staff
    assert FaceVerificationLog.objects.filter(outcome=Outcome.NO_CONSENT).exists()


# --- Permissions (acceptance criterion 13) ----------------------------------


@pytest.fixture
def lecturer_session(lecturer, class_session):
    """A session on the lecturer's own course, so the desk has something to show."""
    return class_session


def test_a_lecturer_reaches_the_desk(client, lecturer, current_period, lecturer_session):
    client.force_login(lecturer)
    response = client.get(reverse("faces"))

    assert response.status_code == 200
    assert "Face verification desk" in response.content.decode()


def test_a_lecturer_sees_only_their_own_sessions_in_the_selector(
    client, lecturer, staff_factory, course_factory, reference_data, current_period
):
    from django.utils import timezone

    from apps.academics.models import ClassSession

    other = staff_factory(
        role="LECTURER",
        full_name="Someone Else",
        department=reference_data["department"],
    )
    other_course = course_factory(code="BIT 220", lecturer=other)
    ClassSession.objects.create(
        course=other_course,
        session_date=timezone.localdate(),
        start_time=other_course.start_time,
        end_time=other_course.end_time,
        venue=other_course.venue,
    )

    client.force_login(lecturer)
    body = client.get(reverse("faces")).content.decode()

    assert "BIT 220" not in body


@pytest.mark.parametrize("screen", ["face_consent", "face_capture", "face_revoke"])
def test_a_lecturer_is_barred_from_the_consent_screens(
    client, lecturer, current_period, student, screen
):
    client.force_login(lecturer)
    response = client.get(reverse(screen, args=[student.student_id]))

    assert response.status_code == 403


@pytest.mark.parametrize("role", ["FACULTY_COORDINATOR", "TIMETABLE_OFFICER"])
def test_coordinators_and_timetable_officers_are_barred_from_all_three(
    client, staff_factory, current_period, student, role
):
    """Acceptance criterion 13, second half."""
    client.force_login(staff_factory(role=role))

    assert client.get(reverse("faces")).status_code == 403
    assert client.get(reverse("face_consent", args=[student.student_id])).status_code == 403
    assert client.get(reverse("face_capture", args=[student.student_id])).status_code == 403


def test_a_barred_screen_explains_itself_rather_than_hiding(client, staff_factory, current_period):
    client.force_login(staff_factory(role="TIMETABLE_OFFICER"))
    body = client.get(reverse("faces")).content.decode()

    assert "Registry Administrator" in body
    assert "Lecturer" in body


def test_the_sidebar_is_identical_for_every_role(client, staff_factory, current_period):
    """AGENTS.md section 11: links are never hidden, only refused."""
    bodies = []
    for role in ("ADMIN", "FACULTY_COORDINATOR", "TIMETABLE_OFFICER", "LECTURER"):
        client.force_login(staff_factory(role=role))
        bodies.append(client.get(reverse("overview")).content.decode().count("Face verification"))

    assert len(set(bodies)) == 1


def test_signing_out_bars_every_face_screen(client, student):
    for url in (
        reverse("faces"),
        reverse("face_consent", args=[student.student_id]),
        reverse("face_capture", args=[student.student_id]),
    ):
        response = client.get(url)
        assert response.status_code == 302
        assert reverse("login") in response.url


# --- The whole application still works with OpenCV absent -------------------


def test_with_the_null_engine_every_page_renders_and_the_desk_reports_no_match(
    client, signed_in_admin, class_session, policy_row, monkeypatch
):
    """Acceptance criterion 11, through the screens rather than the engine."""
    monkeypatch.setattr(face_engine, "_engine", face_engine.NullFaceEngine())

    assert client.get(reverse("faces")).status_code == 200

    response = client.post(
        reverse("face_scan"),
        {"session": class_session.pk, "frame": frame_upload(0)},
    )
    body = response.content.decode()

    assert response.status_code == 200
    assert "Student ID + manual confirmation" in body
    assert FaceVerificationLog.objects.get().outcome == Outcome.NO_MATCH
    assert AttendanceRecord.objects.count() == 0


def test_the_desk_says_so_when_the_engine_is_unavailable(client, signed_in_admin, monkeypatch):
    monkeypatch.setattr(face_engine, "_engine", face_engine.NullFaceEngine())
    body = client.get(reverse("faces")).content.decode()

    assert "Face matching is unavailable on this installation" in body


def test_signing_in_is_not_required_to_be_an_admin_to_read_the_consent_tab(
    client, lecturer, current_period, student, course, admin_staff
):
    """The panel is part of the record; only the actions are administrator-only."""
    from apps.academics.models import Enrollment

    Enrollment.objects.create(course=course, student=student)
    client.force_login(lecturer)

    body = client.get(f"{student.get_absolute_url()}?tab=consent").content.decode()

    assert "No face template is stored for this student" in body
    assert "Register face consent" not in body


def test_the_desk_will_not_mark_a_student_from_another_course(
    client, signed_in_admin, class_session, roster, course_factory, student_factory, policy_row
):
    """The desk cannot write attendance for somebody off this session's roster.

    The manual register refuses it (`register.RosterChanged`); a face scan
    must refuse it too, and must not name the student while doing so.
    """
    from apps.academics.models import Enrollment

    outsider = student_factory(full_name="Outside Thisroster", student_id="STU-2026-9100")
    Enrollment.objects.create(course=course_factory(code="LAW 201"), student=outsider)
    faces.grant_consent(outsider, admin_staff_of(client), explained=True)
    for _ in range(3):
        faces.enroll_student(outsider, face_frame(0), admin_staff_of(client))

    response = client.post(
        reverse("face_scan"),
        {"session": class_session.pk, "frame": frame_upload(0)},
    )
    body = response.content.decode()

    assert response.status_code == 200
    assert "No student verified" in body
    assert outsider.full_name not in body
    assert "Student ID + manual confirmation" in body
    assert AttendanceRecord.objects.filter(student=outsider).count() == 0


def admin_staff_of(client):
    """The signed-in user behind this client, for service calls in a view test."""
    from django.contrib.auth import get_user

    return get_user(client)
