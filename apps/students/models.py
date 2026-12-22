"""The student record.

Build-order step 3, brief A. Fields are exactly the nine the brief lists plus
the two the application needs to keep history honest: `status` and
`created_at`.

Two rules shape this module:

* Deletion is `PROTECT` on both foreign keys. A programme or a department that
  still has students cannot be removed, because attendance history hangs off
  these rows (AGENTS.md section 8).
* A student is never deleted. Archiving sets `status=ARCHIVED` and keeps every
  field (design doc decision 7), so a past register still names the person it
  recorded.
"""

from __future__ import annotations

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse

from core.text import initials_for

#: The four year groups the registry runs. Rendered "Year 3" everywhere.
YEAR_CHOICES: list[tuple[int, str]] = [(year, f"Year {year}") for year in (1, 2, 3, 4)]


class Student(models.Model):
    """One registered student. Brief A.1-A.9."""

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        ARCHIVED = "ARCHIVED", "Archived"

    student_id = models.CharField(
        "student ID",
        max_length=32,
        unique=True,
        error_messages={"unique": "A student with this student ID is already registered."},
    )
    registration_number = models.CharField(
        "registration no.",
        max_length=32,
        unique=True,
        error_messages={"unique": "A student with this registration number is already registered."},
    )
    full_name = models.CharField(max_length=150)
    programme = models.ForeignKey(
        "academics.Programme",
        on_delete=models.PROTECT,
        related_name="students",
    )
    department = models.ForeignKey(
        "academics.Department",
        on_delete=models.PROTECT,
        related_name="students",
    )
    year_of_study = models.PositiveSmallIntegerField(
        choices=YEAR_CHOICES,
        validators=[MinValueValidator(1), MaxValueValidator(4)],
    )
    phone = models.CharField("telephone", max_length=32)
    email = models.EmailField("email address")
    # Re-encoded by core.services.images before it ever reaches storage
    # (AGENTS.md section 17). Optional: a photograph is not consent and not
    # every intake has one on the day.
    photograph = models.ImageField(upload_to="students/photographs/", blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.ACTIVE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["full_name"]
        indexes = [
            models.Index(fields=["status"], name="student_status_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.full_name} ({self.student_id})"

    def get_absolute_url(self) -> str:
        return reverse("student_profile", args=[self.student_id])

    @property
    def initials(self) -> str:
        """Two-letter monogram for the directory and profile avatars."""
        return initials_for(self.full_name, fallback=self.email)

    @property
    def photo_url(self) -> str:
        """The stored photograph's URL, or "" so a template can simply ask.

        `FieldFile.url` raises when no file is set, and the template engine
        does not silence that, so the check belongs here rather than in three
        templates.
        """
        return self.photograph.url if self.photograph else ""

    @property
    def is_archived(self) -> bool:
        return self.status == self.Status.ARCHIVED

    @property
    def year_label(self) -> str:
        """ "Year 3", as the directory column and the profile card render it."""
        return f"Year {self.year_of_study}"

    @property
    def record_descriptor(self) -> str:
        """The profile's supporting line: "STU-2023-0148 - active student record"."""
        state = "archived" if self.is_archived else "active"
        return f"{self.student_id} · {state} student record"
