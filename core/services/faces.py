"""Consent, enrollment, verification and revocation.

`face_engine` owns pixels and `face_templates` owns what is stored; this
module owns the *rules*, and it is the only one of the three that touches the
database. Nothing here imports `django.http` or sees a request object
(AGENTS.md section 6), so every rule below is testable by calling a function.

Five rules, each of which AGENTS.md section 12 states and none of which may
live in a view:

* **No consent, no enrollment.** `enroll_student` raises `ConsentMissing`
  before it looks at a frame (12.1). A gate that only existed in the view
  would be bypassed by the next caller -- a management command, a test, a
  later screen -- which is precisely why 12.1 says "not only in the UI".
* **Every attempt is logged, refusals included** (12.6).
* **Verification always targets an explicit session** (12.9). There is no
  "the live session": concurrent live sessions are normal, so the caller
  supplies one or no record is written.
* **A match reuses the register's own rules.** The arrival stamp and the
  late decision come from `core.services.register`, so a face-marked arrival
  obeys the same policy window as a hand-marked one. A second copy of the
  late rule here would drift from the one the register uses.
* **Revocation really removes.** Templates are deleted, the model is dropped,
  the consent row is stamped, and the action is logged (12.4).

The recogniser is rebuilt lazily from the stored templates and held in
memory for the life of the process (D8). `_TRAINED` tracks whether the
engine's model reflects the database; anything that writes or deletes a
template clears it.
"""

from __future__ import annotations

import datetime as dt
import logging
from dataclasses import dataclass

from django.db import transaction
from django.utils import timezone

from apps.academics.models import ClassSession, Enrollment
from apps.attendance.models import AttendanceRecord
from apps.faces.models import FaceConsent, FaceTemplate, FaceVerificationLog
from apps.policy.models import SystemPolicy
from apps.students.models import Student
from core.services import face_engine, face_templates, register

logger = logging.getLogger(__name__)

Outcome = FaceVerificationLog.Outcome

#: What the desk tells an operator when a scan did not produce a name.
#: AGENTS.md 12.5: name the next step, never a generic error.
FALLBACK_INSTRUCTION = "Use Student ID + manual confirmation to mark this student."

#: The course id whose roster the engine's in-memory model was built from,
#: or None when the model is stale or absent. Cleared by every write to a
#: template; rebuilt on the next verification.
_TRAINED_FOR: int | None = None


class ConsentMissing(Exception):
    """Enrollment was attempted for a student with no active consent."""


class NoFaceDetected(Exception):
    """A frame decoded, but no face was found in it."""


@dataclass(frozen=True)
class VerificationResult:
    """What one scan did, for the result panel and for the tests."""

    outcome: str
    student: Student | None
    confidence: float | None
    record: AttendanceRecord | None
    log: FaceVerificationLog
    message: str

    @property
    def matched(self) -> bool:
        return self.outcome == Outcome.MATCH


@dataclass(frozen=True)
class ConsentState:
    """The consent tab's and the identity card's view of one student."""

    consent: FaceConsent | None
    templates: int

    @property
    def is_recorded(self) -> bool:
        return self.consent is not None and self.consent.is_active

    @property
    def is_revoked(self) -> bool:
        return self.consent is not None and self.consent.is_revoked

    @property
    def is_enrolled(self) -> bool:
        return self.is_recorded and self.templates > 0

    @property
    def chip_key(self) -> str:
        if self.is_enrolled:
            return "good"
        if self.is_recorded:
            return "blue"
        return "monitor"

    @property
    def chip_label(self) -> str:
        """Always words, never colour alone (AGENTS.md section 16)."""
        if self.is_enrolled:
            return "Consent recorded"
        if self.is_recorded:
            return "Consent recorded, not enrolled"
        if self.is_revoked:
            return "Consent withdrawn"
        return "Consent not recorded"

    @property
    def samples_remaining(self) -> int:
        return max(0, face_engine.ENROLLMENT_SAMPLES - self.templates)

    @property
    def is_complete(self) -> bool:
        return self.templates >= face_engine.ENROLLMENT_SAMPLES


# --- Consent ----------------------------------------------------------------


def consent_for(student: Student) -> FaceConsent | None:
    return FaceConsent.objects.filter(student=student).first()


