"""`ReportData` in, bytes out -- three times, with no second opinion.

Each renderer below turns one `report_builder.ReportData` into one file. None
of them queries the database, computes a percentage or decides a label: the
report already said what it says, and a renderer that recalculated anything
would be a second source of truth for the same document.

AGENTS.md section 13 requires every generated file to carry the institution
name, the report period, the filter scope, the generated-by identity and the
generation timestamp. All three get those five values from the same
`ReportData` and from `core.services.exports.header_rows`, which build-order
step 7 already wrote for the CSV exports -- the PDF and the XLSX render that
same block in their own idiom rather than inventing a second one.

Injection is neutralised in all three formats, in two different ways.

Formula injection, in **both** spreadsheet formats: `safe_cell` was written
for CSV, but an XLSX cell whose value begins `=` is a formula by definition,
so a student named `=HYPERLINK(...)` would run on the machine of whoever
opens the download.

Markup injection, in the **PDF**: ReportLab's `Paragraph` parses its text as
a small HTML dialect, and that dialect includes `<img src="...">`. On the
installed 4.5.1 an `img` tag is honoured for both a local path and an `http`
URL, so an unescaped name reaching `Paragraph` would let whoever set that
name read a file off the server or make it issue a request to a host of their
choosing. It is a privilege-crossing path, not a self-inflicted one: a
timetable officer may name a course but is barred from reports entirely
(403), and that course title lands in an administrator's generated PDF. Every
dynamic value therefore goes through `_p`, which escapes it, and
`trustedSchemes` is emptied below so that a tag missed in some future edit
still cannot load anything. No report embeds an image, so nothing legitimate
needs those schemes.

Nothing here is written to disk by this module: every renderer builds into an
in-memory buffer and returns its bytes, so the caller decides where -- and
whether -- the file is stored.
"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Iterator
from functools import lru_cache
from pathlib import Path
from xml.sax.saxutils import escape

from django.conf import settings
from django.utils.text import slugify
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab import rl_config
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from apps.policy.models import SystemPolicy
from core.services import exports
from core.services.report_builder import ReportData

# Defence in depth behind `_p`: with no trusted scheme and no trusted host,
# a `<img src>` that survived escaping can load neither a local file nor a
# remote URL. Reports embed no images, so this forbids nothing they use.
rl_config.trustedSchemes = []
rl_config.trustedHosts = []

#: Extension and MIME type per format key.
FILE_TYPES: dict[str, tuple[str, str]] = {
    "PDF": (".pdf", "application/pdf"),
    "XLSX": (
        ".xlsx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ),
    "CSV": (".csv", "text/csv"),
}


# ---------------------------------------------------------------------------
# Colour
# ---------------------------------------------------------------------------

#: The design tokens are CSS custom properties and ReportLab cannot read a
#: stylesheet, so the PDF reads the values straight out of `tokens.css`
#: instead of transcribing them. That keeps AGENTS.md section 9.1 literally
#: true -- the hex values exist in exactly one file -- and means a token
#: changed in Settings-facing CSS moves the printed document with it.
TOKENS_CSS = Path(settings.BASE_DIR) / "static" / "css" / "tokens.css"

_TOKEN_PATTERN = re.compile(r"(--[a-z0-9-]+)\s*:\s*(#[0-9A-Fa-f]{3,8})\s*;")


@lru_cache(maxsize=1)
def _token_values() -> dict[str, str]:
    try:
        return dict(_TOKEN_PATTERN.findall(TOKENS_CSS.read_text(encoding="utf-8")))
    except OSError:  # pragma: no cover - the stylesheet ships with the repo
        return {}


def token_colour(name: str, fallback: colors.Color = colors.black) -> colors.Color:
    """One design token as a ReportLab colour, or a safe neutral."""
    value = _token_values().get(name)
    return colors.HexColor(value) if value else fallback


def token_hex(name: str, fallback: str = "000000") -> str:
    """One design token as the `AARRGGBB` string openpyxl fills want."""
    value = _token_values().get(name, f"#{fallback}").lstrip("#")[-6:]
    return f"FF{value.upper()}"


# ---------------------------------------------------------------------------
# The provenance block, shared by all three formats
# ---------------------------------------------------------------------------


def provenance_rows(data: ReportData) -> list[list[str]]:
    """The five values section 13 requires, in `exports.header_rows`' order.

    `header_rows` is step 7's, reused rather than restated, so all three
    formats and the three CSV exports before them carry the same block in the
    same order.

    It reads the institution from policy and the actor from a user object.
    By this point the report has already recorded both as text, in its
    payload, so an unsaved stand-in carries the stored institution in and the
    stored actor is written over the row afterwards. That is what keeps these
    renderers pure: no query, no clock, no second source for what the report
    says -- and a report reprinted after the institution has been renamed
    still says what it said when it was issued.
    """
    rows = exports.header_rows(
        title=data.document_title,
        period=data.period_label,
        scope=data.scope_label,
        actor=None,
        generated_at=data.generated_at,
        policy=SystemPolicy(institution_name=data.institution),
    )
    rows[4] = ["Generated by", data.generated_by]
    return rows


def table_rows(data: ReportData) -> Iterator[list[str]]:
    """Column headers, then every row, as plain strings."""
    yield [column.label for column in data.columns]
    for row in data.rows:
        yield [cell.text for cell in row]


def filename_for(data: ReportData, file_format: str) -> str:
    """`monthly-attendance-october-2026-2026-11-03.pdf`, for the download."""
    extension = FILE_TYPES[file_format][0]
    stem = slugify(data.name)[:80] or "attendance-report"
    return f"{stem}-{data.generated_at.date().isoformat()}{extension}"


def render(data: ReportData, file_format: str) -> bytes:
    """Dispatch to the renderer for this format."""
    renderer = {"PDF": render_pdf, "XLSX": render_xlsx, "CSV": render_csv}.get(file_format)
    if renderer is None:
        raise ValueError(f"{file_format!r} is not a report format.")
    return renderer(data)


# ---------------------------------------------------------------------------
# CSV
# ---------------------------------------------------------------------------


def render_csv(data: ReportData) -> bytes:
    """The step-7 export path, unchanged: provenance block, blank row, table.

    Every cell goes through `exports.safe_rows`, which is the only reason a
    name typed as a formula cannot execute in the reader's spreadsheet.
    """
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerows(exports.safe_rows(provenance_rows(data)))
    writer.writerows(exports.safe_rows(table_rows(data)))
    return buffer.getvalue().encode("utf-8")


# ---------------------------------------------------------------------------
# XLSX
# ---------------------------------------------------------------------------

#: openpyxl sheet titles are capped at 31 characters and reject []:*?/\.
_SHEET_TITLE_LIMIT = 31
_SHEET_TITLE_BANNED = re.compile(r"[\[\]:*?/\\]")

#: Roughly the character widths the five- and six-column reports need. A
#: first column holds a department or a course title; the rest hold figures.
_FIRST_COLUMN_WIDTH = 38
_COLUMN_WIDTH = 16


def render_xlsx(data: ReportData) -> bytes:
    """One sheet: the provenance block, a blank row, a bold header, the table.

    `Worksheet.append` writes a row at a time, which is openpyxl's documented
    way of streaming a table, and the workbook is saved into a `BytesIO` so
    nothing touches the filesystem on the way to the response.

    Rows are counted as they are written rather than read back from
    `max_row`: the provenance block ends in a deliberately blank row, which
    advances the write cursor without creating a cell, so `max_row` would
    point one row short of where the header actually lands.
    """
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = _sheet_title(data.document_title)

    bold = Font(bold=True)
    header_fill = PatternFill("solid", fgColor=token_hex("--canvas-100", "F4F6F8"))

    written = 0
    for row in provenance_rows(data):
        sheet.append([exports.safe_cell(cell) for cell in row])
        written += 1
        if row:
            sheet.cell(row=written, column=1).font = bold

    header_row_index = written + 1
    for row in table_rows(data):
        sheet.append([exports.safe_cell(cell) for cell in row])
    for cell in sheet[header_row_index]:
        cell.font = bold
        cell.fill = header_fill
        cell.alignment = Alignment(vertical="center")

    #: Freeze below the header so a long table keeps its column names in
    #: view, which is the spreadsheet's answer to the PDF's `repeatRows`.
    sheet.freeze_panes = sheet.cell(row=header_row_index + 1, column=1)

    for index in range(1, max(len(data.columns), 2) + 1):
        width = _FIRST_COLUMN_WIDTH if index == 1 else _COLUMN_WIDTH
        sheet.column_dimensions[get_column_letter(index)].width = width

    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def _sheet_title(title: str) -> str:
    cleaned = _SHEET_TITLE_BANNED.sub(" ", title).strip()
    return cleaned[:_SHEET_TITLE_LIMIT] or "Report"


# ---------------------------------------------------------------------------
# PDF
# ---------------------------------------------------------------------------

#: A4 with the margins the preview's document surface implies.
_PAGE_MARGIN = 18 * mm
_RULE_WEIGHT = 2
_HAIRLINE = 0.75


def _styles() -> dict[str, ParagraphStyle]:
    """The document's type, mapped onto ReportLab's built-in families.

    Libre Baskerville and DM Sans are web fonts the PDF has no licence to
    embed, so the serif becomes Times and the sans becomes Helvetica. The
    *roles* are unchanged (AGENTS.md section 9.4): serif on the title only,
    sans on everything else.
    """
    ink = token_colour("--ink-900")
    muted = token_colour("--muted-600")
    return {
        "eyebrow": ParagraphStyle(
            "eyebrow",
            fontName="Helvetica-Bold",
            fontSize=7.5,
            leading=10,
            textColor=token_colour("--oxblood-600"),
            spaceAfter=4,
        ),
        "title": ParagraphStyle(
            "title",
            fontName="Times-Bold",
            fontSize=17,
            leading=21,
            textColor=token_colour("--navy-900"),
            spaceAfter=3,
        ),
        "meta": ParagraphStyle(
            "meta", fontName="Helvetica", fontSize=8.5, leading=12, textColor=muted
        ),
        "issued": ParagraphStyle(
            "issued",
            fontName="Helvetica",
            fontSize=8,
            leading=11,
            alignment=TA_RIGHT,
            textColor=muted,
        ),
        "issuedStrong": ParagraphStyle(
            "issuedStrong",
            fontName="Helvetica-Bold",
            fontSize=8,
            leading=11,
            alignment=TA_RIGHT,
            textColor=ink,
        ),
        "cellLabel": ParagraphStyle(
            "cellLabel", fontName="Helvetica-Bold", fontSize=7, leading=10, textColor=muted
        ),
        "cellValue": ParagraphStyle(
            "cellValue", fontName="Helvetica-Bold", fontSize=14, leading=17, textColor=ink
        ),
        "body": ParagraphStyle(
            "body", fontName="Helvetica", fontSize=8.5, leading=11, textColor=ink
        ),
        "empty": ParagraphStyle(
            "empty", fontName="Helvetica-Oblique", fontSize=9, leading=13, textColor=muted
        ),
    }


def _p(text: object, style: ParagraphStyle) -> Paragraph:
    """A paragraph of `text` as literal text, never as markup.

    The single door every dynamic value goes through on its way into the PDF.
    `Paragraph` treats `<` and `&` as the start of a tag and an entity, so a
    student, course or institution name carrying either would otherwise be
    interpreted rather than printed -- see this module's docstring for what
    `<img>` in particular buys an attacker.
    """
    return Paragraph(escape(str(text)), style)


def render_pdf(data: ReportData) -> bytes:
    """The document `UI_Design/reportPreview.png` shows, on A4.

    `SimpleDocTemplate` accepts any object with a `write` method, so the PDF
    is built straight into a `BytesIO` and never becomes a temporary file.
    `repeatRows=1` makes the table reprint its header on every page it runs
    onto, which a register report of sixty students will.
    """
    styles = _styles()
    buffer = io.BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=_PAGE_MARGIN,
        rightMargin=_PAGE_MARGIN,
        topMargin=_PAGE_MARGIN,
        bottomMargin=_PAGE_MARGIN,
        title=data.name,
        author=data.generated_by,
        subject=f"{data.period_label} \u00b7 {data.scope_label}",
    )
    width = document.width

    story: list[object] = [
        _head_block(data, styles, width),
        Spacer(1, 10),
        _summary_block(data, styles, width),
        Spacer(1, 12),
    ]
    story.append(_table_block(data, styles, width))

    document.build(story)
    return buffer.getvalue()


def _head_block(data: ReportData, styles: dict[str, ParagraphStyle], width: float) -> Table:
    """Institution, title and period left; the generated-by block right.

    A two-column table rather than a float, because the heavy navy rule under
    it has to span both and ReportLab has no float.
    """
    left = [
        _p(data.institution.upper(), styles["eyebrow"]),
        _p(data.document_title, styles["title"]),
        _p(f"{data.period_label} \u00b7 {data.scope_label}", styles["meta"]),
    ]
    right = [
        Paragraph("Generated by", styles["issued"]),
        _p(data.generated_by, styles["issuedStrong"]),
        _p(data.generated_on_label, styles["issued"]),
    ]
    table = Table([[left, right]], colWidths=[width * 0.62, width * 0.38])
    table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ("LINEBELOW", (0, 0), (-1, -1), _RULE_WEIGHT, token_colour("--navy-900")),
            ]
        )
    )
    return table


def _summary_block(data: ReportData, styles: dict[str, ParagraphStyle], width: float) -> Table:
    """The three bordered summary cells, in one row."""
    cells = data.summary or ()
    row = [
        [
            _p(cell.label.upper(), styles["cellLabel"]),
            _p(cell.value, _toned(styles["cellValue"], cell.tone)),
        ]
        for cell in cells
    ] or [[Paragraph("", styles["body"])]]
    count = len(row)
    table = Table([row], colWidths=[width / count] * count)
    table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("BOX", (0, 0), (-1, -1), _HAIRLINE, token_colour("--line-200")),
                ("INNERGRID", (0, 0), (-1, -1), _HAIRLINE, token_colour("--line-200")),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 9),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 11),
            ]
        )
    )
    return table


def _toned(style: ParagraphStyle, tone: str) -> ParagraphStyle:
    """A copy of a style in the colour a tone names, or the style itself."""
    token = {
        "good": "--green-700",
        "monitor": "--amber-700",
        "warning": "--oxblood-600",
        "blue": "--blue-700",
    }.get(tone)
    if token is None:
        return style
    toned = ParagraphStyle(f"{style.name}-{tone}", parent=style)
    toned.textColor = token_colour(token)
    return toned


def _table_block(data: ReportData, styles: dict[str, ParagraphStyle], width: float):
    """The report's own table, in the register's style, header repeated."""
    if data.is_empty:
        return Paragraph("No attendance was recorded for this period and scope.", styles["empty"])

    header = [_p(column.label, styles["cellLabel"]) for column in data.columns]
    body = [[_p(cell.text, _toned(styles["body"], cell.tone)) for cell in row] for row in data.rows]

    first = width * 0.3
    rest = (width - first) / max(len(data.columns) - 1, 1)
    widths = [first] + [rest] * (len(data.columns) - 1)

    table = Table([header, *body], colWidths=widths, repeatRows=1)
    commands = [
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("BACKGROUND", (0, 0), (-1, 0), token_colour("--canvas-100")),
        ("LINEBELOW", (0, 0), (-1, -1), _HAIRLINE, token_colour("--line-200")),
        ("LINEABOVE", (0, 0), (-1, 0), _HAIRLINE, token_colour("--line-200")),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]
    for index, column in enumerate(data.columns):
        if column.numeric:
            commands.append(("ALIGN", (index, 0), (index, -1), "RIGHT"))
    table.setStyle(TableStyle(commands))
    return table
