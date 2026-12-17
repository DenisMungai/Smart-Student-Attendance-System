"""Sidebar navigation structure.

The sidebar renders identically for every role (AGENTS.md section 11): links
are never hidden, because hiding a link is presentation, not protection. A
role that may not reach a screen receives a 403 that explains the refusal.

Order and grouping are transcribed from UI spec 3.2 and UI_Design/dashboard.png.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class NavItem:
    key: str
    label: str
    url_name: str
    icon: str


@dataclass(frozen=True)
class NavGroup:
    label: str
    items: tuple[NavItem, ...]


NAV_GROUPS: tuple[NavGroup, ...] = (
    NavGroup(
        label="Workspace",
        items=(
            NavItem("overview", "Overview", "overview", "overview"),
            NavItem("students", "Students", "students", "students"),
            NavItem("lecturers", "Lecturers", "lecturers", "lecturers"),
            NavItem("courses", "Courses & classes", "courses", "courses"),
            NavItem("attendance", "Attendance", "attendance", "attendance"),
        ),
    ),
    NavGroup(
        label="Insights",
        items=(
            NavItem("analysis", "Analysis", "analysis", "analysis"),
            NavItem("reports", "Reports", "reports", "reports"),
        ),
    ),
    NavGroup(
        label="Administration",
        items=(
            NavItem("faces", "Face verification", "faces", "faces"),
            NavItem("settings", "Settings", "settings", "settings"),
        ),
    ),
)
