"""Manager for the email-identified staff user.

Django's default UserManager keys on `username`, which this project does not
have: registry staff sign in with a university email (design doc decision 5).
"""

from __future__ import annotations

from typing import Any

from django.contrib.auth.models import BaseUserManager


class StaffUserManager(BaseUserManager):
    """Creates staff accounts keyed on a normalized university email."""

    use_in_migrations = True

    def create_user(
        self,
        email: str,
        full_name: str,
        staff_id: str,
        password: str | None = None,
        **extra_fields: Any,
    ):
        if not email:
            raise ValueError("A staff account requires a university email address.")
        if not full_name:
            raise ValueError("A staff account requires a full name.")
        if not staff_id:
            raise ValueError("A staff account requires a staff ID.")

        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)

        user = self.model(
            email=self.normalize_email(email),
            full_name=full_name,
            staff_id=staff_id,
            **extra_fields,
        )
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(
        self,
        email: str,
        full_name: str,
        staff_id: str,
        password: str | None = None,
        **extra_fields: Any,
    ):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("role", self.model.Role.ADMIN)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("A superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("A superuser must have is_superuser=True.")

        return self.create_user(email, full_name, staff_id, password, **extra_fields)
