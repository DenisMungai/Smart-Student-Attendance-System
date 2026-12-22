"""The one attendance rate function (AGENTS.md section 10.2).

Every percentage in the application comes from here, so the edge cases are
pinned before any screen depends on them.
"""

from __future__ import annotations

import pytest

from core.services.attendance_stats import attendance_percentage, attendance_rate


def test_rate_is_present_plus_late_over_total():
    # A late arrival still attended: 8 present + 2 late out of 10.
    assert attendance_rate(present=8, late=2, excused=0, total=10) == 1.0


def test_late_counts_towards_attendance():
    assert attendance_rate(present=5, late=5, excused=0, total=10) == 1.0
    assert attendance_rate(present=5, late=0, excused=0, total=10) == 0.5


def test_excused_absence_leaves_the_denominator():
    # 7 attended of 10 sessions, 2 of which were excused: 7/8, not 7/10.
    assert attendance_rate(present=7, late=0, excused=2, total=10) == pytest.approx(0.875)


def test_excused_absence_never_lowers_the_rate():
    without_excuse = attendance_rate(present=7, late=0, excused=0, total=10)
    with_excuse = attendance_rate(present=7, late=0, excused=2, total=10)
    assert with_excuse > without_excuse


def test_zero_denominator_is_none_not_zero():
    """No sessions means no opinion, which the UI renders as an em dash."""
    assert attendance_rate(present=0, late=0, excused=0, total=0) is None


def test_every_session_excused_is_none():
    assert attendance_rate(present=0, late=0, excused=4, total=4) is None


def test_more_excused_than_sessions_is_none_rather_than_negative():
    assert attendance_rate(present=0, late=0, excused=5, total=4) is None


def test_a_student_who_attended_nothing_scores_zero_not_none():
    assert attendance_rate(present=0, late=0, excused=0, total=6) == 0.0


def test_percentage_is_the_rate_times_one_hundred():
    assert attendance_percentage(present=3, late=0, excused=0, total=4) == 75.0
    assert attendance_percentage(present=0, late=0, excused=0, total=0) is None


@pytest.mark.parametrize(
    "kwargs",
    [
        {"present": -1, "late": 0, "excused": 0, "total": 5},
        {"present": 0, "late": -2, "excused": 0, "total": 5},
        {"present": 0, "late": 0, "excused": -1, "total": 5},
        {"present": 0, "late": 0, "excused": 0, "total": -5},
    ],
)
def test_negative_counts_are_refused(kwargs):
    """A negative count is a caller bug, not a rate; failing loudly finds it."""
    with pytest.raises(ValueError):
        attendance_rate(**kwargs)
