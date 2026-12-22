"""The attendance rate, implemented exactly once.

AGENTS.md section 10.2 and design doc decision 1 fix the formula:

    rate = (present + late) / (total_sessions - excused)

A late arrival still attended, so it counts in the numerator. An excused
absence was approved and documented, so it leaves the denominator rather than
punishing the student.

Every percentage in the application -- dashboard, directory, profile,
analysis, warnings, reports -- calls this module. Nothing recomputes a rate
inline, which is why this file exists before `AttendanceRecord` does: step 3
shows the "not yet recorded" case, step 6 feeds it real rows, and the formula
never has to be written a second time.
"""

from __future__ import annotations


def attendance_rate(present: int, late: int, excused: int, total: int) -> float | None:
    """The fraction of attendable sessions the student attended, or None.

    None means "no opinion yet", not zero: with no sessions, or with every
    session excused, the denominator is zero and there is no rate to show. The
    UI renders that as an em dash rather than inventing 0%.
    """
    for label, value in (
        ("present", present),
        ("late", late),
        ("excused", excused),
        ("total", total),
    ):
        if value < 0:
            raise ValueError(f"{label} count cannot be negative (got {value}).")

    attendable = total - excused
    if attendable <= 0:
        return None
    return (present + late) / attendable


def attendance_percentage(present: int, late: int, excused: int, total: int) -> float | None:
    """`attendance_rate` expressed as 0-100, for display and thresholds."""
    rate = attendance_rate(present, late, excused, total)
    return None if rate is None else rate * 100
