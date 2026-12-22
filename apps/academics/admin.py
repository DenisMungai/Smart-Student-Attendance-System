"""Admin for reference data.

Reference data is maintained by the registry, not by a screen of its own — the
18 specified screens have no department or semester editor. Admin is therefore
the real maintenance surface for these four models until one is specified.
"""

from __future__ import annotations

from django.contrib import admin

from .models import (
    AcademicYear,
    ClassSession,
    Course,
    Department,
    Enrollment,
    Programme,
    Semester,
)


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


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ["code", "title", "lecturer", "department", "semester", "is_active"]
    list_filter = ["is_active", "department", "semester"]
    search_fields = ["code", "title"]
    list_select_related = ["lecturer", "department", "semester"]
    # Derived in `Course.save()` from the code and the lecturer; editing them
    # here would let the two disagree.
    readonly_fields = ["slug", "department"]


@admin.register(ClassSession)
class ClassSessionAdmin(admin.ModelAdmin):
    list_display = ["course", "session_date", "start_time", "end_time", "venue", "status"]
    list_filter = ["status", "course"]
    date_hierarchy = "session_date"
    list_select_related = ["course"]


@admin.register(Enrollment)
class EnrollmentAdmin(admin.ModelAdmin):
    list_display = ["student", "course", "enrolled_on"]
    list_filter = ["course"]
    search_fields = ["student__student_id", "student__full_name", "course__code"]
    list_select_related = ["student", "course"]
