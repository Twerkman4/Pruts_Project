"""Results of the double materiality assessment as a management table, and its export to Excel and Word (step 61,
review point 2). A read model: it stores nothing. The conclusion per sub-topic is the existing rule of SPEC 5.2
(services.is_material); this module only says on which side the threshold is reached, with the same comparison.

The matrix stays as it is on the page; in the exports it is a 5 x 5 table with the codes of the sub-topics."""

from dataclasses import dataclass, field
from io import BytesIO

from core.texts import t

from . import services
from .models import IROType


@dataclass
class Row:
    item: object
    topic_code: str
    topic_name: str
    code: str
    name: str
    impact: int | None
    financial: int | None
    material: bool | None  # None: not scored yet
    side: str  # both, impact, financial, none or "" (not scored)
    complete: bool
    iros: list = field(default_factory=list)
    applies_to_all: bool = True
    covers: list = field(default_factory=list)  # step 86: the DMAs a sub-topic of the derived top comes from

    def count(self, iro_type):
        return sum(1 for i in self.iros if i.iro_type == iro_type)

    @property
    def count_impact(self):
        return self.count(IROType.IMPACT)

    @property
    def count_risk(self):
        return self.count(IROType.RISK)

    @property
    def count_opportunity(self):
        return self.count(IROType.OPPORTUNITY)

    @property
    def conclusion(self):
        if not self.complete or self.material is None:
            return "not_assessed"
        return "material" if self.material else "not_material"


def side(impact, financial, assessment) -> str:
    """Which score reaches its threshold (SPEC 5.2). '' when the item is not scored yet."""
    if impact is None or financial is None:
        return ""
    on_impact, on_financial = impact >= assessment.impact_threshold, financial >= assessment.financial_threshold
    return {(True, True): "both", (True, False): "impact", (False, True): "financial"}.get((on_impact, on_financial), "none")


def rows(assessment) -> list[Row]:
    out = []
    for topic in services.results(assessment):
        for r in topic.items:
            item = r["item"]
            out.append(Row(item=item, topic_code=topic.code, topic_name=topic.name, code=r["code"], name=r["name"],
                           impact=r["impact"], financial=r["financial"],
                           material=services.item_is_material(item, assessment), side=side(r["impact"], r["financial"], assessment),
                           complete=r["complete"], iros=list(services.iros_of([item])), applies_to_all=item.applies_to_all,
                           covers=services.covers_labels(item)))
    return out


def topics(assessment):
    """The rows grouped per topic, each topic with its conclusion (material when one sub-topic is material)."""
    grouped = {}
    for r in rows(assessment):
        grouped.setdefault((r.topic_code, r.topic_name), []).append(r)
    return [{"code": code, "name": name, "rows": items, "material": any(r.material for r in items)}
            for (code, name), items in grouped.items()]


def iro_label(iro) -> str:
    """Impact, Risk or Opportunity; for an impact also actual or potential and positive or negative."""
    label = t(f"dma.iro_type.{iro.iro_type}")
    if iro.iro_type == IROType.IMPACT:
        label = f"{label} ({t(f'dma.actuality_short.{iro.actuality}')}, {t(f'dma.effect_short.{iro.effect}')})"
    return label


def _status(assessment):
    if assessment.is_approved:
        return t("dma.export.approved", date=assessment.approved_at.date().isoformat(), name=assessment.approved_by.full_name)
    return t("dma.export.draft")


HEADERS = ("dma.export.col.topic", "dma.col.code", "dma.col.sub_topic", "dma.col.impact", "dma.col.financial",
           "dma.report.col.reached", "dma.report.col.conclusion", "dma.report.col.iros", "dma.report.col.applies")


def _row_values(r):
    iros = t("dma.report.iro_counts", impacts=r.count("impact"), risks=r.count("risk"), opportunities=r.count("opportunity"))
    return [r.topic_code, r.code, r.name, r.impact, r.financial, t(f"dma.report.side.{r.side or 'not_scored'}"),
            t(f"dma.report.conclusion.{r.conclusion}"), iros,
            t("dma.scope.all") if r.applies_to_all else
            t("dma.report.covers", names=", ".join(r.covers)) if r.covers else t("dma.report.applies_selected")]


# Excel --------------------------------------------------------------------------------------------------------------

