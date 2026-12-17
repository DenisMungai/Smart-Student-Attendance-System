"""Admin for the policy singleton.

Adding and deleting are both refused: there is exactly one row and the
application depends on it existing. The Settings screen edits it properly at
build-order step 10; until then this is the only editor.
"""

from __future__ import annotations

from typing import Any

from django.contrib import admin
from django.http import HttpRequest

from .models import SystemPolicy


@admin.register(SystemPolicy)
class SystemPolicyAdmin(admin.ModelAdmin):
    list_display = ["institution_name", "at_risk_threshold", "late_after_minutes"]

    fieldsets = (
        ("Institution", {"fields": ("institution_name", "registry_label")}),
        (
            "Attendance policy",
            {
                "fields": ("at_risk_threshold", "late_after_minutes", "warning_stages"),
                "description": (
                    "These values are read by every attendance figure in the "
                    "application. There is no time-format setting: time is "
                    "24-hour system-wide."
                ),
            },
        ),
    )

    def has_add_permission(self, request: HttpRequest) -> bool:
        """One row only; it is created on first read."""
        return not SystemPolicy.objects.exists()

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False
