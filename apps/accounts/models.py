"""The single staff identity.

A lecturer *is* a StaffUser with role=LECTURER rather than a parallel table, so
"assigned courses" stays a simple FK and a person has one identity (design doc
section 8).
"""

from __future__ import annotations

from typing import NamedTuple

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.urls import reverse

from core.text import initials_for

from .managers import StaffUserManager


class AccountState(NamedTuple):
    """A staff account's chip: key for CSS, label for people.

    The directory column, the profile summary card and the profile detail grid
    all read one property, so the three cannot drift apart.
    """

    key: str
    label: str


ACTIVE = AccountState("good", "Active")
PENDING_RESET = AccountState("monitor", "Pending reset")
INACTIVE = AccountState("warning", "Inactive")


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
    # What backs the directory's amber "Pending reset" chip. An administrator
    # sets the initial password and no email is sent (design doc decision 16),
    # so the account is knowingly in a half-finished state until the lecturer
    # has chosen their own password. Nothing else records that.
    must_change_password = models.BooleanField(
        "must change password",
        default=False,
        help_text=(
            "Set when an administrator issues a password; cleared when the lecturer sets their own."
        ),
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
        return initials_for(self.full_name, fallback=self.email)

    @property
    def role_label(self) -> str:
        return self.get_role_display()

    @property
    def display_name(self) -> str:
        """`Dr. Elias Mwangi` -- title and full name, as lecturers.png reads it.

        One property, so the lecturer directory, the lecturer profile and the
        course directory's `Lecturer` column cannot write the name three ways.
        """
        return f"{self.title} {self.full_name}".strip()

    def get_absolute_url(self) -> str:
        return reverse("lecturer_profile", args=[self.staff_id])

    @property
    def account_state(self) -> AccountState:
        """The account chip. Deactivation outranks a pending password.

        A deactivated account cannot be signed into at all, so saying
        "Pending reset" about it would describe a password nobody can use.
        """
        if not self.is_active:
            return INACTIVE
        if self.must_change_password:
            return PENDING_RESET
        return ACTIVE
