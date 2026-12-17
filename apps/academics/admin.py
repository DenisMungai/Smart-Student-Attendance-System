"""Admin for reference data.

Reference data is maintained by the registry, not by a screen of its own — the
18 specified screens have no department or semester editor. Admin is therefore
the real maintenance surface for these four models until one is specified.
"""

from __future__ import annotations

from django.contrib import admin

from .models import AcademicYear, Department, Programme, Semester


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ["name", "code"]
    search_fields = ["name", "code"]


@admin.register(Programme)
class ProgrammeAdmin(admin.ModelAdmin):
    list_display = ["name", "code", "department"]
    list_filter = ["department"]
    search_fields = ["name", "code"]
    list_select_related = ["department"]


@admin.register(AcademicYear)
class AcademicYearAdmin(admin.ModelAdmin):
    list_display = ["label", "start_date", "end_date", "is_current"]
    list_filter = ["is_current"]


@admin.register(Semester)
class SemesterAdmin(admin.ModelAdmin):
    list_display = ["label", "academic_year", "start_date", "end_date", "is_current"]
    list_filter = ["is_current", "academic_year"]
    list_select_related = ["academic_year"]
