"""Design tokens live in one file and nowhere else (AGENTS.md section 9.1)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

STATIC_CSS = Path(__file__).resolve().parent.parent / "static" / "css"
TOKENS = (STATIC_CSS / "tokens.css").read_text(encoding="utf-8")
APP = (STATIC_CSS / "app.css").read_text(encoding="utf-8")

COLOUR_TOKENS = {
    "--navy-900": "#11233F",
    "--navy-800": "#193457",
    "--ink-900": "#1F2937",
    "--muted-600": "#6B7280",
    "--gold-500": "#C6A15B",
    "--oxblood-600": "#8E303B",
    "--green-700": "#2F7659",
    "--amber-700": "#B97623",
    "--blue-700": "#3669A9",
    "--canvas-100": "#F4F6F8",
    "--line-200": "#DFE5EC",
    "--paper-0": "#FFFFFF",
}

SPACING_TOKENS = {
    "--space-1": "4px",
    "--space-2": "8px",
    "--space-3": "12px",
    "--space-4": "16px",
    "--space-5": "20px",
    "--space-6": "24px",
    "--space-8": "32px",
}


@pytest.mark.parametrize("token,value", sorted(COLOUR_TOKENS.items()))
def test_colour_token_is_defined_at_its_specified_value(token: str, value: str):
    assert re.search(rf"{re.escape(token)}\s*:\s*{re.escape(value)}\s*;", TOKENS)


@pytest.mark.parametrize("token,value", sorted(SPACING_TOKENS.items()))
def test_spacing_token_is_defined_at_its_specified_value(token: str, value: str):
    assert re.search(rf"{re.escape(token)}\s*:\s*{re.escape(value)}\s*;", TOKENS)


def test_app_css_contains_no_raw_hex_colour():
    assert re.search(r"#[0-9A-Fa-f]{3,8}\b", APP) is None


def test_app_css_declares_the_shell_geometry_through_tokens():
    assert "var(--sidebar-width)" in APP
    assert "var(--topbar-height)" in APP
    assert "var(--page-padding-x)" in APP


def test_responsive_breakpoints_exist_at_the_specified_widths():
    assert "@media (max-width: 1199px)" in APP
    assert "@media (max-width: 767px)" in APP
    assert "--sidebar-width-tablet: 220px" in TOKENS
    assert "--page-padding-x-tablet: 20px" in TOKENS
