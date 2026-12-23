"""Admin for the generated-report archive.

Registered read-only. A `GeneratedReport` row is the record that a particular
person generated a particular document at a particular moment; a row typed in
here would carry no file, no payload and no truth, and an editable one would
make the archive unable to say what it is for.
"""

from __future__ import annotations

from django.contrib import admin

from .models import GeneratedReport


@admin.register(GeneratedReport)
class GeneratedReportAdmin(admin.ModelAdmin):
    list_display = ["generated_at", "name", "report_type", "format", "generated_by"]
    list_filter = ["report_type", "format", "generated_by"]
    search_fields = ["name", "generated_by__full_name", "generated_by__staff_id"]
    list_select_related = ["generated_by"]
    date_hierarchy = "generated_at"
    readonly_fields = [
        "name",
        "report_type",
        "scope",
        "period_start",
        "period_end",
        "generated_by",
        "generated_at",
        "format",
        "file",
        "payload",
    ]

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False
