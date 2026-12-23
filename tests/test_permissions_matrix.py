"""Every cell of the decision-6 permission matrix.

The expectations below are transcribed independently from design doc
decision 6 so that the test checks `core.permissions`, rather than restating
it. Four roles times sixteen screen areas: sixty-four cells, all asserted.

Decision 6's single "Face consent, enrollment, desk" row is two cells here.
AGENTS.md section 11 grants a lecturer "face verification" and nothing
further, and `faceConsent.png` shows the Registry Administrator recording
consent, so the desk and the consent screens are separate permissions
(build-order step 9, decision D1).
"""

from __future__ import annotations

import pytest

from core import permissions

ADMIN = "ADMIN"
COORD = "FACULTY_COORDINATOR"
TIMETABLE = "TIMETABLE_OFFICER"
LECTURER = "LECTURER"

ROLES = (ADMIN, COORD, TIMETABLE, LECTURER)

#: area -> roles permitted (design doc decision 6).
EXPECTED_ACCESS: dict[str, set[str]] = {
    "overview": {ADMIN, COORD, TIMETABLE, LECTURER},
    "students.directory": {ADMIN, COORD, LECTURER},
    "students.manage": {ADMIN},
    "lecturers.directory": {ADMIN, COORD},
    "lecturers.manage": {ADMIN},
    "courses.view": {ADMIN, COORD, TIMETABLE, LECTURER},
    "courses.manage": {ADMIN, TIMETABLE},
    "attendance.register": {ADMIN, COORD, LECTURER},
    "analysis": {ADMIN, COORD, LECTURER},
    "warnings.view": {ADMIN, COORD, LECTURER},
    "warnings.issue": {ADMIN, COORD},
    "reports": {ADMIN, COORD, LECTURER},
    "faces.verify": {ADMIN, LECTURER},
    "faces.enroll": {ADMIN},
    "settings.profile": {ADMIN, COORD, TIMETABLE, LECTURER},
    "settings.policy": {ADMIN},
}

#: area -> roles whose access the design doc marks "own".
EXPECTED_OWN_SCOPED: dict[str, set[str]] = {
    "overview": {LECTURER},
    "students.directory": {LECTURER},
    "students.manage": set(),
    "lecturers.directory": set(),
    "lecturers.manage": set(),
    "courses.view": {LECTURER},
    "courses.manage": set(),
    "attendance.register": {LECTURER},
    "analysis": {LECTURER},
    "warnings.view": {LECTURER},
    "warnings.issue": set(),
    "reports": {LECTURER},
    "faces.verify": {LECTURER},
    "faces.enroll": set(),
    "settings.profile": set(),
    "settings.policy": set(),
}


class FakeUser:
    """Minimal stand-in: permissions never touch the ORM or a request."""

    def __init__(self, role: str, authenticated: bool = True) -> None:
        self.role = role
        self.is_authenticated = authenticated


def test_matrix_covers_exactly_the_documented_areas():
    assert set(permissions.ALL_AREAS) == set(EXPECTED_ACCESS)
    assert len(permissions.ALL_AREAS) == 16


@pytest.mark.parametrize("area", sorted(EXPECTED_ACCESS))
@pytest.mark.parametrize("role", ROLES)
def test_can_access_matches_decision_six(role: str, area: str):
    expected = role in EXPECTED_ACCESS[area]
    assert permissions.can_access(FakeUser(role), area) is expected


@pytest.mark.parametrize("area", sorted(EXPECTED_OWN_SCOPED))
@pytest.mark.parametrize("role", ROLES)
def test_own_scoping_matches_decision_six(role: str, area: str):
    expected = role in EXPECTED_OWN_SCOPED[area]
    assert permissions.is_own_scoped(FakeUser(role), area) is expected


@pytest.mark.parametrize("area", sorted(EXPECTED_ACCESS))
def test_anonymous_users_reach_nothing(area: str):
    anonymous = FakeUser(role="ADMIN", authenticated=False)
    assert permissions.can_access(anonymous, area) is False
    assert permissions.is_own_scoped(anonymous, area) is False


def test_unknown_area_is_an_error_not_a_silent_denial():
    with pytest.raises(permissions.UnknownArea):
        permissions.can_access(FakeUser(ADMIN), "not.a.screen")


def test_allowed_roles_sentence_reads_as_prose():
    assert permissions.allowed_roles_sentence("settings.policy") == "Registry Administrator"
    assert permissions.allowed_roles_sentence("courses.manage") == (
        "Registry Administrator or Timetable Officer"
    )
    assert permissions.allowed_roles_sentence("reports") == (
        "Registry Administrator, Faculty Coordinator or Lecturer"
    )
    assert permissions.allowed_roles_sentence("faces.verify") == (
        "Registry Administrator or Lecturer"
    )
    assert permissions.allowed_roles_sentence("faces.enroll") == "Registry Administrator"
