"""The question list of one entity as an Excel file (SPEC 5.3, step 35). One sheet per theme with the rows of the
input grid in the same order. The last five columns are value, text, label, source and explanation, as in the grid (step 68), so the user
can copy them back into the grid in one paste. Values are written in the notation of the user."""

from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font

from core.texts import t
from datarequests.kinds import label as kind_label

from . import grid, services

HEADERS = ["question", "where", "kind", "unit", "responsible", "what", "where_to_find", "value", "text", "label", "source", "reason"]
WIDTHS = [32, 18, 18, 10, 20, 50, 40, 16, 20, 18, 30, 30]


def _sheet_title(theme):
    return t(f"grid.topic.{theme}")[:31]  # Excel allows at most 31 characters


def build(request, entity) -> bytes:
    names = services.responsibles(request, entity)
    book = Workbook()
    book.remove(book.active)
    for theme in grid.topics_for(request, entity):
        sections = grid.build(request, entity, theme)
        section = next(s for s in sections if s.topic == theme)
        sheet = book.create_sheet(_sheet_title(theme))
        sheet.append([t(f"questionlist.col.{h}") for h in HEADERS])
        for cell in sheet[1]:
            cell.font = Font(bold=True)
        for row in section.rows:
            key = row.question.key
            sheet.append([
                t(f"q.{key}.title"),
                row.site.name if row.site else t("entity.whole_entity"),
                kind_label(row.kind) if row.kind else "",
                t(f"unit.{row.unit}") if row.has_value and row.unit else "",
                names.get(row.requested_question.id, ""),
                t(f"q.{key}.what"),
                t(f"q.{key}.where"),
                row.value if row.has_value else "",
                row.text if row.has_text else "",
                t(f"answer.label.{row.label}") if row.answer else "",
                row.source,
                row.reason,
            ])
        for i, width in enumerate(WIDTHS):
            sheet.column_dimensions[chr(ord("A") + i)].width = width
        for line in sheet.iter_rows(min_row=2):
            for cell in line:
                cell.alignment = Alignment(wrap_text=True, vertical="top")
                cell.number_format = "@"  # text: keeps the notation of the user, so a paste back reads the same
        sheet.freeze_panes = "B2"
    out = BytesIO()
    book.save(out)
    return out.getvalue()
