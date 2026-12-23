"""Consent, enrollment, verification and revocation, called directly.

Every rule AGENTS.md section 12 states is asserted here without HTTP, which
is the point of 12.1's "server-side ... not only in the UI": a gate that
only a view enforces is not a gate. `tests/test_faces_views.py` then checks
that the screens reach these functions.
"""

from __future__ import annotations

import io

import numpy as np
import pytest
from cryptography.fernet import Fernet
from PIL import Image

from apps.attendance.models import AttendanceRecord
from apps.faces.models import FaceConsent, FaceTemplate, FaceVerificationLog
from core.services import face_engine, faces

Outcome = FaceVerificationLog.Outcome

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def encryption_key(settings):
    settings.FACE_ENCRYPTION_KEY = Fernet.generate_key().decode()
    return settings.FACE_ENCRYPTION_KEY


@pytest.fixture(autouse=True)
def clean_recogniser():
    """No trained model leaks between tests."""
    face_engine.reset_engine()
    faces.invalidate_recogniser()
    yield
    face_engine.reset_engine()
    faces.invalidate_recogniser()


def face_frame(seed: int = 0, size: int = 320) -> bytes:
    """A PNG the Haar cascade actually detects a face in.

    Drawn rather than photographed: a real portrait in the repository would
    be a committed image of somebody's face, which is exactly what this
    feature exists to avoid storing. The proportions are what the cascade
    responds to -- an oval, two dark eye regions, brows, a nose and a mouth
    -- and `seed` shifts them enough that two seeds are different people to
    the recogniser.
    """
    import cv2

    image = np.full((size, size), 190, np.uint8)
    cx, cy = size // 2, size // 2
    spread = 28 + seed * 3
    brow = 46 - seed * 2
    cv2.ellipse(image, (cx, cy), (70, 92), 0, 0, 360, 170, -1)
    cv2.ellipse(image, (cx - spread, cy - 26), (14, 9), 0, 0, 360, 40, -1)
    cv2.ellipse(image, (cx + spread, cy - 26), (14, 9), 0, 0, 360, 40, -1)
    cv2.rectangle(image, (cx - 44, cy - brow), (cx - 12, cy - brow + 6), 50, -1)
    cv2.rectangle(image, (cx + 12, cy - brow), (cx + 44, cy - brow + 6), 50, -1)
    cv2.ellipse(image, (cx, cy + 8), (9, 20 + seed), 0, 0, 360, 140, -1)
    cv2.ellipse(image, (cx, cy + 46), (26, 10), 0, 0, 180, 60, -1)

    buffer = io.BytesIO()
    Image.fromarray(image).save(buffer, format="PNG")
    return buffer.getvalue()


def blank_frame() -> bytes:
    buffer = io.BytesIO()
    Image.new("L", (320, 240), 128).save(buffer, format="PNG")
    return buffer.getvalue()


def enrol(student, actor, samples: int = 1, seed: int = 0) -> None:
    for _ in range(samples):
        faces.enroll_student(student, face_frame(seed), actor)


# --- Consent ----------------------------------------------------------------


def test_granting_consent_writes_one_active_row(student, admin_staff):
    consent = faces.grant_consent(student, admin_staff, explained=True)

    assert consent.is_active is True
    assert consent.granted_by == admin_staff
    assert FaceConsent.objects.count() == 1


def test_consent_state_starts_at_not_recorded(student):
    state = faces.consent_state(student)

    assert state.is_recorded is False
    assert state.templates == 0
    assert state.chip_label == "Consent not recorded"


def test_consent_state_names_the_state_in_words_not_only_in_colour(student, admin_staff):
    """AGENTS.md section 16: a chip always carries a readable label."""
    faces.grant_consent(student, admin_staff, explained=True)
    assert faces.consent_state(student).chip_label == "Consent recorded, not enrolled"

    enrol(student, admin_staff)
    assert faces.consent_state(student).chip_label == "Consent recorded"

    faces.revoke_consent(student, admin_staff)
    assert faces.consent_state(student).chip_label == "Consent withdrawn"


# --- The consent gate (AGENTS.md 12.1, acceptance criterion 5) ---------------


def test_enrolling_without_a_consent_row_raises_and_writes_nothing(student, admin_staff):
    with pytest.raises(faces.ConsentMissing):
        faces.enroll_student(student, face_frame(), admin_staff)

    assert FaceTemplate.objects.count() == 0


def test_enrolling_after_revocation_raises_again(student, admin_staff):
    faces.grant_consent(student, admin_staff, explained=True)
    enrol(student, admin_staff)
    faces.revoke_consent(student, admin_staff)

    with pytest.raises(faces.ConsentMissing):
        faces.enroll_student(student, face_frame(), admin_staff)


