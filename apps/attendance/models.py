"""The attendance record and the audit trail of the saves that wrote it.

Build-order step 6, brief D. This is the one store of attendance truth: every
percentage anywhere in the application is counted from `AttendanceRecord` and
run through `core.services.attendance_stats` (AGENTS.md sections 8 and 10.2).

Three rules shape this module:

* **One record per (session, student).** A `UniqueConstraint` enforces it, so
  a second save of the same register updates rather than duplicating
  (AGENTS.md section 8).
* **Deletion is always `PROTECT`.** Attendance history is never deleted —
  archiving a student or deactivating a lecturer sets a status flag and keeps
  every row attached to them.
* **Exactly four statuses.** Never a fifth, never a synonym, in UI or in code
  (AGENTS.md section 10.1). `Status` below is the whole vocabulary.

`AttendanceWarning` is deliberately absent: it is build-order step 7, and a
model with no screen behind it is a model nobody can check.
"""

from __future__ import annotations

from django.db import models

#: How many changed rows a single audit row's detail may name in full. A save
#: over a 400-student roster would otherwise write a JSON blob nobody reads;
#: the count in `rows_changed` stays exact either way.
CHANGE_DETAIL_LIMIT = 200


class AttendanceRecord(models.Model):
    """One student's attendance at one class session. Brief D."""

    class Status(models.TextChoices):
        PRESENT = "PRESENT", "Present"
        LATE = "LATE", "Late"
        ABSENT = "ABSENT", "Absent"
        EXCUSED = "EXCUSED", "Excused"

    class Method(models.TextChoices):
        MANUAL = "MANUAL", "Manual"
        FACE = "FACE", "Face"

    session = models.ForeignKey(
        "academics.ClassSession",
        on_delete=models.PROTECT,
        related_name="attendance_records",
    )
    student = models.ForeignKey(
        "students.Student",
        on_delete=models.PROTECT,
        related_name="attendance_records",
    )
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.ABSENT)
    # Both nullable: an absent student has no arrival, and a departure is
    # optional even for a student who attended.
    arrival_time = models.TimeField(null=True, blank=True)
    departure_time = models.TimeField(null=True, blank=True)
    method = models.CharField(max_length=16, choices=Method.choices, default=Method.MANUAL)
    note = models.CharField(max_length=240, blank=True)
    # Never read from the form: the register takes it from `request.user`, so
    # a posted staff id cannot claim someone else's name (AGENTS.md 17).
    marked_by = models.ForeignKey(
        "accounts.StaffUser",
        on_delete=models.PROTECT,
        related_name="attendance_marked",
    )
    marked_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["session__session_date", "student__full_name"]
        constraints = [
            models.UniqueConstraint(
                fields=["session", "student"],
                name="one_attendance_record_per_student_per_session",
            ),
        ]
        indexes = [
            models.Index(fields=["status"], name="attendance_status_idx"),
        ]

    def __str__(self) -> str:
        return (
            f"{self.student.student_id} @ {self.session.course.code} · {self.get_status_display()}"
        )

    @property
    def attended(self) -> bool:
        """Whether this row counts towards the rate's numerator (section 10.2)."""
        return self.status in (self.Status.PRESENT, self.Status.LATE)


class RegisterSaveAudit(models.Model):
    """One save of one register: who, when, and every row that changed.

    AGENTS.md section 10.5 requires exactly one of these per save. A save that
    changed nothing writes none: there would be nothing to list, and a history
    of empty saves would bury the real ones on the audit screen.
    """

    session = models.ForeignKey(
        "academics.ClassSession",
        on_delete=models.PROTECT,
        related_name="register_saves",
    )
    saved_by = models.ForeignKey(
        "accounts.StaffUser",
        on_delete=models.PROTECT,
        related_name="register_saves",
    )
    saved_at = models.DateTimeField(auto_now_add=True)
    rows_changed = models.PositiveIntegerField(default=0)
    #: A list of {student_id, student, field, from, to}, one entry per changed
    #: value. Stored rather than derived: the record it describes may be
    #: changed again, and the audit must still say what this save did.
    change_detail = models.JSONField(default=list, blank=True)

    class Meta:
        # `-pk` breaks the tie: two saves inside one clock tick must still
        # list newest first, or the audit screen reorders itself at random.
        ordering = ["-saved_at", "-pk"]
        verbose_name = "register save audit"
        verbose_name_plural = "register save audits"

    def __str__(self) -> str:
        return f"{self.session} saved by {self.saved_by.full_name} ({self.rows_changed} changed)"

    @property
    def students_changed(self) -> int:
        """Distinct students named in the detail, for the audit screen."""
        return len({entry.get("student_id") for entry in self.change_detail})
