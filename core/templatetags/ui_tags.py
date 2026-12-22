"""Presentation helpers the shared components need.

Templates display; they do not calculate (AGENTS.md section 6). These filters
are formatting only -- turning a derived value into the exact string a
screenshot shows -- and none of them decides anything a service has not
already decided.
"""

from __future__ import annotations

from django import template

from core.text import initials_for

register = template.Library()


@register.filter
def initials(full_name: str) -> str:
    """Two-letter monogram, for an avatar rendered from a bare name."""
    return initials_for(full_name or "")


@register.filter
def meter_width(value: object, total: object) -> str:
    """`value` as a CSS percentage of `total`, for a meter row's fill.

    The number beside the meter is the real representation; this only sizes
    the bar, so an impossible total collapses it to zero rather than raising.
    """
    try:
        numerator = float(value)
        denominator = float(total)
    except (TypeError, ValueError):
        return "0%"
    if denominator <= 0:
        return "0%"
    return f"{max(0.0, min(100.0, numerator / denominator * 100)):.1f}%"


@register.filter
def page_range_start(page_obj) -> int:
    """First record number on this page, for the pagination summary."""
    if page_obj.paginator.count == 0:
        return 0
    return page_obj.start_index()


@register.filter
def query_without_page(querydict) -> str:
    """The current query string minus `page`, for pagination links."""
    params = querydict.copy()
    params.pop("page", None)
    encoded = params.urlencode()
    return f"&{encoded}" if encoded else ""
