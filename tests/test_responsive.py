"""The responsive pass, held in place by structural guards.

Build-order step 10. UI spec section 7 names exactly three widths -- 1200 px
and above, 768-1199 px, and below 768 px -- and this project has no
JavaScript layout, so the whole of its responsive behaviour is declared in
`app.css`. That makes the pass checkable: the stylesheet is parsed, and every
layout a surface uses is traced through the two queries.

What these do *not* claim is that a screen looks right at 375 px. They claim
that every multi-column layout the 19 surfaces use collapses by 375 px, that
no fourth breakpoint has crept in, and that the three behaviours UI spec 7
names by hand -- the drawer, the session list above the roster, the save
action within thumb reach -- are declared. The visual check is the manual one
in the README; this is the part a later change cannot quietly undo.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.surfaces import build_surfaces

pytestmark = pytest.mark.django_db

STATIC_CSS = Path(__file__).resolve().parent.parent / "static" / "css"
TOKENS = (STATIC_CSS / "tokens.css").read_text(encoding="utf-8")
APP = (STATIC_CSS / "app.css").read_text(encoding="utf-8")

TABLET = "@media (max-width: 1199px)"
NARROW = "@media (max-width: 767px)"


# --- Parsing the stylesheet -------------------------------------------------


def _strip_comments(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)


def _parse(css: str, media: str | None = None, into: list | None = None) -> list:
    """(media, selector, declarations) for every rule, at-rules descended."""
    rules = [] if into is None else into
    position = 0
    while position < len(css):
        opening = css.find("{", position)
        if opening == -1:
            break
        prelude = css[position:opening].strip()
        depth, cursor = 1, opening + 1
        while cursor < len(css) and depth:
            depth += {"{": 1, "}": -1}.get(css[cursor], 0)
            cursor += 1
        body = css[opening + 1 : cursor - 1]
        if prelude.startswith("@"):
            _parse(body, prelude, rules)
        else:
            rules.append((media, prelude, body))
        position = cursor
    return rules


RULES = _parse(_strip_comments(APP))


def _columns(declarations: str) -> str | None:
    match = re.search(r"grid-template-columns\s*:\s*([^;]+);", declarations)
    return " ".join(match.group(1).split()) if match else None


def _track_count(value: str) -> int:
    """How many columns a `grid-template-columns` value declares.

    Functions nest -- `minmax(0, var(--summary-card-width))` -- so the
    innermost parentheses are collapsed away repeatedly until each track is
    a single bare word, and the words are counted.
    """
    repeat = re.match(r"repeat\(\s*(\d+)", value)
    if repeat:
        return int(repeat.group(1))

    flattened = value
    while "(" in flattened:
        collapsed = re.sub(r"\([^()]*\)", "", flattened)
        if collapsed == flattened:
            break
        flattened = collapsed
    return len(flattened.split())


def _selectors(prelude: str) -> list[str]:
    return [part.strip() for part in prelude.split(",") if part.strip()]


def columns_by_selector(media: str | None) -> dict[str, str]:
    found: dict[str, str] = {}
    for rule_media, prelude, declarations in RULES:
        if rule_media != media:
            continue
        value = _columns(declarations)
        if value:
            for selector in _selectors(prelude):
                found[selector] = value
    return found


DESKTOP_COLUMNS = columns_by_selector(None)
TABLET_COLUMNS = columns_by_selector(TABLET)
NARROW_COLUMNS = columns_by_selector(NARROW)

MULTI_COLUMN = {
    selector: value for selector, value in DESKTOP_COLUMNS.items() if _track_count(value) > 1
}

#: Two layouts that are meant to keep more than one track on a phone, with
#: the reason. Anything else must reach a single column by 375 px.
NARROW_EXCEPTIONS: dict[str, str] = {
    ".meter": (
        "label and percentage, with the bar itself hidden: the two that carry "
        "the meaning stay side by side."
    ),
    ".sample-track": (
        "five numbered capture slots, two across -- each is a chip, not a column of content."
    ),
}


# --- The three widths, and only the three -----------------------------------


def test_exactly_the_three_breakpoints_ui_spec_7_names_are_declared():
    widths = sorted(set(re.findall(r"@media \(max-width: (\d+)px\)", APP)))

    assert widths == ["1199", "767"] or widths == ["767", "1199"]
    assert sorted(widths, key=int) == ["767", "1199"]


def test_no_fourth_breakpoint_has_crept_in():
    queries = {prelude for prelude, _sel, _body in ((m, s, b) for m, s, b in RULES) if prelude}
    width_queries = {query for query in queries if "width" in query}

    assert width_queries == {TABLET, NARROW}, sorted(width_queries)


def test_the_tablet_geometry_is_what_the_spec_states():
    assert "--sidebar-width-tablet: 220px" in TOKENS
    assert "--page-padding-x-tablet: 20px" in TOKENS
    assert "--sidebar-width: 250px" in TOKENS


def test_no_raw_px_outside_tokens_css():
    """Every length in `app.css` comes from a token (AGENTS.md section 9.1)."""
    body = _strip_comments(APP)
    # The two breakpoint declarations are the sanctioned exception: a media
    # query cannot read a custom property.
    body = body.replace("max-width: 1199px", "").replace("max-width: 767px", "")

    assert re.search(r"\b\d+px\b", body) is None, re.findall(r"[^;{]*\b\d+px\b[^;}]*", body)


def test_no_raw_hex_colour_outside_tokens_css():
    assert re.search(r"#[0-9A-Fa-f]{3,8}\b", APP) is None


# --- Every multi-column layout collapses by 375 px --------------------------


@pytest.mark.parametrize("selector", sorted(MULTI_COLUMN))
def test_every_multi_column_layout_narrows_on_a_phone(selector: str):
    """A rule in either query applies at 375 px: 1199 also matches there."""
    narrowed = NARROW_COLUMNS.get(selector) or TABLET_COLUMNS.get(selector)

    assert narrowed, (
        f"{selector} declares {MULTI_COLUMN[selector]} at the desktop width "
        f"and is never narrowed. UI spec 7 asks for one column below 768 px."
    )


@pytest.mark.parametrize("selector", sorted(MULTI_COLUMN))
def test_every_multi_column_layout_reaches_one_column_or_says_why(selector: str):
    final = NARROW_COLUMNS.get(selector) or TABLET_COLUMNS.get(selector)

    if selector in NARROW_EXCEPTIONS:
        assert _track_count(final) <= 2, f"{selector}: {final}"
        return
    assert _track_count(final) == 1, (
        f"{selector} is still {final} at 375 px. Either narrow it or record "
        f"the reason in NARROW_EXCEPTIONS."
    )


def test_forms_stay_two_column_on_a_tablet():
    """UI spec 7 keeps two-column forms at 768-1199 px and narrows them below."""
    assert ".form-grid" not in TABLET_COLUMNS
    assert _track_count(NARROW_COLUMNS[".form-grid"]) == 1


def test_metric_cards_become_two_by_two_on_a_tablet():
    assert _track_count(TABLET_COLUMNS[".kpi-grid"]) == 2
    assert _track_count(TABLET_COLUMNS[".quick-actions"]) == 2


# --- The behaviours UI spec 7 names by hand ---------------------------------


def _block(query: str) -> str:
    """Every rule declared under `query`, joined.

    `app.css` opens each query once per screen rather than once overall --
    the register's narrow rules sit beside the register's -- so a lookup has
    to see all of them, not the first.
    """
    return "\n".join(
        f"{prelude} {{{declarations}}}" for media, prelude, declarations in RULES if media == query
    )


def declarations_for(selector: str, media: str | None) -> str:
    """Every declaration `selector` receives under `media`, joined."""
    return "\n".join(
        declarations
        for rule_media, prelude, declarations in RULES
        if rule_media == media and selector in _selectors(prelude)
    )


def test_the_sidebar_becomes_a_drawer_below_768():
    narrow = _block(NARROW)

    assert "translateX(-100%)" in narrow
    assert ".shell--drawer-open .sidebar" in narrow
    assert ".topbar__menu-button" in narrow


def test_the_session_list_sits_above_the_roster_on_a_tablet():
    assert _track_count(TABLET_COLUMNS[".register"]) == 1


def test_the_save_action_stays_within_reach_on_every_screen_that_has_one():
    """The register, the verification desk and Settings each keep theirs."""
    narrow = _block(NARROW)

    assert narrow
    for selector in (".register__footer", ".desk .form-footer", ".settings__footer"):
        assert "position: sticky" in declarations_for(selector, NARROW), selector


def test_the_settings_header_action_is_swapped_rather_than_duplicated():
    narrow = _block(NARROW)

    assert ".settings-header .page-header__action" in narrow
    assert "display: none" in declarations_for(".settings-header .page-header__action", NARROW)
    assert "display: none" in declarations_for(".settings__footer", None)
    assert "display: flex" in declarations_for(".settings__footer", NARROW)


def test_the_tab_strip_scrolls_rather_than_wrapping():
    block = declarations_for(".tabs", NARROW)

    assert "overflow-x: auto" in block
    assert "flex-wrap: nowrap" in block


def test_tables_either_stack_or_scroll():
    """UI spec 7 allows either; the register stacks and the rest scroll."""
    assert "overflow-x: auto" in declarations_for(".table-wrap", None)
    narrow = _block(NARROW)
    assert ".register__roster .data-table thead" in narrow
    assert "data-table td[data-label]::before" in narrow


def test_the_status_label_stays_visible_in_a_stacked_row():
    """UI spec 7: "Keep status labels visible in every stacked row"."""
    narrow = _block(NARROW)

    assert "content: attr(data-label)" in narrow
    assert ".register__roster .data-table td" in narrow


def test_the_page_header_and_the_form_footer_stack_on_a_phone():
    for selector in (".page-header", ".form-footer", ".toolbar"):
        assert "flex-direction: column" in declarations_for(selector, NARROW), selector


# --- The sweep's own findings, so they cannot regress -----------------------

SWEEP_FIXES: tuple[tuple[str, str], ...] = (
    (".panel__header", "flex-wrap: wrap"),
    (".report-card__actions", "flex-direction: column"),
    (".photo-upload__row", "flex-wrap: wrap"),
    (".preview-toolbar__actions", "flex-wrap: wrap"),
    (".audit-detail__list", "min-width: 0"),
)


@pytest.mark.parametrize("selector,declaration", SWEEP_FIXES, ids=[f[0] for f in SWEEP_FIXES])
def test_each_gap_the_sweep_found_is_still_closed(selector: str, declaration: str):
    assert declaration in declarations_for(selector, NARROW)


# --- All 19 surfaces render, and use only layouts the sweep covered ---------


@pytest.fixture
def pages(client, admin_staff, course, roster, current_period) -> dict[str, str]:
    client.force_login(admin_staff)
    surfaces = build_surfaces(client, admin_staff, roster[0], course, roster)
    assert len(surfaces) == 19

    rendered: dict[str, str] = {}
    for surface in surfaces:
        if surface.in_shell:
            client.force_login(admin_staff)
        else:
            client.logout()
        response = client.get(surface.url, follow=True)
        assert response.status_code == 200, surface.name
        rendered[surface.name] = response.content.decode()
    return rendered


def test_every_grid_class_a_surface_renders_is_one_the_sweep_narrows(pages):
    """A layout class on a page that no query touches is a missed surface."""
    covered = (
        set(NARROW_COLUMNS)
        | set(TABLET_COLUMNS)
        | {selector for selector, value in DESKTOP_COLUMNS.items() if _track_count(value) == 1}
    )

    for name, body in pages.items():
        classes = set(re.findall(r'class="([^"]+)"', body))
        used = {
            f".{token}"
            for value in classes
            for token in value.split()
            if f".{token}" in MULTI_COLUMN
        }
        missing = used - covered
        assert not missing, f"{name}: {sorted(missing)}"


def test_no_surface_renders_an_inline_width_or_a_hard_coded_pixel(pages):
    """A px in a template would sit outside `tokens.css` (AGENTS.md 9.1).

    The SVG charts are the exception: a viewBox and its coordinates are
    geometry, not spacing, and they carry no unit.
    """
    for name, body in pages.items():
        for style in re.findall(r'style="([^"]*)"', body):
            assert "px" not in style, f"{name}: {style}"
