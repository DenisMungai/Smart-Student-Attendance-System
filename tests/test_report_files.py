"""The three renderers: the same report, three files, one set of facts.

Not one test here touches the database, and that is the point: a renderer
takes a `ReportData` and returns bytes. If any of them needed a query to
produce a file, it would be holding an opinion the report did not already
contain.

Each test below renders real bytes and reads them back with the library that
opens them, rather than asserting on a string the renderer happened to
produce. A PDF that is not a PDF, or an XLSX a spreadsheet cannot open, is
exactly the failure these cover.

AGENTS.md section 13 requires all three formats to carry the institution
name, the period, the scope, who generated it and when; the parametrised
test near the top asserts that once, for every format.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import re

import pytest
from openpyxl import load_workbook

from core.services import exports, report_builder
from core.services.report_files import (
    FILE_TYPES,
    filename_for,
    render,
    render_csv,
    render_pdf,
    render_xlsx,
)

FORMATS = ("PDF", "XLSX", "CSV")

INSTITUTION = "Northbridge University"
ACTOR = "Amina Mwangi (NU-STAFF-0001)"
GENERATED_AT = dt.datetime(2026, 11, 3, 9, 30)


def sample(
    rows=None,
    *,
    name: str = "Monthly attendance \u00b7 October 2026",
) -> report_builder.ReportData:
    """A report built by hand, so the renderers are tested on their own.

    No database and no builder: a renderer's job is to turn one structure
    into one file, and a fixture that needed a semester to exist would be
    testing something else.
    """
    return report_builder.ReportData(
        report_type=report_builder.MONTHLY,
        name=name,
        document_title="Monthly attendance report",
        period_start=dt.date(2026, 10, 1),
        period_end=dt.date(2026, 10, 31),
        period_label="01 October 2026 \u2013 31 October 2026",
        scope_label="University-wide",
        institution=INSTITUTION,
        generated_by=ACTOR,
        generated_at=GENERATED_AT,
        subject_count=1842,
        subject_noun="student",
        summary=(
            report_builder.SummaryCell("Average attendance", "88.4%"),
            report_builder.SummaryCell("Total sessions", "1,126"),
            report_builder.SummaryCell("Students below 75%", "37", tone="warning"),
        ),
        columns=(
            report_builder.Column("Department"),
            report_builder.Column("Students", numeric=True),
            report_builder.Column("Sessions", numeric=True),
            report_builder.Column("Attendance", numeric=True, chip=True),
            report_builder.Column("Absenteeism", numeric=True),
        ),
        rows=rows
        if rows is not None
        else (
            (
                report_builder.Cell("Computing & Informatics"),
                report_builder.Cell("486"),
                report_builder.Cell("304"),
                report_builder.Cell("91%", tone="good"),
                report_builder.Cell("9%"),
            ),
            (
                report_builder.Cell("Education & Curriculum"),
                report_builder.Cell("398"),
                report_builder.Cell("265"),
                report_builder.Cell("82%", tone="monitor"),
                report_builder.Cell("18%"),
            ),
        ),
        scope={"label": "University-wide"},
    )


def csv_cells(blob: bytes) -> list[list[str]]:
    return list(csv.reader(io.StringIO(blob.decode("utf-8"))))


def xlsx_cells(blob: bytes) -> list[list[object]]:
    workbook = load_workbook(io.BytesIO(blob))
    return [list(row) for row in workbook.active.values]


def xlsx_text(blob: bytes) -> str:
    return "\n".join(str(cell) for row in xlsx_cells(blob) for cell in row if cell is not None)


def pdf_text(data: report_builder.ReportData) -> str:
    """The words a reader sees in the PDF, pulled back out of its content stream.

    ReportLab compresses page content by default, which is right for the file
    and useless for a test, so compression is switched off around this one
    render and restored afterwards. What comes back are the strings the
    document actually draws -- not its metadata, which would let a renderer
    pass by recording a value it never printed.
    """
    from reportlab import rl_config

    previous = rl_config.pageCompression
    rl_config.pageCompression = 0
    try:
        blob = render_pdf(data)
    finally:
        rl_config.pageCompression = previous
    # A PDF literal string escapes its own parentheses, so a non-greedy
    # `\(.*?\)` would cut "Amina Mwangi (NU-STAFF-0001)" in half.
    drawn = re.findall(rb"\(((?:\\.|[^()\\])*)\)\s*Tj", blob, flags=re.DOTALL)
    unescaped = (re.sub(rb"\\(.)", rb"\1", part) for part in drawn)
    return "\n".join(part.decode("latin-1") for part in unescaped)


# --- Every format carries the provenance section 13 requires ---------------


@pytest.mark.parametrize("file_format", FORMATS)
def test_every_format_carries_the_five_provenance_values(file_format):
    """Section 13's five values, in the words each format actually prints.

    The comparison is case-insensitive because the PDF sets the institution
    as an uppercase eyebrow, exactly as reportPreview.png draws it; the value
    is present, in the document, in all three.
    """
    data = sample()
    readers = {
        "CSV": lambda: render_csv(data).decode("utf-8"),
        "XLSX": lambda: xlsx_text(render_xlsx(data)),
        "PDF": lambda: pdf_text(data),
    }
    text = readers[file_format]().lower()

    for value in (INSTITUTION, "01 October 2026", "University-wide", ACTOR):
        assert value.lower() in text, f"{file_format} is missing {value!r}"

    # The timestamp is ISO-8601 in the files and DD Mon YYYY on the PDF's
    # corner block, which is the display format section 10.7 asks for there.
    assert ("2026-11-03" in text) or ("03 nov 2026" in text)


@pytest.mark.parametrize("file_format", FORMATS)
def test_every_format_returns_bytes_and_a_matching_filename(file_format):
    data = sample()

    blob = render(data, file_format)
    name = filename_for(data, file_format)

    assert isinstance(blob, bytes) and blob
    assert name.endswith(FILE_TYPES[file_format][0])
    assert name.startswith("monthly-attendance-october-2026")


def test_an_unknown_format_is_refused():
    with pytest.raises(ValueError):
        render(sample(), "DOCX")


# --- CSV --------------------------------------------------------------------


def test_the_csv_opens_with_the_provenance_block_then_a_blank_row():
    rows = csv_cells(render_csv(sample()))

    assert rows[0] == [INSTITUTION]
    assert rows[1] == ["Report", "Monthly attendance report"]
    assert rows[2][0] == "Period"
    assert rows[3] == ["Scope", "University-wide"]
    assert rows[4] == ["Generated by", ACTOR]
    assert rows[5][0] == "Generated at"
    assert rows[6] == []
    assert rows[7] == ["Department", "Students", "Sessions", "Attendance", "Absenteeism"]


def test_the_csv_time_is_twenty_four_hour():
    rows = csv_cells(render_csv(sample()))

    assert rows[5][1] == "2026-11-03 09:30"


# --- XLSX -------------------------------------------------------------------


def test_the_xlsx_header_row_is_bold_and_below_the_provenance_block():
    workbook = load_workbook(io.BytesIO(render_xlsx(sample())))
    sheet = workbook.active
    header_row = next(
        index for index, row in enumerate(sheet.values, start=1) if row and row[0] == "Department"
    )

    assert sheet.cell(row=header_row, column=1).font.bold is True
    assert sheet.cell(row=header_row + 1, column=1).value == "Computing & Informatics"


def test_the_xlsx_sheet_is_named_after_the_report():
    workbook = load_workbook(io.BytesIO(render_xlsx(sample())))

    assert workbook.active.title == "Monthly attendance report"


# --- Formula injection, in both spreadsheet formats -------------------------

#: A department renamed to something a spreadsheet would execute. The CSV
#: path has neutralised this since step 7; an XLSX cell beginning `=` is a
#: formula by definition, so it needs the same treatment.
HOSTILE = '=HYPERLINK("http://example.invalid","click")'


def hostile_sample() -> report_builder.ReportData:
    return sample(
        rows=(
            (
                report_builder.Cell(HOSTILE),
                report_builder.Cell("1"),
                report_builder.Cell("1"),
                report_builder.Cell("100%", tone="good"),
                report_builder.Cell("0%"),
            ),
        )
    )


def test_the_csv_neutralises_a_cell_that_looks_like_a_formula():
    rows = csv_cells(render_csv(hostile_sample()))

    assert rows[-1][0] == exports.safe_cell(HOSTILE)
    assert rows[-1][0].startswith("'=")


def test_the_xlsx_neutralises_a_cell_that_looks_like_a_formula():
    cells = xlsx_cells(render_xlsx(hostile_sample()))
    values = [str(cell) for row in cells for cell in row if cell is not None]

    assert any(value.startswith("'=") for value in values)
    assert not any(value.startswith("=") for value in values)


# --- PDF --------------------------------------------------------------------


def test_the_pdf_is_a_pdf():
    blob = render_pdf(sample())

    assert blob.startswith(b"%PDF")
    assert blob.rstrip().endswith(b"%%EOF")


def test_the_pdf_records_the_report_in_its_document_metadata():
    """What a reader's PDF viewer shows in its title bar and properties."""
    blob = render_pdf(sample())

    assert b"Monthly attendance" in blob


