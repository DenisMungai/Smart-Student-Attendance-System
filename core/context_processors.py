"""Shell-wide context.

The sidebar footer and the institution name appear on every authenticated
screen. They come from here so that build-order step 2 can replace the four
academic constants below with reads of `AcademicYear`, `Semester` and
`SystemPolicy` without touching a single template. The navigation structure is
static and is not affected by that change.
"""

from __future__ import annotations

from typing import Any

from django.http import HttpRequest

from core.navigation import NAV_GROUPS

#: Placeholders until build-order step 2 introduces the reference-data models.
INSTITUTION_NAME = "Northbridge University"
CAMPUS_NAME = "Nairobi Campus"
ACADEMIC_YEAR_LABEL = "Academic Year 2026/27"
SEMESTER_LABEL = "Semester I \u00b7 Registrar's Office"


def shell_context(request: HttpRequest) -> dict[str, Any]:
    """Academic context and navigation rendered by the shell on every page."""
    return {
        "institution_name": INSTITUTION_NAME,
        "campus_name": CAMPUS_NAME,
        "academic_year_label": ACADEMIC_YEAR_LABEL,
        "semester_label": SEMESTER_LABEL,
        "nav_groups": NAV_GROUPS,
    }