def test_the_gate_is_checked_before_the_frame_is_even_looked_at(student, admin_staff):
    """An unreadable frame must still be refused for consent, not for decoding.

    If the order were reversed, "no consent" would be reported as a camera
    problem, and the refusal that matters would be the one nobody saw.
    """
    with pytest.raises(faces.ConsentMissing):
        faces.enroll_student(student, b"not an image at all", admin_staff)


# --- Enrollment -------------------------------------------------------------


def test_enrolling_stores_an_encrypted_template(student, admin_staff):
    faces.grant_consent(student, admin_staff, explained=True)
    template = faces.enroll_student(student, face_frame(), admin_staff)

    assert template.algorithm_version
    assert bytes(template.payload) != b""
    # Acceptance criterion 4: no readable image header in the column.
    assert not bytes(template.payload).startswith(b"\x89PNG")


def test_five_samples_write_five_templates(student, admin_staff):
    faces.grant_consent(student, admin_staff, explained=True)
    enrol(student, admin_staff, samples=face_engine.ENROLLMENT_SAMPLES)

    state = faces.consent_state(student)
    assert state.templates == face_engine.ENROLLMENT_SAMPLES
    assert state.is_complete is True
    assert state.samples_remaining == 0


def test_a_frame_with_no_face_is_refused_by_name(student, admin_staff):
    faces.grant_consent(student, admin_staff, explained=True)

    with pytest.raises(faces.NoFaceDetected):
        faces.enroll_student(student, blank_frame(), admin_staff)
    assert FaceTemplate.objects.count() == 0


# --- Verification -----------------------------------------------------------


def test_a_match_marks_the_student_and_writes_a_face_record(
    admin_staff, class_session, roster, policy_row
):
    """Acceptance criterion 8, first half."""
    target = roster[2]  # Joyce Muthoni, who is on this session's roster
    faces.grant_consent(target, admin_staff, explained=True)
    enrol(target, admin_staff, samples=3, seed=0)

    result = faces.verify_frame(face_frame(0), class_session, admin_staff)

    assert result.outcome == Outcome.MATCH
    assert result.student == target
    assert result.record.method == AttendanceRecord.Method.FACE
    assert result.record.status in (
        AttendanceRecord.Status.PRESENT,
        AttendanceRecord.Status.LATE,
    )
    assert AttendanceRecord.objects.filter(session=class_session, student=target).count() == 1


def test_a_second_scan_updates_the_record_rather_than_duplicating_it(
    admin_staff, class_session, roster, policy_row
):
    """Acceptance criterion 8, second half: unique per (session, student)."""
    target = roster[2]
    faces.grant_consent(target, admin_staff, explained=True)
    enrol(target, admin_staff, samples=3, seed=0)

    faces.verify_frame(face_frame(0), class_session, admin_staff)
    second = faces.verify_frame(face_frame(0), class_session, admin_staff)

    assert second.outcome == Outcome.MATCH
    assert AttendanceRecord.objects.filter(session=class_session, student=target).count() == 1


def test_a_face_matched_arrival_obeys_the_register_s_late_rule(
    admin_staff, class_session, roster, policy_row
):
    """The late decision is the register's, not a second copy (AGENTS.md 10.3)."""
    from datetime import datetime, timedelta

    from django.utils import timezone

    target = roster[2]
    faces.grant_consent(target, admin_staff, explained=True)
    enrol(target, admin_staff, samples=3, seed=0)

    # Well past the policy window, but still inside the session.
    late_by = policy_row.late_after_minutes + 20
    start = datetime.combine(class_session.session_date, class_session.start_time)
    scanned_at = timezone.make_aware(start + timedelta(minutes=late_by))

    result = faces.verify_frame(face_frame(0), class_session, admin_staff, now=scanned_at)

    assert result.outcome == Outcome.MATCH
    assert result.record.status == AttendanceRecord.Status.LATE


def test_an_unenrolled_face_names_the_manual_step(admin_staff, class_session, roster, policy_row):
    """Acceptance criterion 9, and AGENTS.md 12.5: never a generic error."""
    target = roster[2]
    faces.grant_consent(target, admin_staff, explained=True)
    enrol(target, admin_staff, samples=3, seed=0)

    result = faces.verify_frame(face_frame(7), class_session, admin_staff)

    assert result.outcome in (Outcome.NO_MATCH, Outcome.LOW_CONFIDENCE)
    assert result.record is None
    assert "Student ID + manual confirmation" in result.message


