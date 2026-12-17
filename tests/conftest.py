"""Shared fixtures."""

from __future__ import annotations

import pytest
from django.contrib.auth import get_user_model

PASSWORD = "Reg1stry-Str0ng-Pass"


@pytest.fixture
def staff_factory(db):
    """Creates a staff user of any role."""

    User = get_user_model()
    counter = {"n": 0}

    def _make(role: str = "ADMIN", **kwargs):
        counter["n"] += 1
        n = counter["n"]
        defaults = {
            "email": f"staff{n}@northbridge.ac.ke",
            "full_name": f"Staff Member {n}",
            "staff_id": f"NU-STAFF-{n:04d}",
            "password": PASSWORD,
            "role": role,
        }
        defaults.update(kwargs)
        password = defaults.pop("password")
        return User.objects.create_user(password=password, **defaults)

    return _make


@pytest.fixture
def admin_staff(staff_factory):
    return staff_factory(role="ADMIN")