def test_the_pdf_prints_the_table_it_was_given():
    text = pdf_text(sample())

    assert "Department" in text
    assert "Computing & Informatics" in text
    assert "91%" in text
    assert "Students below 75%".upper() in text.upper()


def test_the_pdf_prints_markup_in_a_name_instead_of_interpreting_it():
    """A name is text. ReportLab's `Paragraph` would read it as markup.

    `Paragraph` parses a small HTML dialect, so a course titled with a tag
    would be interpreted rather than printed. Whoever can name a record would
    then be deciding part of the document's structure.
    """
    rows = (
        (
            report_builder.Cell("<b>Computing</b> & <i>Informatics</i>"),
            report_builder.Cell("486"),
            report_builder.Cell("304"),
            report_builder.Cell("91%", tone="good"),
            report_builder.Cell("9%"),
        ),
    )
    text = pdf_text(sample(rows=rows))

    # ReportLab starts a new text-show operation at each `<` it prints, so the
    # tags come back as separate fragments. That they come back at all is the
    # point: interpreted markup would have drawn a bold "Computing" and no
    # angle bracket anywhere.
    assert "<b>Computing</b>&<i>Informatics</i>" in "".join(text.split())


def test_the_pdf_does_not_fetch_a_remote_image_named_in_a_cell(tmp_path):
    """The injection this closes, proven by a server that is never called.

    ReportLab honours `<img src>` in paragraph text for both a local path and
    an http URL. A timetable officer may name a course and is barred from
    reports entirely, so an unescaped title would read a file off the server,
    or call a host of their choosing, when an administrator generates the
    report. The loopback server below stands in for that host: the assertion
    is that it receives nothing.
    """
    import http.server
    import socketserver
    import threading

    hits: list[str] = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args: object) -> None:
            pass

        def do_GET(self) -> None:  # noqa: N802 - http.server's own spelling
            hits.append(self.path)
            self.send_response(404)
            self.end_headers()

    server = socketserver.TCPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        secret = tmp_path / "secret.txt"
        secret.write_text("not for a reader", encoding="utf-8")
        rows = (
            (
                report_builder.Cell(f'<img src="http://127.0.0.1:{port}/pixel.png"/>'),
                report_builder.Cell(f'<img src="{secret}"/>'),
                report_builder.Cell("304"),
                report_builder.Cell("91%"),
                report_builder.Cell("9%"),
            ),
        )
        blob = render_pdf(sample(rows=rows))
    finally:
        server.shutdown()
        server.server_close()

    assert blob.startswith(b"%PDF")
    assert hits == []
    assert b"not for a reader" not in blob


def test_an_empty_report_still_renders_in_every_format():
    """A period with no saved register is a valid report, not a crash."""
    empty = sample(rows=())

    for file_format in FORMATS:
        assert render(empty, file_format)