def test_a_frame_with_no_enrolled_student_at_all_reports_no_match(
    admin_staff, class_session, policy_row
):
    result = faces.verify_frame(face_frame(0), class_session, admin_staff)

    assert result.outcome == Outcome.NO_MATCH
    assert AttendanceRecord.objects.count() == 0
    assert "Student ID + manual confirmation" in result.message


def test_an_unreadable_frame_is_an_error_that_still_names_the_manual_step(
    admin_staff, class_session, policy_row
):
    result = faces.verify_frame(b"not an image", class_session, admin_staff)

    assert result.outcome == Outcome.ERROR
    assert "Student ID + manual confirmation" in result.message


# --- Logging (AGENTS.md 12.6, acceptance criterion 10) ----------------------


@pytest.mark.parametrize(
    "frame,expected",
    [
        (b"not an image", Outcome.ERROR),
        (None, Outcome.NO_MATCH),
    ],
)
def test_every_attempt_writes_a_log_row(admin_staff, class_session, policy_row, frame, expected):
    faces.verify_frame(frame if frame is not None else blank_frame(), class_session, admin_staff)

    log = FaceVerificationLog.objects.get()
    assert log.outcome == expected
    assert log.session == class_session
    assert log.operator == admin_staff


def test_a_match_is_logged_with_a_confidence_not_a_distance(
    admin_staff, class_session, roster, policy_row
):
    """D3: the column reads 0-1, higher is better."""
    target = roster[2]
    faces.grant_consent(target, admin_staff, explained=True)
    enrol(target, admin_staff, samples=3, seed=0)

    result = faces.verify_frame(face_frame(0), class_session, admin_staff)

    assert result.log.outcome == Outcome.MATCH
    assert 0.5 <= result.log.confidence <= 1.0
    assert result.log.matched_student == target


def test_revocation_is_logged_as_no_consent(student, admin_staff):
    faces.grant_consent(student, admin_staff, explained=True)
    enrol(student, admin_staff)
    FaceVerificationLog.objects.all().delete()

    faces.revoke_consent(student, admin_staff)

    log = FaceVerificationLog.objects.get()
    assert log.outcome == Outcome.NO_CONSENT
    assert log.matched_student == student


# --- Revocation (AGENTS.md 12.4, acceptance criterion 12) -------------------


def test_revocation_deletes_the_templates_and_keeps_the_consent_row(student, admin_staff):
    faces.grant_consent(student, admin_staff, explained=True)
    enrol(student, admin_staff, samples=2)

    deleted = faces.revoke_consent(student, admin_staff)

    assert deleted == 2
    assert FaceTemplate.objects.filter(student=student).count() == 0

    consent = FaceConsent.objects.get(student=student)
    assert consent.revoked_at is not None
    assert consent.revoked_by == admin_staff
    assert consent.is_active is False


def test_a_revoked_student_no_longer_matches(admin_staff, class_session, roster, policy_row):
    target = roster[2]
    faces.grant_consent(target, admin_staff, explained=True)
    enrol(target, admin_staff, samples=3, seed=0)
    assert faces.verify_frame(face_frame(0), class_session, admin_staff).matched is True

    faces.revoke_consent(target, admin_staff)

    assert faces.verify_frame(face_frame(0), class_session, admin_staff).matched is False


def test_consent_can_be_granted_again_on_the_same_row(student, admin_staff):
    """D5: re-granting clears the revocation rather than writing a second row."""
    faces.grant_consent(student, admin_staff, explained=True)
    faces.revoke_consent(student, admin_staff)

    consent = faces.grant_consent(student, admin_staff, explained=True)

    assert FaceConsent.objects.count() == 1
    assert consent.revoked_at is None
    assert consent.is_active is True


# --- Attendance history is untouched by any of this -------------------------


def test_revocation_leaves_the_attendance_record_a_face_scan_wrote(
    admin_staff, class_session, roster, policy_row
):
    """AGENTS.md section 8: attendance history is never deleted."""
    target = roster[2]
    faces.grant_consent(target, admin_staff, explained=True)
    enrol(target, admin_staff, samples=3, seed=0)
    faces.verify_frame(face_frame(0), class_session, admin_staff)

    faces.revoke_consent(target, admin_staff)

    record = AttendanceRecord.objects.get(session=class_session, student=target)
    assert record.method == AttendanceRecord.Method.FACE


# --- A scan may only name a student on this session's roster ----------------


