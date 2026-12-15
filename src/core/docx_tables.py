"""Word tables in one house style (step 61, review point 3): a shaded header row that repeats on each page, a unit
column where there are numbers, numbers aligned right in tabular figures, and a bold total row. Layout only: the
values are given as text by the caller (already in the notation of the user), so nothing is calculated here."""

from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

HEADER_FILL = "E6E9EE"
SUBTOTAL_FILL = "F3F4F6"
BORDER = "C6CBD4"
FONT_SIZE = Pt(9)


def _shade(cell, fill):
    props = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    props.append(shd)


def _repeat_header(row):
    props = row._tr.get_or_add_trPr()
    flag = OxmlElement("w:tblHeader")
    flag.set(qn("w:val"), "true")
    props.append(flag)


def _borders(table):
    props = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "4")
        el.set(qn("w:color"), BORDER)
        borders.append(el)
    props.append(borders)


def _write(cell, text, *, bold=False, right=False, muted=False):
    paragraph = cell.paragraphs[0]
    for old in list(paragraph.runs):
        old._r.getparent().remove(old._r)
    paragraph.paragraph_format.space_after = Pt(0)
    if right:
        paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run = paragraph.add_run("" if text is None else str(text))
    run.bold = bold
    run.font.size = FONT_SIZE
    if muted:
        run.font.color.rgb = RGBColor(0x5D, 0x66, 0x77)


def add_table(doc, headers, rows, *, numeric=(), totals=(), subtotals=()):
    """A table with a header row. `numeric`: indexes of the columns with numbers (aligned right). `totals` and
    `subtotals`: indexes of the rows (0 = first data row) that are shown bold or shaded. Returns the table."""
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    _borders(table)
    header = table.rows[0]
    _repeat_header(header)
    for i, (cell, text) in enumerate(zip(header.cells, headers)):
        _write(cell, text, bold=True, right=i in numeric)
        _shade(cell, HEADER_FILL)
    for n, values in enumerate(rows):
        cells = table.add_row().cells
        strong = n in totals or n in subtotals
        for i, (cell, text) in enumerate(zip(cells, values)):
            _write(cell, text, bold=strong, right=i in numeric)
            if n in subtotals or n in totals:
                _shade(cell, SUBTOTAL_FILL)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return table


def add_fields(doc, pairs):
    """A two-column table of label and value, for structured disclosures (a policy, an action, a target)."""
    table = doc.add_table(rows=0, cols=2)
    table.style = "Table Grid"
    _borders(table)
    for label, value in pairs:
        cells = table.add_row().cells
        _write(cells[0], label, bold=True)
        _shade(cells[0], SUBTOTAL_FILL)
        _write(cells[1], value)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return table
