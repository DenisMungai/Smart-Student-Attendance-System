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

`AttendanceWarning` arrives with the warnings screen at build-order step 7.
It records a decision a member of staff took about a named person, so it is
never written by a sweep job: the screen derives *candidates* from
`AttendanceRecord` and policy on every request, and a row appears here only
when somebody with `warnings.issue` acts.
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


class AttendanceWarning(models.Model):
    """A warning a member of staff issued to a student. Brief E, design doc §8.

    Three rules shape this model:

    * **It records a human decision, never a derived state.** Nothing creates
      a row automatically. The warnings screen derives candidates from
      `AttendanceRecord` and `SystemPolicy` on every request; a row exists
      here only because somebody with `warnings.issue` chose to issue it.
    * **`attendance_rate_at_issue` is a snapshot.** It is captured from
      `core.services.attendance_stats` at the moment of issue and never
      recomputed. A warning is a record of what was true when it was issued;
      later attendance must not rewrite history, so the live Attendance column
      on the screen will legitimately differ from it.
    * **Deletion is `PROTECT` throughout**, exactly as `AttendanceRecord` is.
      Warning history is never deleted.
    """

    class Stage(models.TextChoices):
        # The three stage names `SystemPolicy.warning_stages` validates. Only
        # their thresholds are policy; the names themselves are fixed.
        FIRST = "FIRST", "First warning"
        SECOND = "SECOND", "Second warning"
        FINAL = "FINAL", "Final warning"

    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        ACKNOWLEDGED = "ACKNOWLEDGED", "Acknowledged"
        RESOLVED = "RESOLVED", "Resolved"

    student = models.ForeignKey(
        "students.Student",
        on_delete=models.PROTECT,
        related_name="attendance_warnings",
    )
    # Nullable because an overall warning is about a student's participation
    # across every course they take, not about one unit.
    course = models.ForeignKey(
        "academics.Course",
        on_delete=models.PROTECT,
        related_name="attendance_warnings",
        null=True,
        blank=True,
    )
    stage = models.CharField(max_length=16, choices=Stage.choices)
    attendance_rate_at_issue = models.FloatField(
        help_text="The student's attendance percentage when the warning was issued.",
    )
    # Never read from the form: taken from `request.user`, so a posted staff
    # id cannot claim someone else's name (AGENTS.md section 17).
    issued_by = models.ForeignKey(
        "accounts.StaffUser",
        on_delete=models.PROTECT,
        related_name="warnings_issued",
    )
    issued_at = models.DateTimeField(auto_now_add=True)
    next_action = models.CharField(max_length=240, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.OPEN)

    class Meta:
        # `-pk` breaks the tie, as the audit trail does: two warnings issued
        # inside one clock tick must still list newest first.
        ordering = ["-issued_at", "-pk"]
        indexes = [
            # The warnings list filters on exactly these two columns: the open
            # rows for a student, and the rows at a given stage.
            models.Index(fields=["status", "stage"], name="warning_status_stage_idx"),
            models.Index(fields=["student", "status"], name="warning_student_status_idx"),
        ]

    def __str__(self) -> str:
        return (
            f"{self.student.student_id} · {self.get_stage_display()} ({self.get_status_display()})"
        )

    @property
    def is_open(self) -> bool:
        return self.status == self.Status.OPEN

    @property
    def rate_display(self) -> str:
        """The snapshot as the screens render a percentage: `62%`."""
        return f"{round(self.attendance_rate_at_issue)}%"
