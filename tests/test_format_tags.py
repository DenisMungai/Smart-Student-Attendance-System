"""Date and time formatting (AGENTS.md section 10.7).

These filters exist because Django 5.x localizes `{{ value|date }}`, so the
DATE_FORMAT setting cannot be relied on to produce `DD Month YYYY`.
"""

from __future__ import annotations

import datetime as dt

import pytest

from core.templatetags.format_tags import academic_date, clock


@pytest.mark.parametrize(
    "value,expected",
    [
        (dt.date(2026, 11, 16), "16 November 2026"),
        (dt.date(2026, 1, 5), "05 January 2026"),
        (dt.datetime(2026, 11, 16, 9, 30), "16 November 2026"),
        (None, ""),
    ],
)
def test_academic_date_renders_dd_month_yyyy(value, expected: str):
    assert academic_date(value) == expected


@pytest.mark.parametrize(
    "value,expected",
    [
        (dt.time(9, 5), "09:05"),
        (dt.time(14, 0), "14:00"),
        (dt.time(23, 59), "23:59"),
        (dt.datetime(2026, 11, 16, 8, 7), "08:07"),
        (None, ""),
    ],
)
def test_clock_renders_24_hour_time(value, expected: str):
    assert clock(value) == expected
