"""Consent, the encrypted template it permits, and the log of every attempt.

Build-order step 9, brief F. Design doc section 8 lists the three models;
design doc section 10 and AGENTS.md section 12 say what may and may not be
stored in them. Four rules shape this module.

* **Consent is the gate, and the gate is a row.** No `FaceTemplate` may exist
  for a student without an active `FaceConsent` carrying
  `explained_confirmed=True` (AGENTS.md 12.1). The rule is enforced in
  `core.services.faces`, not only here, so it holds for a caller that never
  touches a view.
* **Revoking is not deleting.** Revocation deletes the templates and stamps
  `revoked_at` / `revoked_by`; the consent row itself stays. A consent record
  that vanished on revocation would destroy the evidence that consent was
  once given and then withdrawn, which is the opposite of what an audit trail
  is for. Re-granting clears the stamps on the same row.
* **Biometric data never outlives its student.** `FaceConsent.student` and
  `FaceTemplate.student` cascade, unlike the `PROTECT` the rest of the
  project uses for history: attendance history is a record the institution
  must keep, whereas a face template is personal data it must be able to
  destroy. `FaceVerificationLog.matched_student` is `SET_NULL` for the same
  reason from the other side -- erasing a student must neither be blocked by
  the attempt log nor silently erase it.
* **`confidence` is confidence, not distance.** LBPH returns a *distance*,
  where lower is a better match. Storing that raw under the name
  "confidence" would make a column that reads backwards, and a later reader
  comparing it the obvious way would accept every wrong face. The service
  converts before writing; `FaceVerificationLog.confidence` is always 0-1,
  higher is better.
"""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils import timezone


class FaceConsent(models.Model):
    """One student's permission to hold a face template. Design doc section 8."""

    student = models.OneToOneField(
        "students.Student",
        on_delete=models.CASCADE,
        related_name="face_consent",
    )
    explained_confirmed = models.BooleanField(
        default=False,
        help_text="The consent form was explained to the student and signed.",
    )
    # Not `auto_now_add`: re-granting consent after a revocation reuses this
    # row and must re-stamp it, which `auto_now_add` makes impossible.
    granted_at = models.DateTimeField(default=timezone.now)
    granted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="face_consents_granted",
    )
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="face_consents_revoked",
        null=True,
        blank=True,
    )

    class Meta:
        verbose_name = "face consent"
        verbose_name_plural = "face consents"
        ordering = ["student__full_name"]

    def __str__(self) -> str:
        state = "revoked" if self.is_revoked else "active"
        return f"{self.student.student_id} face consent ({state})"

    @property
    def is_revoked(self) -> bool:
        return self.revoked_at is not None

    @property
    def is_active(self) -> bool:
        """Whether this row permits enrollment right now (AGENTS.md 12.1)."""
        return self.explained_confirmed and not self.is_revoked


class FaceTemplate(models.Model):
    """One Fernet-encrypted 160x160 grayscale face patch.

    Never a portrait and never a file under `media/` (AGENTS.md 12.3). The
    payload is the raw patch bytes encrypted with `FACE_ENCRYPTION_KEY`, so a
    copy of the database without the key yields nothing, and a copy of the
    media folder yields nothing at all.

    `algorithm_version` records the normalisation the patch was produced by,
    so a later change of patch size or recogniser can tell stale rows from
    current ones instead of feeding mismatched samples to a model.
    """

    student = models.ForeignKey(
        "students.Student",
        on_delete=models.CASCADE,
        related_name="face_templates",
    )
    payload = models.BinaryField()
    algorithm_version = models.CharField(max_length=32)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "face template"
        verbose_name_plural = "face templates"
        ordering = ["student__full_name", "created_at"]
        indexes = [
            models.Index(fields=["student"], name="face_template_student_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.student.student_id} template {self.pk}"


class FaceVerificationLog(models.Model):
    """One verification or enrollment attempt, match or not (AGENTS.md 12.6).

    Every attempt is written, including the refusals: a log that recorded
    only successes could not answer "who tried to enroll this student
    without consent", which is the question an access log exists for.
    """

    class Outcome(models.TextChoices):
        MATCH = "MATCH", "Match"
        NO_MATCH = "NO_MATCH", "No match"
        LOW_CONFIDENCE = "LOW_CONFIDENCE", "Low confidence"
        NO_CONSENT = "NO_CONSENT", "No consent"
        ERROR = "ERROR", "Error"

    attempted_at = models.DateTimeField(auto_now_add=True)
    session = models.ForeignKey(
        "academics.ClassSession",
        on_delete=models.PROTECT,
        related_name="face_verifications",
        null=True,
        blank=True,
    )
    matched_student = models.ForeignKey(
        "students.Student",
        on_delete=models.SET_NULL,
        related_name="face_verifications",
        null=True,
        blank=True,
    )
    outcome = models.CharField(max_length=16, choices=Outcome.choices)
    #: 0-1, higher is a better match. Derived from the recogniser's distance
    #: by `core.services.face_engine.confidence_for`; never the raw distance.
    #: Null where no comparison happened at all -- a refusal or an error.
    confidence = models.FloatField(null=True, blank=True)
    operator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="face_verifications",
    )

    class Meta:
        verbose_name = "face verification log"
        verbose_name_plural = "face verification logs"
        # `-pk` breaks the tie, as the register audit does: two attempts
        # inside one clock tick must still list newest first.
        ordering = ["-attempted_at", "-pk"]
        indexes = [
            models.Index(fields=["-attempted_at"], name="face_log_attempted_idx"),
            models.Index(fields=["outcome"], name="face_log_outcome_idx"),
        ]

    def __str__(self) -> str:
        who = self.matched_student.student_id if self.matched_student else "no student"
        return f"{self.get_outcome_display()} \u00b7 {who}"

    @property
    def confidence_display(self) -> str:
        """`86%`, or an em dash where no comparison was made."""
        if self.confidence is None:
            return "\u2014"
        return f"{round(self.confidence * 100)}%"