def consent_state(student: Student) -> ConsentState:
    """Consent plus how many templates exist, in one place for both screens."""
    return ConsentState(
        consent=consent_for(student),
        templates=FaceTemplate.objects.filter(student=student).count(),
    )


@transaction.atomic
def grant_consent(student: Student, actor: object, *, explained: bool) -> FaceConsent:
    """Record consent, or re-grant it on the row a revocation left behind.

    Re-granting reuses the same row and clears the revocation stamps (D5):
    the history that consent was once withdrawn lives in the log, and a
    second consent row for one student would make "is consent active?"
    ambiguous.
    """
    consent = consent_for(student)
    now = timezone.now()
    if consent is None:
        consent = FaceConsent.objects.create(
            student=student,
            explained_confirmed=explained,
            granted_at=now,
            granted_by=actor,
        )
        logger.info(
            "Face consent recorded for student=%s by user=%s",
            student.student_id,
            getattr(actor, "pk", None),
        )
        return consent

    consent.explained_confirmed = explained
    consent.granted_at = now
    consent.granted_by = actor
    consent.revoked_at = None
    consent.revoked_by = None
    consent.save(
        update_fields=[
            "explained_confirmed",
            "granted_at",
            "granted_by",
            "revoked_at",
            "revoked_by",
        ]
    )
    logger.info(
        "Face consent re-granted for student=%s by user=%s",
        student.student_id,
        getattr(actor, "pk", None),
    )
    return consent


@transaction.atomic
def revoke_consent(student: Student, actor: object) -> int:
    """Delete the templates, stamp the consent row, drop the model, log it.

    Returns how many templates were destroyed, so the confirmation can say
    what actually happened rather than claiming a number it did not check.
    """
    deleted, _ = FaceTemplate.objects.filter(student=student).delete()
    consent = consent_for(student)
    if consent is not None and not consent.is_revoked:
        consent.revoked_at = timezone.now()
        consent.revoked_by = actor
        consent.save(update_fields=["revoked_at", "revoked_by"])

    invalidate_recogniser()
    FaceVerificationLog.objects.create(
        outcome=Outcome.NO_CONSENT,
        matched_student=student,
        confidence=None,
        operator=actor,
    )
    logger.info(
        "Face consent revoked for student=%s by user=%s; %s template(s) deleted",
        student.student_id,
        getattr(actor, "pk", None),
        deleted,
    )
    return deleted


# --- Enrollment -------------------------------------------------------------


def invalidate_recogniser() -> None:
    """Forget the trained model, so the next scan rebuilds it from the database.

    Only the staleness marker is cleared, not the engine: `_trained_engine`
    rebuilds with `replace=True`, which discards the old model, and keeping
    the engine spares a reload of the Haar cascade on every capture.
    """
    global _TRAINED_FOR
    _TRAINED_FOR = None


@transaction.atomic
def enroll_student(student: Student, frame: bytes, actor: object) -> FaceTemplate:
    """Store one encrypted sample for a consented student.

    The consent check comes first, before the frame is even decoded: a
    refusal must not depend on whether the camera happened to find a face
    (AGENTS.md 12.1). `ConsentMissing` and `NoFaceDetected` are both logged
    by the caller, which is where the operator-facing message is chosen.
    """
    state = consent_state(student)
    if not state.is_recorded:
        raise ConsentMissing(
            f"No active face consent is recorded for {student.full_name}. "
            "Record consent before capturing any sample."
        )

    image = face_templates.decode_frame(frame)
    engine = face_engine.get_engine()
    patch = engine.detect(image)
    if patch is None:
        raise NoFaceDetected(
            "No face was found in that frame. Ask the student to face the "
            "camera squarely and try again."
        )

    template = FaceTemplate.objects.create(
        student=student,
        payload=face_templates.encrypt(patch),
        algorithm_version=face_templates.ALGORITHM_VERSION,
    )
    # The sample is in the database; the in-memory model must be rebuilt
    # from it rather than extended here, because `enroll_student` may run
    # inside a transaction that is later rolled back.
    invalidate_recogniser()
    logger.info(
        "Face template stored for student=%s by user=%s (%s of %s)",
        student.student_id,
        getattr(actor, "pk", None),
        state.templates + 1,
        face_engine.ENROLLMENT_SAMPLES,
    )
    return template


