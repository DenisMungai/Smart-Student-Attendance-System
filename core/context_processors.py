"""Shell-wide context.

The sidebar footer, the wordmark and the institution name appear on every
authenticated screen. Build-order step 2 replaced the four constants that used
to live here with reads of `AcademicYear`, `Semester` and `SystemPolicy`; the
keys below are unchanged, so no template needed editing for that swap.

The navigation structure is static and is not affected.
"""

from __future__ import annotations

from typing import Any

from django.http import HttpRequest

from core.navigation import NAV_GROUPS
from core.services.academic_calendar import academic_context

#: Not stored anywhere yet: there is one campus and no model asks for a second.
CAMPUS_NAME = "Nairobi Campus"


def shell_context(request: HttpRequest) -> dict[str, Any]:
    """Academic context and navigation rendered by the shell on every page."""
    context = academic_context()
    return {
        "institution_name": context.institution_name,
        "institution_short_name": context.institution_short_name,
        "registry_label": context.registry_label,
        "campus_name": CAMPUS_NAME,
        "academic_year_label": context.academic_year_label,
        "semester_label": context.semester_label,
        "nav_groups": NAV_GROUPS,
    }
