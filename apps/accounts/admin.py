"""Admin registration for the staff user.

The default UserAdmin references `username`, which this model does not have,
so its fieldsets are replaced with the real ones.
"""

from __future__ import annotations

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import StaffUser


@admin.register(StaffUser)
class StaffUserAdmin(UserAdmin):
    ordering = ["full_name"]
    list_display = [
        "full_name",
        "email",
        "staff_id",
        "role",
        "is_active",
        "must_change_password",
        "is_staff",
    ]
    list_filter = ["role", "is_active", "must_change_password", "is_staff", "is_superuser"]
    search_fields = ["full_name", "email", "staff_id"]

    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Identity", {"fields": ("full_name", "title", "staff_id", "phone")}),
        (
            "Role and access",
            {
                "fields": (
                    "role",
                    "is_active",
                    "must_change_password",
                    "is_staff",
                    "is_superuser",
                )
            },
        ),
        ("Permissions", {"fields": ("groups", "user_permissions")}),
        ("Dates", {"fields": ("last_login", "date_joined")}),
    )

    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": (
                    "email",
                    "full_name",
                    "staff_id",
                    "role",
                    "password1",
                    "password2",
                ),
            },
        ),
    )
