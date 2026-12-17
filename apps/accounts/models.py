"""The single staff identity.

A lecturer *is* a StaffUser with role=LECTURER rather than a parallel table, so
"assigned courses" stays a simple FK and a person has one identity (design doc
section 8).
"""

from __future__ import annotations

from django.contrib.auth.models import AbstractUser
from django.db import models

from .managers import StaffUserManager


class StaffUser(AbstractUser):
    """Registry staff account, identified by university email."""

    class Role(models.TextChoices):
        ADMIN = "ADMIN", "Registry Administrator"
        FACULTY_COORDINATOR = "FACULTY_COORDINATOR", "Faculty Coordinator"
        TIMETABLE_OFFICER = "TIMETABLE_OFFICER", "Timetable Officer"
        LECTURER = "LECTURER", "Lecturer"

    username = None
    first_name = None
    last_name = None

    email = models.EmailField("university email", unique=True)
    staff_id = models.CharField("staff ID", max_length=32, unique=True)
    full_name = models.CharField(max_length=150)
    title = models.CharField(max_length=32, blank=True)
    phone = models.CharField(max_length=32, blank=True)
    role = models.CharField(max_length=32, choices=Role.choices, default=Role.LECTURER)
    # Nullable: an administrator belongs to the registry, not a teaching
    # department. PROTECT so a department cannot be deleted out from under its
    # staff (AGENTS.md section 8).
    department = models.ForeignKey(
        "academics.Department",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="staff",
    )

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["full_name", "staff_id"]

    objects = StaffUserManager()

    class Meta:
        verbose_name = "staff user"
        verbose_name_plural = "staff users"
        ordering = ["full_name"]

    def __str__(self) -> str:
        return self.full_name

    @property
    def initials(self) -> str:
        """Two-letter monogram for the top-bar avatar."""
        parts = [part for part in self.full_name.split() if part]
        if not parts:
            return self.email[:2].upper()
        if len(parts) == 1:
            return parts[0][:2].upper()
        return (parts[0][0] + parts[-1][0]).upper()

    @property
    def role_label(self) -> str:
        return self.get_role_display()