def _trained_engine(course_id: int) -> face_engine.FaceEngine:
    """The engine, trained on the roster of one course and nobody else.

    Two reasons the model is per course rather than institution-wide, and
    the first is the important one:

    * **A scan may only name a student who is on this session's roster.**
      `core.services.register.save_register` raises `RosterChanged` for a
      submitted student who is not enrolled, because enrolment is the only
      origin of a roster (AGENTS.md section 8). A face-marked arrival obeys
      the same rule, and the cheapest way to obey it is never to compare an
      out-of-roster face at all: a student the recogniser was never shown
      cannot be the one it returns. `verify_frame` checks enrolment again
      afterwards, because a gate worth having is worth having twice.
    * **It is also the better match.** With every student in one model, a
      stranger from another course can be the nearest neighbour and shadow
      the student who is actually standing there; narrowing the field to the
      roster removes that whole class of wrong answer.

    The trained course is cached, because a desk scans many students against
    one session in a row, so the rebuild happens once per session rather than
    once per scan. Rebuilt in memory and never cached to disk: a model file
    would be a second copy of biometric data outside the encrypted column
    and outside revocation's reach (D8).
    """
    global _TRAINED_FOR
    engine = face_engine.get_engine()
    if _TRAINED_FOR == course_id:
        return engine

    samples: list[tuple[int, object]] = []
    templates = (
        FaceTemplate.objects.filter(
            student__face_consent__explained_confirmed=True,
            student__face_consent__revoked_at__isnull=True,
            student__enrollments__course_id=course_id,
        )
        .only("student_id", "payload")
        .distinct()
    )
    for template in templates:
        try:
            samples.append((template.student_id, face_templates.decrypt(template.payload)))
        except face_templates.TemplateUnreadable:
            logger.exception("Skipping unreadable face template id=%s", template.pk)

    engine.enroll(samples, replace=True)
    _TRAINED_FOR = course_id
    logger.info(
        "Face recogniser rebuilt for course=%s from %s stored template(s)",
        course_id,
        len(samples),
    )
    return engine


# --- Verification -----------------------------------------------------------


def verify_frame(
    frame: bytes,
    session: ClassSession,
    operator: object,
    *,
    now: dt.datetime | None = None,
) -> VerificationResult:
    """Match one frame against a session's roster and mark the student present.

    Against *this session's roster*, and nothing wider: the recogniser is
    trained on the enrolled students alone, and the match is checked against
    enrolment again before any record is written. The manual register
    refuses a student who is not enrolled (`register.RosterChanged`), and a
    face-marked arrival may not be the one way round that rule.

    Every path through this function writes exactly one
    `FaceVerificationLog` row, and every failure path names the manual step
    rather than reporting an error (AGENTS.md 12.5, 12.6).
    """
    now = now or timezone.localtime()

    try:
        image = face_templates.decode_frame(frame)
    except face_templates.FrameUnreadable as exc:
        return _failed(Outcome.ERROR, session, operator, str(exc))

    try:
        engine = _trained_engine(session.course_id)
        patch = engine.detect(image)
    except face_templates.TemplateKeyMissing:
        logger.exception("Face verification attempted without a usable encryption key")
        return _failed(
            Outcome.ERROR,
            session,
            operator,
            "Face templates cannot be read on this installation.",
        )

    if patch is None:
        return _failed(
            Outcome.NO_MATCH,
            session,
            operator,
            "No face was found in that frame.",
        )

    match = engine.verify(patch)
    if not match.matched:
        outcome = Outcome.LOW_CONFIDENCE if match.near_miss else Outcome.NO_MATCH
        reason = (
            "A face was found, but not closely enough to name the student."
            if match.near_miss
            else "That face does not match any student enrolled on this session."
        )
        return _failed(
            outcome,
            session,
            operator,
            reason,
            confidence=match.confidence,
        )

    student = Student.objects.filter(pk=match.label).first()
    if student is None:
        # A template outlived its student. The model is stale; rebuild it.
        invalidate_recogniser()
        return _failed(
            Outcome.NO_MATCH,
            session,
            operator,
            "That face matched a record that no longer exists.",
            confidence=match.confidence,
        )

    # Checked again, against the database, after the model has named
    # somebody. The training query already excludes anyone off this roster,
    # so reaching this branch means the model was stale -- which is exactly
    # the case a second gate exists to catch. Nothing names the student
    # before this passes, so a scan cannot be used to discover who is
    # enrolled elsewhere.
    if not Enrollment.objects.filter(course_id=session.course_id, student=student).exists():
        invalidate_recogniser()
        logger.warning(
            "Face match discarded: student=%s is not enrolled on course=%s",
            student.student_id,
            session.course_id,
        )
        return _failed(
            Outcome.NO_MATCH,
            session,
            operator,
            "That face does not match any student enrolled on this session.",
            confidence=match.confidence,
        )

    state = consent_state(student)
    if not state.is_recorded:
        return _failed(
            Outcome.NO_CONSENT,
            session,
            operator,
            f"{student.full_name}'s face consent has been withdrawn.",
            confidence=match.confidence,
            student=student,
        )

    record = _mark_present(student, session, operator, now)
    log = FaceVerificationLog.objects.create(
        session=session,
        matched_student=student,
        outcome=Outcome.MATCH,
        confidence=match.confidence,
        operator=operator,
    )
    logger.info(
        "Face verification matched student=%s session=%s confidence=%.2f by user=%s",
        student.student_id,
        session.pk,
        match.confidence,
        getattr(operator, "pk", None),
    )
    return VerificationResult(
        outcome=Outcome.MATCH,
        student=student,
        confidence=match.confidence,
        record=record,
        log=log,
        message=(
            f"{student.full_name} was marked "
            f"{record.get_status_display().lower()} for {session.course.code}."
        ),
    )