def xlsx(assessment) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    header_fill = PatternFill("solid", fgColor="E6E9EE")
    material_fill = PatternFill("solid", fgColor="E5F3EA")
    bold = Font(bold=True)
    book = Workbook()
    summary = book.active
    summary.title = t("dma.export.sheet.summary")
    period = assessment.period
    for label, value in [
        (t("dma.export.group"), period.group.name), (t("dma.export.period"), period.name), (t("dma.status"), _status(assessment)),
        (t("dma.export.impact_threshold"), assessment.impact_threshold), (t("dma.export.financial_threshold"), assessment.financial_threshold),
        (t("dma.export.rule"), t("dma.export.rule_text")),
    ]:
        summary.append([label, value])
        summary.cell(row=summary.max_row, column=1).font = bold
    summary.column_dimensions["A"].width, summary.column_dimensions["B"].width = 26, 90

    results = book.create_sheet(t("dma.export.sheet.results"))
    results.append([t(h) for h in HEADERS] + [t("dma.export.col.justification")])
    for r in rows(assessment):
        results.append(_row_values(r) + [r.item.justification])
        if r.material:
            for cell in results[results.max_row]:
                cell.fill = material_fill
    for cell in results[1]:
        cell.font, cell.fill = bold, header_fill
    results.freeze_panes = "A2"
    for letter, width in zip("ABCDEFGHIJ", (8, 9, 44, 9, 9, 22, 16, 30, 20, 80)):
        results.column_dimensions[letter].width = width
    for row in results.iter_rows(min_row=2):
        row[9].alignment = Alignment(wrap_text=True, vertical="top")

    matrix = book.create_sheet(t("dma.export.sheet.matrix"))
    matrix.append([t("dma.result.axis_impact")] + [str(f) for f in services.SCORES])
    for line in services.matrix(assessment):
        matrix.append([line["impact"]] + [", ".join(c["codes"]) for c in line["cells"]])
        for cell, c in zip(matrix[matrix.max_row][1:], line["cells"]):
            if c["material"]:
                cell.fill = material_fill
    matrix.append(["", t("dma.result.axis_financial")])
    for cell in matrix[1]:
        cell.font, cell.fill = bold, header_fill
    for letter in "BCDEF":
        matrix.column_dimensions[letter].width = 22

    iros = book.create_sheet(t("dma.export.sheet.iros"))
    iros.append([t("dma.export.col.topic"), t("dma.col.code"), t("dma.col.sub_topic"), t("dma.iro.col.type"),
                 t("dma.iro.col.where"), t("dma.iro.col.when"), t("dma.iro.col.description")])
    for r in rows(assessment):
        for iro in r.iros:
            iros.append([r.topic_code, r.code, r.name, iro_label(iro), t(f"dma.value_chain.{iro.value_chain_location}"),
                         t(f"dma.time_horizon.{iro.time_horizon}"), iro.description])
    for cell in iros[1]:
        cell.font, cell.fill = bold, header_fill
    iros.freeze_panes = "A2"
    for letter, width in zip("ABCDEFG", (8, 9, 40, 26, 26, 14, 80)):
        iros.column_dimensions[letter].width = width
    out = BytesIO()
    book.save(out)
    return out.getvalue()


# Word ---------------------------------------------------------------------------------------------------------------

def add_results_table(doc, assessment):
    """The management table of the results, also used in the sustainability statement (IRO-1)."""
    from core.docx_tables import add_table

    data = rows(assessment)
    return add_table(doc, [t(h) for h in HEADERS], [["" if v is None else v for v in _row_values(r)] for r in data],
                     numeric=(3, 4), subtotals=tuple(i for i, r in enumerate(data) if r.material))


def add_matrix_table(doc, assessment):
    from core.docx_tables import add_table

    lines = services.matrix(assessment)
    table = add_table(doc, [t("dma.result.axis_impact")] + [f"{t('dma.report.financial_short')} {f}" for f in services.SCORES],
                      [[str(line["impact"])] + [", ".join(c["codes"]) for c in line["cells"]] for line in lines])
    from core.docx_tables import _shade

    for row, line in zip(table.rows[1:], lines):
        for cell, c in zip(row.cells[1:], line["cells"]):
            if c["material"]:
                _shade(cell, "E5F3EA")
    return table


def add_iro_paragraphs(doc, row):
    """The IROs of one sub-topic, each with a bold label (Impact:, Risk:, Opportunity:) and plain text."""
    for iro in row.iros:
        p = doc.add_paragraph(style="List Bullet")
        p.add_run(f"{iro_label(iro)}: ").bold = True
        p.add_run(iro.description)
        p.add_run(f" ({t(f'dma.value_chain.{iro.value_chain_location}')}, {t(f'dma.time_horizon.{iro.time_horizon}')})").italic = True


def docx(assessment) -> bytes:
    from docx import Document

    doc = Document()
    if not assessment.is_approved:
        doc.sections[0].header.paragraphs[0].text = t("statement.draft")
    period = assessment.period
    doc.add_heading(t("dma.result.title"), level=0)
    doc.add_paragraph(t("dma.export.subtitle", group=period.group.name, period=period.name))
    doc.add_paragraph(_status(assessment))
    doc.add_paragraph(t("dma.thresholds_now", impact=assessment.impact_threshold, financial=assessment.financial_threshold))
    doc.add_paragraph(t("dma.export.rule_text"))
    doc.add_heading(t("dma.report.table_title"), level=1)
    add_results_table(doc, assessment)
    doc.add_heading(t("dma.result.matrix"), level=1)
    doc.add_paragraph(t("dma.result.matrix_help"))
    add_matrix_table(doc, assessment)
    doc.add_heading(t("dma.export.justification_title"), level=1)
    for r in rows(assessment):
        if not r.material:
            continue
        doc.add_heading(f"{r.code} {r.name}", level=2)
        p = doc.add_paragraph()
        p.add_run(f"{t('dma.report.col.conclusion')}: ").bold = True
        p.add_run(f"{t('dma.report.conclusion.material')} · {t('dma.report.side.' + r.side)} "
                  f"({t('dma.col.impact')} {r.impact}, {t('dma.col.financial')} {r.financial})")
        p = doc.add_paragraph()
        p.add_run(f"{t('dma.export.col.justification')}: ").bold = True
        p.add_run(r.item.justification)
        add_iro_paragraphs(doc, r)
    out = BytesIO()
    doc.save(out)
    return out.getvalue()
