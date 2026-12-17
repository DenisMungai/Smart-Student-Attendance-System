"""Date and time filters.

Django 5.x localizes `{{ value|date }}`, so relying on the DATE_FORMAT setting
would silently produce a format other than the one AGENTS.md section 10.7
requires. These filters format explicitly instead: `DD Month YYYY` for dates
and 24-hour `HH:MM` for times, everywhere, in views and exports alike.
"""

from __future__ import annotations

import datetime as dt

from django import template
from django.utils import timezone

register = template.Library()


@register.filter
def academic_date(value: dt.date | dt.datetime | None) -> str:
    """Render a date as `DD Month YYYY`, e.g. 16 November 2026."""
    if value is None:
        return ""
    if isinstance(value, dt.datetime):
        value = timezone.localtime(value) if timezone.is_aware(value) else value
        value = value.date()
    return f"{value.day:02d} {value.strftime('%B')} {value.year}"


@register.filter
def clock(value: dt.time | dt.datetime | None) -> str:
    """Render a time as 24-hour `HH:MM`."""
    if value is None:
        return ""
    if isinstance(value, dt.datetime):
        value = timezone.localtime(value) if timezone.is_aware(value) else value
        value = value.time()
    return f"{value.hour:02d}:{value.minute:02d}"
