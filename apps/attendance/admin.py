"""Admin for attendance records and their audit trail.

The audit is registered read-only on purpose: an audit row that a person can
edit records nothing. Manual test step 5 reads this list to confirm that one
save wrote exactly one row.
"""

from __future__ import annotations

from django.contrib import admin

from .models import AttendanceRecord, RegisterSaveAudit


@admin.register(AttendanceRecord)
class AttendanceRecordAdmin(admin.ModelAdmin):
    list_display = ["student", "session", "status", "arrival_time", "departure_time", "method"]
    list_filter = ["status", "method", "session__course"]
    search_fields = ["student__student_id", "student__full_name", "session__course__code"]
    list_select_related = ["student", "session__course", "marked_by"]
    date_hierarchy = "session__session_date"
    readonly_fields = ["marked_at"]


@admin.register(RegisterSaveAudit)
class RegisterSaveAuditAdmin(admin.ModelAdmin):
    list_display = ["saved_at", "session", "saved_by", "rows_changed"]
    list_filter = ["saved_by", "session__course"]
    search_fields = ["session__course__code", "saved_by__full_name", "saved_by__staff_id"]
    list_select_related = ["session__course", "saved_by"]
    date_hierarchy = "saved_at"

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False
