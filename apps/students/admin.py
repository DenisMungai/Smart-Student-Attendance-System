"""Admin for student records.

Archiving from the UI sets a status; it never deletes. Admin keeps the same
property visible so a reviewer can confirm an archived record is still there,
with every field intact.
"""

from __future__ import annotations

from django.contrib import admin

from .models import Student


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = [
        "full_name",
        "student_id",
        "registration_number",
        "programme",
        "year_of_study",
        "status",
    ]
    list_filter = ["status", "year_of_study", "department", "programme"]
    search_fields = ["full_name", "student_id", "registration_number", "email"]
    list_select_related = ["programme", "department"]
    readonly_fields = ["created_at"]