def _mark_present(
    student: Student,
    session: ClassSession,
    operator: object,
    now: dt.datetime,
) -> AttendanceRecord:
    """Write the `method=FACE` attendance record for a matched student.

    The arrival stamp and the late decision are the register's own
    (`core.services.register`), so a face-marked arrival obeys the same
    policy window as a hand-marked one. `update_or_create` honours the
    unique (session, student) constraint: a second scan updates the row it
    already wrote rather than raising (AGENTS.md 12.9, section 8).
    """
    policy = SystemPolicy.load()
    arrival = register.stamp_arrival(session, now)
    status = register.derive_status(arrival, session, policy)
    record, _ = AttendanceRecord.objects.update_or_create(
        session=session,
        student=student,
        defaults={
            "status": status,
            "arrival_time": arrival,
            "method": AttendanceRecord.Method.FACE,
            "marked_by": operator,
        },
    )
    return record


def _failed(
    outcome: str,
    session: ClassSession | None,
    operator: object,
    reason: str,
    *,
    confidence: float | None = None,
    student: Student | None = None,
) -> VerificationResult:
    """Log a scan that produced no attendance, and name the manual step.

    AGENTS.md 12.5: the operator is told what to do next, never shown a
    generic error. The reason and the instruction are two sentences so the
    panel can state what happened and what to do about it.
    """
    log = FaceVerificationLog.objects.create(
        session=session,
        matched_student=student,
        outcome=outcome,
        confidence=confidence,
        operator=operator,
    )
    logger.info(
        "Face verification %s session=%s by user=%s",
        outcome,
        getattr(session, "pk", None),
        getattr(operator, "pk", None),
    )
    return VerificationResult(
        outcome=outcome,
        student=student,
        confidence=confidence,
        record=None,
        log=log,
        message=f"{reason} {FALLBACK_INSTRUCTION}",
    )


# --- The desk's reference rows ----------------------------------------------

#: The three statements `UI_Design/facial.png` prints beneath the result, and
#: that AGENTS.md 12.7 requires the screen to state visibly.
DESK_ASSURANCES: tuple[tuple[str, str], ...] = (
    ("Security controls", "Consent recorded before enrolment"),
    ("Fallback method", "Student ID + manual confirmation"),
    ("Retention", "Encrypted face template only"),
)

#: The four rows `UI_Design/faceConsent.png` prints above the checkbox.
CONSENT_TERMS: tuple[tuple[str, str], ...] = (
    ("Purpose", "Verify identity during class attendance"),
    ("Stored data", "Encrypted face template; no raw camera image retained"),
    ("Access", "Authorized attendance staff only"),
    ("Withdrawal", "Consent can be revoked from the student profile"),
)