def test_a_consented_student_from_another_course_is_not_matched(
    admin_staff, class_session, roster, course_factory, student_factory, policy_row
):
    """Enrolment is the only origin of a roster (AGENTS.md section 8).

    `register.save_register` raises `RosterChanged` for a submitted student
    who is not enrolled. A face-marked arrival may not be the one way round
    that rule: scanning somebody enrolled on a different course must not
    write them into this session's register.
    """
    from apps.academics.models import Enrollment

    outsider = student_factory(full_name="Outside Thisroster", student_id="STU-2026-9001")
    Enrollment.objects.create(course=course_factory(code="LAW 201"), student=outsider)
    faces.grant_consent(outsider, admin_staff, explained=True)
    enrol(outsider, admin_staff, samples=3, seed=0)

    result = faces.verify_frame(face_frame(0), class_session, admin_staff)

    assert result.outcome == Outcome.NO_MATCH
    assert result.student is None
    assert result.record is None
    assert AttendanceRecord.objects.filter(student=outsider).count() == 0


def test_the_outsider_is_never_named_in_the_operator_s_message(
    admin_staff, class_session, roster, course_factory, student_factory, policy_row
):
    """A scan must not leak who is enrolled on somebody else's course."""
    from apps.academics.models import Enrollment

    outsider = student_factory(full_name="Outside Thisroster", student_id="STU-2026-9002")
    Enrollment.objects.create(course=course_factory(code="ACC 102"), student=outsider)
    faces.grant_consent(outsider, admin_staff, explained=True)
    enrol(outsider, admin_staff, samples=3, seed=0)

    result = faces.verify_frame(face_frame(0), class_session, admin_staff)

    assert outsider.full_name not in result.message
    assert outsider.student_id not in result.message
    assert result.log.matched_student is None


def test_the_same_face_still_matches_on_the_session_it_is_enrolled_for(
    admin_staff, class_session, roster, policy_row
):
    """The narrowing must not cost a legitimate match."""
    target = roster[2]
    faces.grant_consent(target, admin_staff, explained=True)
    enrol(target, admin_staff, samples=3, seed=0)

    result = faces.verify_frame(face_frame(0), class_session, admin_staff)

    assert result.outcome == Outcome.MATCH
    assert result.student == target


def test_switching_session_retrains_against_the_new_roster(
    admin_staff, class_session, roster, course_factory, student_factory, policy_row
):
    """The per-course model is cached, so the cache must follow the session.

    Asserted with an empty second roster rather than a second face: two
    drawn faces are not reliably different to LBPH, and a test that leaned
    on them would be testing the fixture. An empty roster can only produce
    one answer, so a match there would mean the cache had not been rebuilt.
    """
    from django.utils import timezone

    from apps.academics.models import ClassSession, Enrollment

    other_course = course_factory(code="EDU 306")
    # Enrolled, consented, and carrying no template at all.
    other_student = student_factory(full_name="Other Roster", student_id="STU-2026-9003")
    Enrollment.objects.create(course=other_course, student=other_student)
    faces.grant_consent(other_student, admin_staff, explained=True)
    other_session = ClassSession.objects.create(
        course=other_course,
        session_date=timezone.localdate(),
        start_time=other_course.start_time,
        end_time=other_course.end_time,
        venue=other_course.venue,
    )

    target = roster[2]
    faces.grant_consent(target, admin_staff, explained=True)
    enrol(target, admin_staff, samples=3, seed=0)

    # The same face, scanned either side of a session switch: matched on the
    # roster it belongs to, and never carried across to the other one.
    assert faces.verify_frame(face_frame(0), class_session, admin_staff).student == target
    assert faces.verify_frame(face_frame(0), other_session, admin_staff).student is None
    assert faces.verify_frame(face_frame(0), class_session, admin_staff).student == target


def test_a_template_is_never_compared_against_a_session_it_is_not_enrolled_for(
    admin_staff, class_session, roster, course_factory, student_factory, policy_row
):
    """The narrowing happens before the comparison, not after it.

    The stronger half of the fix: an out-of-roster student's patches are
    never decrypted into the model for this session, so there is no
    comparison to leak a result from.
    """
    from apps.academics.models import Enrollment

    outsider = student_factory(full_name="Outside Thisroster", student_id="STU-2026-9004")
    Enrollment.objects.create(course=course_factory(code="BIT 220"), student=outsider)
    faces.grant_consent(outsider, admin_staff, explained=True)
    enrol(outsider, admin_staff, samples=3, seed=0)

    engine = faces._trained_engine(class_session.course_id)

    assert engine.verify(face_templates_patch(face_frame(0))) is face_engine.NO_MATCH


def face_templates_patch(frame: bytes):
    """The normalised patch a frame yields, for asserting on the model directly."""
    from core.services import face_templates

    return face_engine.get_engine().detect(face_templates.decode_frame(frame))
