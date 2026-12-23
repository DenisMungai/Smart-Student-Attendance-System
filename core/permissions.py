"""The permission matrix, in one place.

Design doc decision 6 defines access as a four-role *matrix*, not a hierarchy:
a timetable officer may create a course that a faculty coordinator may not, and
a faculty coordinator may read lecturers that a timetable officer may not. A
hierarchy cannot express that, so the table is transcribed here as data and
enforced by `core.mixins.RoleRequiredMixin`. Views never re-check by hand.

"Own-scoped" marks the cells the design doc writes as "own": the role reaches
the screen, but the queryset must narrow it to the courses the user is assigned
to. Scoping is applied in the queryset, never in the template.

The matrix's "read" cell (faculty coordinator on the lecturer directory) needs
no marker: the directory area is read-only by definition, and the write actions
live in the separate `lecturers.manage` area, which that role does not hold.
"""

from __future__ import annotations

from dataclasses import dataclass

ADMIN = "ADMIN"
FACULTY_COORDINATOR = "FACULTY_COORDINATOR"
TIMETABLE_OFFICER = "TIMETABLE_OFFICER"
LECTURER = "LECTURER"

ALL_ROLES: tuple[str, ...] = (ADMIN, FACULTY_COORDINATOR, TIMETABLE_OFFICER, LECTURER)

ROLE_LABELS: dict[str, str] = {
    ADMIN: "Registry Administrator",
    FACULTY_COORDINATOR: "Faculty Coordinator",
    TIMETABLE_OFFICER: "Timetable Officer",
    LECTURER: "Lecturer",
}


@dataclass(frozen=True)
class AreaRule:
    """One row of the decision-6 table."""

    label: str
    roles: frozenset[str]
    own_scoped: frozenset[str] = frozenset()


def _rule(label: str, *roles: str, own: tuple[str, ...] = ()) -> AreaRule:
    return AreaRule(label=label, roles=frozenset(roles), own_scoped=frozenset(own))


#: Screen area key -> rule. Transcribed from design doc decision 6.
MATRIX: dict[str, AreaRule] = {
    "overview": _rule(
        "Overview",
        ADMIN,
        FACULTY_COORDINATOR,
        TIMETABLE_OFFICER,
        LECTURER,
        own=(LECTURER,),
    ),
    "students.directory": _rule(
        "Students: directory and profile",
        ADMIN,
        FACULTY_COORDINATOR,
        LECTURER,
        own=(LECTURER,),
    ),
    "students.manage": _rule(
        "Students: register and archive",
        ADMIN,
    ),
    "lecturers.directory": _rule(
        "Lecturers: directory and profile",
        ADMIN,
        FACULTY_COORDINATOR,
    ),
    "lecturers.manage": _rule(
        "Lecturers: create and deactivate",
        ADMIN,
    ),
    "courses.view": _rule(
        "Courses and class sessions: view",
        ADMIN,
        FACULTY_COORDINATOR,
        TIMETABLE_OFFICER,
        LECTURER,
        own=(LECTURER,),
    ),
    "courses.manage": _rule(
        "Courses and class sessions: create and edit",
        ADMIN,
        TIMETABLE_OFFICER,
    ),
    "attendance.register": _rule(
        "Attendance register",
        ADMIN,
        FACULTY_COORDINATOR,
        LECTURER,
        own=(LECTURER,),
    ),
    "analysis": _rule(
        "Analysis",
        ADMIN,
        FACULTY_COORDINATOR,
        LECTURER,
        own=(LECTURER,),
    ),
    "warnings.view": _rule(
        "Warnings: view",
        ADMIN,
        FACULTY_COORDINATOR,
        LECTURER,
        own=(LECTURER,),
    ),
    "warnings.issue": _rule(
        "Warnings: issue",
        ADMIN,
        FACULTY_COORDINATOR,
    ),
    "reports": _rule(
        "Reports",
        ADMIN,
        FACULTY_COORDINATOR,
        LECTURER,
        own=(LECTURER,),
    ),
    # Decision 6's single "Face consent, enrollment, desk" row splits in two.
    # AGENTS.md section 11 grants a lecturer "their own courses, sessions,
    # students, analysis, reports and face verification" -- face verification,
    # and nothing further -- and `faceConsent.png` shows the Registry
    # Administrator recording consent. Recording biometric consent is a
    # registry act, so the desk and the consent screens are separate cells.
    "faces.verify": _rule(
        "Face verification desk",
        ADMIN,
        LECTURER,
        own=(LECTURER,),
    ),
    "faces.enroll": _rule(
        "Face consent, enrollment and revocation",
        ADMIN,
    ),
    "settings.profile": _rule(
        "Settings: own profile",
        ADMIN,
        FACULTY_COORDINATOR,
        TIMETABLE_OFFICER,
        LECTURER,
    ),
    "settings.policy": _rule(
        "Settings: system policy",
        ADMIN,
    ),
}

ALL_AREAS: tuple[str, ...] = tuple(MATRIX)


class UnknownArea(KeyError):
    """Raised when a view names a screen area that is not in the matrix."""


def get_rule(area: str) -> AreaRule:
    try:
        return MATRIX[area]
    except KeyError as exc:
        raise UnknownArea(f"{area!r} is not a screen area in the permission matrix.") from exc


def role_of(user: object) -> str | None:
    """The role string of an authenticated staff user, else None."""
    if not getattr(user, "is_authenticated", False):
        return None
    role = getattr(user, "role", None)
    return role if isinstance(role, str) else None


def can_access(user: object, area: str) -> bool:
    """Whether this user may reach the screen area at all."""
    rule = get_rule(area)
    role = role_of(user)
    if role is None:
        return False
    return role in rule.roles


def is_own_scoped(user: object, area: str) -> bool:
    """Whether this user's view of the area must be narrowed to their own courses."""
    rule = get_rule(area)
    role = role_of(user)
    if role is None:
        return False
    return role in rule.own_scoped


def allowed_roles(area: str) -> tuple[str, ...]:
    """The roles permitted in this area, in the matrix's canonical role order."""
    rule = get_rule(area)
    return tuple(role for role in ALL_ROLES if role in rule.roles)


def allowed_roles_sentence(area: str) -> str:
    """Human-readable list of the roles permitted in this area, for the 403 page."""
    labels = [ROLE_LABELS[role] for role in allowed_roles(area)]
    if not labels:
        return "no role"
    if len(labels) == 1:
        return labels[0]
    return f"{', '.join(labels[:-1])} or {labels[-1]}"
